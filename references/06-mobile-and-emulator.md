# 06 安卓、模拟器与 iOS

手游外挂的核心是选对注入/修改路径：**Root + 定制 Agent**（强、可动态、但要藏 root/Frida）、**非 Root 改包**（持久、但怕签名/完整性校验）、**模拟器**（开发方便、反模拟器多）、**iOS**（越狱/侧载，生态受限）。先判引擎与反作弊，再选路线。

---

## 1. 路线选择

| 路线 | 适合 | 能力 | 主要检测面 |
|---|---|---|---|
| Root + Frida（改名 server/定制 Gadget） | 快速原型、Unity/IL2CPP、离线 | 动态 Hook、扫描、读写、调用方法 | Frida 端口/server 名/maps/线程、root、ptrace、SELinux |
| Root + Zygisk 自写模块 | 长期使用、想脱离 Frida 特征 | 注入原生库、PLT/JNI Hook、隐藏更好 | Zygisk/Magisk 痕迹、模块文件、匿名 RX 段、maps、ptrace |
| 非 Root 改包 + 重签名 | 离线/弱校验、单机、iOS 侧载 | 改 smali/布尔、改 so、改 metadata | 签名校验、CRC/完整性、反调试、服务端校验 |
| 虚拟空间/双开容器 | 非 Root、低检测环境 | 预置 Root/Frida 环境 | 容器特征（包名、进程、/proc、属性）、内核特征 |
| 模拟器 | 开发调试、批量测试 | Root/Frida/宿主内存读写 | `ro.kernel.qemu`、硬件属性、传感器缺失、GPU 特征 |
| 抓包改包 | 服务端权威的 HTTP/WS 接口 | 改请求/响应、重放 | 证书固定、签名、时间戳、风控 |

---

## 2. 安卓侦察

```bash
adb devices -l
adb shell getprop ro.product.cpu.abi          # arm64-v8a / armeabi-v7a / x86_64
adb shell getprop ro.build.version.release
adb shell pm list packages | grep -i target
adb shell dumpsys package com.target.game | grep -E 'versionName|versionCode|codePath|primaryCpuAbi'
adb shell 'pid=$(pidof com.target.game); echo PID=$pid; cat /proc/$pid/maps | grep -Ei "il2cpp|unity|mono|tersafe|tp|anogs|ace|frida|gum|magisk|zygisk"'
adb shell 'pid=$(pidof com.target.game); ls -l /proc/$pid/fd 2>/dev/null | head; cat /proc/$pid/status | grep -E "TracerPid|Seccomp|NoNewPrivs"'
adb shell 'ls -la /data/app/*/lib/arm64/ 2>/dev/null'
adb shell 'ls -la /data/data/com.target.game/files /data/data/com.target.game/shared_prefs 2>/dev/null | head -50'
```

判读：

- `libil2cpp.so` + `libunity.so` → Unity IL2CPP（看 `Il2CppDumper`）。
- `libUE4.so`/`libUnreal.so` → UE 安卓（SDK dump 更麻烦，脚本/符号/字符串辅助）。
- `libmono.so` → Unity Mono（`Assembly-CSharp.dll` 可直接 dnSpy/ILSpy，最省事，但新版很少）。
- `libtersafe*.so`、`libtp*.so`、`libanogs.so`、`libACE*.so`、`libtss*.so` → 腾讯 ACE/TP 系；`libnesec.so` 等可能是网易；具体以模块名为准。
- `TracerPid != 0` → 已有调试器/被检测；`/proc/pid/maps` 出现 `frida-agent`/`gum-js-loop`/`gadget` → 默认 Frida 特征明显。
- 查签名：`adb shell pm dump com.target.game | grep -A3 signatures` 或 `apksigner verify --print-certs base.apk`。

**Root 状态**：

```bash
adb shell 'which su; ls /data/adb 2>/dev/null; getprop ro.build.tags; getprop ro.debuggable; getprop ro.boot.verifiedbootstate'
adb shell 'ls -la /data/adb/modules /data/adb/ksu/modules 2>/dev/null'
```

---

## 3. Unity IL2CPP：从 dump 到运行期

### 3.1 Dump

1. 解包：`apktool d base.apk -o out/`；APK 里 `lib/arm64-v8a/libil2cpp.so`、`assets/bin/Data/Managed/Metadata/global-metadata.dat`（新版可能是 `assets/bin/Data/Managed/Metadata/global-metadata.dat` 或拆分/加密）。
2. `Il2CppDumper.exe libil2cpp.so global-metadata.dat out_dump/`（安卓选对架构；PC 用 `GameAssembly.dll`）。
3. 阅读 `dump.cs`：类、字段偏移、方法 RVA（`// RVA: 0x... Offset: 0x...`）。PC 的 RVA 是相对模块基址；安卓同。
4. 加壳/加密 metadata：先找解密函数（通常在 `libil2cpp.so` 启动/JNI_OnLoad 中）dump 解密后的 metadata；或运行期用 `il2cpp_domain_get`/`il2cpp_class_from_name` 反射拿字段偏移（见 3.3）。

### 3.2 对象/数组布局（arm64）

| 结构 | 偏移 |
|---|---|
| `Il2CppObject`（klass + monitor） | 0x10 |
| `Il2CppArray.bounds` | +0x10 |
| `Il2CppArray.max_length` | +0x18 |
| 数组元素起点 | +0x20 |
| `Il2CppString.length` | +0x10 |
| `Il2CppString.chars` | +0x14 |

```javascript
// Frida：读取 IL2CPP 数组（arm64）
function readPtrArray(arrPtr, maxCount) {
    if (arrPtr.isNull()) return [];
    const len = arrPtr.add(0x18).readS32();
    if (len <= 0 || len > maxCount) return [];
    const out = [];
    for (let i = 0; i < len; i++) {
        out.push(arrPtr.add(0x20 + i * 8).readPointer());
    }
    return out;
}

// 读字符串
function readIl2CppString(strPtr) {
    if (strPtr.isNull()) return "";
    const len = strPtr.add(0x10).readS32();
    if (len <= 0 || len > 128) return "";
    return strPtr.add(0x14).readUtf16String(len);
}
```

### 3.3 Frida 原生 Hook（不依赖 bridge，最稳）

```javascript
// dump.cs 中：class Player { public float hp; // 0x20
//            void Update(); // RVA: 0x1A2B3C
const lib = Process.getModuleByName("libil2cpp.so");
const base = lib.base;

const playerUpdate = base.add(0x1A2B3C);
Interceptor.attach(playerUpdate, {
    onEnter(args) {
        this.self = args[0];               // arm64：实例方法 x0 = this
    },
    onLeave(retval) {
        if (this.self.isNull()) return;
        const hp = this.self.add(0x20).readFloat();
        if (hp > 0 && hp < 30) {
            this.self.add(0x20).writeFloat(100);   // 仅在需要时写，别每帧狂写
        }
    }
});

// 枚举可读范围并扫描特征（示例：找 float 100.0 附近的模式要谨慎，仅作调试）
Process.enumerateRanges('r--').slice(0, 8).forEach(r => {
    // 只对 libil2cpp 或匿名可读段做小范围扫描，避免全进程卡死
});

// 找 libil2cpp 基址+导出函数（运行期反射）
const domainGet = new NativeFunction(lib.getExportByName("il2cpp_domain_get"), 'pointer', []);
const domain = domainGet();
```

- 使用 dump.cs 的 RVA 直接 `base.add(rva)`；每次游戏更新重新 dump，RVA 会变。
- 若方法被内联/裁剪，Hook 不到；改用字段直接读写，或 Hook 调用它的上层函数。
- 调用游戏方法可用 `NativeFunction(addr, 'retType', ['argTypes...'])`；传入对象指针；C# string 是 `Il2CppString*`；不要传 JS 字符串。
- 需要按类名/方法名动态找地址时，使用 `il2cpp_class_from_name`、`il2cpp_class_get_method_from_name`、`il2cpp_resolve_icall` 等导出函数（版本间签名可能有差异，先 `nm -D`/Ghidra 验证）：

```javascript
const exp = n => lib.getExportByName(n);
const domainGet = new NativeFunction(exp("il2cpp_domain_get"), 'pointer', []);
const assemblyGet = new NativeFunction(exp("il2cpp_domain_assembly_open"), 'pointer', ['pointer', 'pointer']);
const imageGet = new NativeFunction(exp("il2cpp_assembly_get_image"), 'pointer', ['pointer']);
const classGet = new NativeFunction(exp("il2cpp_class_from_name"), 'pointer', ['pointer', 'pointer', 'pointer']);
// 字符串参数用 Memory.allocUtf8String("Assembly-CSharp") / Memory.allocUtf8String("Player")
```

- `frida-il2cpp-bridge` 可以省去反射样板，但 API 随版本变；按项目锁定版本，勿把旧示例硬套。字段读写不确定时一律用偏移 + `Memory.read*/write*`。

### 3.4 可见性与世界坐标

- Unity `Camera.WorldToScreenPoint`：返回 `Vector3`，`z > 0` 才在相机前方；`x,y` 为像素坐标；`Screen.width/height` 与渲染分辨率可能不同（Aspect 适配）→ 以实际绘制表面为准。
- 自己算：读 `Camera.main` 的 `transform.position/rotation`、`fieldOfView`，或 `Camera.projectionMatrix`/`worldToCameraMatrix` 后按 `v = P * V * p`（列向量、列主序）计算；Unity 矩阵通常列主序（`Matrix4x4` 按列存），适配时不要照搬 UE 公式。
- 头部/胸部：`Transform.Find("Head")` / `Animator.GetBoneTransform(HumanBodyBones.Head)`；缓存 Transform 指针；骨骼坐标需要读 `transform.position`（或内部 `localPosition` + 矩阵）。
- 可见性：`Physics.Linecast(camPos, targetPos, out hit, mask)`；忽略本地角色层；或调用游戏已有 `IsVisible` 方法。

---

## 4. Root + Zygisk / 自定义 Agent

### 4.1 为什么不要长期用默认 Frida

默认 `frida-server`：

- 进程名/二进制名 `frida-server`、线程名 `gum-js-loop`/`gmain`/`gdbus`/`pool-frida`；
- `frida-agent-64.so` 出现在 `/proc/pid/maps`；
- 默认监听 `27042/27043`，Unix socket `/data/local/tmp/re.frida.server`；
- 文件/目录名 `re.frida.server`、`frida` 字符串。

### 4.2 Frida 隐蔽改造（原型阶段）

- 重命名 server：`adb push frida-server /data/local/tmp/fs`，`chmod 755`，`./fs -l 127.0.0.1:45678`；用 `frida -H 127.0.0.1:45678 -f com.target.game`。
- 改线程名：在 agent 里 Hook `pthread_setname_np` 或在 server 二进制里替换 `gum-js-loop`/`gmain`/`gdbus` 字符串为普通名（长度相同）；注意 Frida 版本更新。
- Hook `openat`/`readlinkat`/`fopen` 过滤路径里的 `frida`/`gum`/`re.frida.server`；Hook `strstr`/`strcasestr` 对 maps 扫描做过滤（仅用于测试，别搞崩 libc）。
- Hook `fgets`/`fread` 对 `/proc/self/maps` 返回做过滤；但 `/proc/self/maps` 也可被直接 `open/read` 系统调用绕过，需一并覆盖；更稳的是从根上不出现 Frida 模块。
- `frida-gadget` 改随机 so 名、改配置 `interaction`/`listen`，打进 APK 后重签名；Gadget 仍会在 maps 留痕（改名的 so + 特征字符串），高级 AC 能扫到。

### 4.3 Zygisk 模块骨架（C++）

```
your-zygisk-module/
  module.prop
  zygisk/arm64-v8a.so
  post-fs-data.sh (可选)
  service.sh      (可选)
```

```ini
# module.prop
id=rendersvc
name=Render Service
version=1.0
versionCode=1
author=you
description=graphics helper
```

```cpp
// zygisk.cpp（简化，按当前 Zygisk API 头文件核对）
#include <jni.h>
#include <unistd.h>
#include "zygisk.hpp"

using zygisk::Api;
using zygisk::AppSpecializeArgs;

class RenderModule : public zygisk::ModuleBase {
public:
    void onLoad(Api* api, JNIEnv* env) override { api_ = api; env_ = env; }
    void preAppSpecialize(AppSpecializeArgs* args) override {
        const char* nice = env_->GetStringUTFChars(args->nice_name, nullptr);
        if (nice && strcmp(nice, "com.target.game") == 0) target_ = true;
        if (nice) env_->ReleaseStringUTFChars(args->nice_name, nice);
        if (!target_) { api_->setOption(zygisk::DLCLOSE_MODULE_LIBRARY); return; }
    }
    void postAppSpecialize(const AppSpecializeArgs*) override {
        if (!target_) return;
        // 方案 A：在目标进程加载自己的 so（通过 api_ 的 pltHookRegister / 自行 dlopen）
        // 方案 B：直接 Hook JNI/PLT 或启动自定义 agent 线程
        // 生产版应避免 Frida/Gum 字符串；自己写 native hook（Dobby/ShadowHook）或直接字段读写
    }
private:
    Api* api_ = nullptr; JNIEnv* env_ = nullptr; bool target_ = false;
};

REGISTER_ZYGISK_MODULE(RenderModule)
```

- 编译需 Zygisk API（Magisk `native/src/api` 头文件）与 NDK；产物放 `zygisk/arm64-v8a.so`（32 位另放 `armeabi-v7a.so`），打包 zip 后用 Magisk/KernelSU 安装，重启生效。
- Zygisk 隐藏：Shamiko/DenyList 把目标应用加入卸载列表，避免 Zygisk 对目标可见；`Zygisk Next`/KernelSU 的模块实现不同，API 可能变化；先确认设备 root 方案。
- `dlopen` 自己的 so 后，`/proc/pid/maps` 会出现路径（如 `/data/adb/modules/.../lib.so`）；用匿名内存映射/`memfd` 加载可减少路径暴露，但仍可能出现匿名 RX 段；这是与 AC 的持续对抗，不是一次配置永久有效。
- 自己写 hook 库（Dobby/ShadowHook/And64InlineHook）比带整套 Frida 运行时更轻；需要 JS 动态调试时才用 Frida。

### 4.4 Root / 环境隐藏

- Magisk：安装 Shamiko（配合 DenyList）或使用 KernelSU/APatch 的隐藏方案；将游戏加入 DenyList；隐藏 Magisk App（随机包名）；避免在 `/sdcard` 留 TWRP/模块 zip/测试文件。
- `resetprop` 处理敏感属性（不同设备/系统版本属性不同，不要盲改）：`ro.debuggable=0`、`ro.secure=1`、`ro.boot.verifiedbootstate=green`、`ro.boot.flash.locked=1`、`vendor.boot.verifiedbootstate=green`、`sys.oem_unlock_allowed=0`；改错会导致系统/指纹异常。
- SELinux：Magisk 模块可 `setenforce 0` 或注入策略，但 `ro.boot.selinux` 与 `/sys/fs/selinux` 状态会被检查；更隐蔽的是定制 sepolicy，别用全局 permissive 当默认。
- Play Integrity：基础/设备完整性会看 root、bootloader、指纹、内核；`PlayIntegrityFix`/`TrickyStore` 等模块通过伪造指纹/Attestation key 应对，但 Google 更新后会失效，且部分游戏用自建设备风控；不要把它当永久方案。
- 检测点：`/proc/self/mounts` 里的 magisk/overlay、`/data/adb`、`su` 路径、包管理器里的 Magisk 包名、`ro.build.tags=test-keys`、`/proc/version` 含 `root`/`kernelsu`、`/sys/module` 新增模块、`/proc/self/status` 的 `TracerPid`。隐藏是组合战。

---

## 5. 非 Root 改包

### 5.1 基础流程

```bash
apktool d -f base.apk -o decoded
jadx-gui base.apk                      # 搜索 isVip/isPremium/root/emulator/signature/check 等
# 修改 smali 或 so / assets
apktool b decoded -o patched_unsigned.apk
zipalign -f -p 4 patched_unsigned.apk patched_aligned.apk
apksigner sign --ks test.jks --ks-pass pass:android --out patched.apk patched_aligned.apk
adb install -r -d patched.apk
```

### 5.2 常见改法

- **Java/Kotlin 布尔**：jadx 找 `isVip()`/`isPremium()`/`isUnlocked()`；smali 中把返回 0 改为返回 1（`const/4 v0, 0x1`）；或直接删除校验分支。
- **Root/模拟器检测**：搜 `su`、`test-keys`、`ro.kernel.qemu`、`/system/xbin`；Hook/改返回值；注意有 native 检测与文件存在性检测。
- **签名校验**：搜 `getPackageInfo`、`GET_SIGNATURES`、`signatures`、`checkSignatures`、`MessageDigest`；smali 改比较结果或在 Application 初始化时 Hook `PackageInfo.signatures`；native 端校验需改 so 或 Hook `strcmp`/`memcmp`。
- **IL2CPP so**：在 IDA/Ghidra 里按 dump.cs 的 RVA 找到方法，改指令（arm64：返回 true 可用 `mov w0,#1; ret` 即 `20 00 80 52 C0 03 5F D6`；返回 false `mov w0,#0; ret` = `00 00 80 52 C0 03 5F D6`）；注意指令字节序与位置（.text 文件偏移 ≠ RVA，需按 ELF program header 转换）。
- **Metadata**：字段/类名被加密时直接改 so 可能崩；优先改运行时逻辑；`global-metadata.dat` 替换需要版本完全一致。
- **Split APK**：`adb install-multiple`；所有 split 需同一签名；只改 base 也要全部重签/对齐；`apksigner` 对每个 split 单独签名。
- **完整性校验**：APK 自校验（CRC/hash）、so 校验、资源校验；不处理会闪退/黑屏。改 so 后自校验失败 → 找校验函数 NOP 掉或 Hook 绕过；服务端校验无法靠改包解决。
- **32/64 位**：`lib/arm64-v8a` 优先；有些包带 x86_64 给模拟器用；只改一个 ABI 时设备需匹配。

### 5.3 虚拟空间/双开

- VirtualApp/VirtualXposed 等容器预置 root-ish 环境，免 root 运行 Frida/Xposed 模块；检测面：容器包名、`/proc/self/maps` 里容器 so、堆栈/进程名、`ActivityThread` 类加载器异常、Multi-Instance 特征；游戏常直接拒绝启动。
- 仅在目标未做容器检测时可用；与改包一样属于高特征方案。

---

## 6. 模拟器

- 主流：LDPlayer、MuMu、BlueStacks、Nox、Android Studio AVD（x86_64/arm64 镜像）。
- 开发便利：adb root、Frida server 可直接 push、快照回滚；游戏反模拟器检测严格时会拒绝匹配/封号。
- 常见特征：
  - `ro.kernel.qemu=1`、`ro.hardware=goldfish`/`ranchu`、`ro.product.model` 含 SDK/Emulator；
  - `/dev/goldfish_pipe`、`/proc/cpuinfo` 的 hypervisor 标记、DMI/BIOS QEMU；
  - 传感器/摄像头/温度/电量曲线缺失或恒定、IMEI/IMSI 全 0 或固定；
  - GPU renderer `SwiftShader`/`ANGLE`；x86 架构运行 arm-only so 时走 translation 层；
  - 文件系统含 `nox`/`ldplayer`/`mumu`/`bluestacks`/`vbox` 路径。
- 对策（研究/测试）：改 `ro` 属性（resetprop，需要 root 可写）、用真机指纹/传感器模块、关闭 root 暴露、用 ARM 云真机跑最终验证。多数 AC 会做服务端设备画像/行为聚类，模拟器并非长期安全环境。
- 宿主直接读内存：模拟器进程（如 `HD-Player.exe`/`NemuPlayer.exe`/`Bluestacks.exe`）内存里是 guest 物理页的映射，地址与 guest 虚拟地址不同，不能把 PC 外挂的 RPM 直接套用；优先在 guest 内跑 Frida/Zygisk；或在宿主经 `/proc/<pid>/mem` + 页表翻译。

---

## 7. iOS 要点

- 越狱设备：palera1n（checkm8 设备）、Dopamine（15–16 部分）、unc0ver 等；越狱后从 Sileo 安装 Frida；`frida -U -f com.target.game`。检测面：越狱文件、URL scheme、`fork`、`dyld` 镜像、`PT_DENY_ATTACH`、Frida 线程/maps。
- 非越狱：改 IPA 侧载（TrollStore 支持的系统版本，或开发者证书 + AltStore/Sideloadly）；IL2CPP 主逻辑在 `Frameworks/UnityFramework.framework/UnityFramework`；`Il2CppDumper` 需要二进制 + `global-metadata.dat`（在 `Data/Managed/Metadata/`）；改二进制/注入 Frida Gadget（`insert_dylib`/`optool` + `codesign -f -s -` + 重签名）后安装。
- 越狱检测绕过：Hook `NSFileManager` 的 `fileExistsAtPath:`/`access`/`stat`/`fopen` 与 `fork`/`ptrace`/`sysctl`；Frida 脚本示例：

```javascript
const deny = new NativeFunction(Module.getExportByName(null, "ptrace"), 'int', ['int', 'int', 'pointer', 'int']);
// 不直接替换全局 ptrace（会崩）；按需拦截 PT_DENY_ATTACH(31)：返回 0
Interceptor.replace(Module.getExportByName(null, "ptrace"), new NativeCallback(function(req, pid, addr, data) {
    if (req === 31) return 0;
    return deny(req, pid, addr, data);
}, 'int', ['int', 'int', 'pointer', 'int']));
```

- App Attest/DeviceCheck、服务端设备指纹、Play Integrity 对应物：客户端绕过只能解决本地判断，服务端校验仍会拦截；强校验游戏在 iOS 上成本很高。
- 侧载工具/企业证书/描述文件可能被检测；App Store 版与侧载版的 bundle 信息/签名链不同，可能导致无法启动/匹配失败。

---

## 8. 手游 Packet / HTTP(S) 改包

- Web/HTTP(S) API：`mitmproxy`/HttpToolkit + 系统代理 + 用户 CA；遇到证书固定用 Frida/objection 绕过（`android sslpinning disable`）；iOS 可用 SSL Kill Switch 3（越狱）。
- 原生 UDP 协议：参考 03 第 8 节；在安卓上可用 VPNService/本地代理（iptables/`adb shell` 需 root）或 Frida Hook `sendto/recvfrom`（libc）直接改包。
- 服务端签名：改请求后要重算 HMAC/签名；密钥可能硬编码在 so 或用白盒；逆向后在代理里重算，或 Hook 游戏签名函数直接生成。
- 建议：先做只读抓包与重放测试（重放是否被拒），再决定投入；很多手游关键数值全在服务端，Packet 比内存更靠谱。

---

## 9. 手游交付检查

- [ ] 清楚标注路线：Root+Frida / Root+Zygisk / 非 Root 改包 / 模拟器 / iOS；不要混用成“万能 APK”。
- [ ] `dump.cs`、加密 metadata、关键 RVA/字段偏移表齐全；版本与 APK versionCode 对应。
- [ ] Frida 脚本可独立运行，不依赖交互式 REPL；异常时 `try/catch` 并 `console.log` 到宿主，不把游戏卡死。
- [ ] 若用改包：说明签名校验/完整性校验处理方式、split 处理、原包备份。
- [ ] 若用 root：说明隐藏方案与失败恢复（游戏加入 DenyList、Shamiko、随机包名）；默认不全局 permissive。
- [ ] 自测：冷启动 3 次、切后台/回前台、断网重连、game update 后偏移失效的降级行为。
- [ ] 不在脚本里硬编码“永久有效”；版本升级即重新 dump/校验。

---

## 10. 常用 Frida 命令速查

```bash
frida-ps -U
frida -U -f com.target.game -l hook.js --no-pause
frida -U com.target.game -l hook.js
frida -U -f com.target.game --codeshare <user/script>
frida-trace -U -f com.target.game -i "il2cpp_*"
objection -g com.target.game explore        # 需 objection
frida-server -l 127.0.0.1:45678 &           # 改名后
```
