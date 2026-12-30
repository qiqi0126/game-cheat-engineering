# 01 目标侦察与 SDK 偏移定位

目标：在写第一行外挂代码前，拿到**可验证的进程画像、反作弊画像、引擎结构与偏移来源**。所有偏移必须能回答“从哪里来、版本变了怎么重新拿”。

---

## 1. 目标画像表（先填完再动手）

| 项 | 示例 / 占位 | 获取方式 |
|---|---|---|
| 游戏 / 进程 | `TARGET_GAME.exe` | 用户提供；任务管理器 / `Get-Process` |
| 位数 / 架构 | x64 | `IsWow64Process2` / PE header / `file` |
| 引擎 | UE5.3 / Unity 2022 IL2CPP / 自研原生 | 模块名、字符串、SDK dump、加载器特征 |
| 版本 / BuildID | `v1.2.3 (Build 4567)` | 游戏文件版本；PE `TimeDateStamp` + `SizeOfImage` + `.text` hash |
| 反作弊族 | EAC / BattlEye / ACE / TP / Vanguard / 无 | 服务、驱动、模块、进程；见参考 08 |
| 联机模型 | 客户端权威 / 混合 / 服务端权威 | 改值后是否被服务器回滚；抓包与行为观察 |
| 平台 | Windows 11 24H2 / Android 14 / iOS 17 | 系统查询 |
| 显示模式 | 无边框 / 独占全屏 / 窗口化 | 影响 Overlay 与 W2S |
| 目标功能 | ESP + Aimbot + Trigger + Radar | 用户描述 |

**输出格式**：一小段“假设” + 上面 9 行表格；缺失项写默认假设，不阻塞。

---

## 2. 反作弊与环境侦察

### 2.1 Windows 命令清单（管理员 PowerShell；只在自有测试机）

```powershell
# 目标进程与相关安全进程
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -match 'TARGET|EasyAntiCheat|BEService|BEService_|vgc|vgtray|ACE-|ACEGuard|tp_|TenProtect|GameGuard|XignCode|x3|mhyprot|Ricochet|FACEIT' } |
  Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine | Format-List

# 服务与内核驱动
Get-CimInstance Win32_SystemDriver |
  Where-Object { $_.Name -match 'TARGET|easyanti|BEDaisy|BEService|vgk|ACE-|tp_|Ten|GameGuard|npgg|Xign|x3|mhyprot|randgrid|FACEIT' -or $_.DisplayName -match 'Anti|Cheat|Protect|Guard' } |
  Select-Object Name, DisplayName, State, StartMode, PathName | Format-Table -AutoSize

# 驱动文件与数字签名
Get-ChildItem C:\Windows\System32\drivers\*.sys | ForEach-Object {
  $s = Get-AuthenticodeSignature $_.FullName
  [pscustomobject]@{ Name=$_.Name; Size=$_.Length; Signer=$s.SignerCertificate.Subject; Status=$s.Status }
} | Where-Object { $_.Name -match 'easyanti|BEDaisy|vgk|ACE|tp_|Ten|gg|Xign|x3|mhyprot|randgrid|FACEIT|TARGET' -or $_.Signer -match 'Anti|Cheat|Tencent|BattlEye|Riot|FACEIT' }

# 内核过滤驱动、VBS/HVCI、测试签名状态
fltmc filters
Get-CimInstance Win32_DeviceGuard | Select-Object -ExpandProperty SecurityServicesRunning
bcdedit /enum '{current}' | Select-String -Pattern 'testsigning|nointegritychecks|hypervisorlaunchtype'
```

模块列表（进程内 DLL）需要管理员或调试权限：Process Explorer / System Informer 最直观；也可写一个只读枚举器，`EnumProcessModulesEx(..., LIST_MODULES_ALL)` 后对每个模块读 PE 头与版本信息。

### 2.2 侦察判读

- **无内核驱动**：EAC/BE 等服务可能只启用了用户态组件；但仍不能假设其不强。
- **有 `*.sys` 且受保护进程打不开句柄**：说明有内核对象回调/句柄剥离，外部用户态读写基本不可行 → 驱动、DMA 或内部方案。
- **进程列表出现多个随机名守护进程**：可能是多进程互相保活/校验，杀一个没用；不要用“结束反作弊进程”这种低级思路，更新会恢复且立刻触发异常检测。
- **驱动带测试签名/未知签名**：可能处于测试环境；正式服会校验签名与黑名单。
- **VBS/HVCI 开启**：内核驱动/映射受约束；DMA 与用户态方案的相对价值上升。
- **反作弊模块列表**：记录名称、路径、签名者、加载时间；每次更新后重新比对，作为“版本指纹”的一部分。
- **遥测面优先级**：内核回调 > 受保护句柄枚举 > 模块/内存扫描 > 窗口/进程枚举 > 服务端统计。不要只盯最后一项。

### 2.3 移动端 / 其他平台

```bash
adb shell getprop ro.product.cpu.abi
adb shell getprop ro.build.version.release
adb shell pm list packages | grep -i TARGET
adb shell dumpsys package com.target.game | grep -E 'versionName|versionCode|signatures|codePath'
adb shell 'ls -la /data/app/*/lib/arm64/ 2>/dev/null | head -80'
adb shell 'cat /proc/$(pidof com.target.game)/maps | grep -Ei "il2cpp|unity|frida|gum|magisk|zygisk|libtersafe|libtp|anogs|ace|libshell"'
adb shell su -c 'ls -la /data/adb/modules /data/adb/ksu/modules 2>/dev/null'
```

看到 `libil2cpp.so`、`libunity.so`、`global-metadata.dat` → Unity IL2CPP 路线；看到 `libUE4.so`/`libUnreal.so` → UE 安卓；看到 `libtersafe*.so`/`libtp*.so`/`libanogs.so`/`libACE*.so` → 腾讯 ACE/TP 系；`libil2cpp.so` 被加壳/改名 → 看 `/proc/pid/maps` 的可执行匿名段与导出表。

---

## 3. 逆向工具链与最短路线

| 任务 | 首选 | 备选 |
|---|---|---|
| 静态反汇编 | IDA Pro / Ghidra | Binary Ninja、objdump |
| 动态调试 | x64dbg + ScyllaHide（仅离线/测试环境） | WinDbg、Cheat Engine |
| 数值扫描 | Cheat Engine | 自写扫描器 / ReClass |
| 内存结构 | ReClass.NET | x64dbg 结构视图 |
| UE SDK | Dumper-7 / UE4SS（CUE4SS） | UE4SS 脚本 dump、手动逆向 |
| Unity IL2CPP | Il2CppDumper / Il2CppInspector | Cpp2IL、Frida 运行期反射 |
| 安卓反编译 | jadx + apktool | Ghidra、IDA ARM64 |
| 安卓 Hook | Frida、frida-il2cpp-bridge | Dobby、ShadowHook、Zygisk 自写模块 |

**最短路线判断**：

1. 有符号/可 dump 的 UE 游戏 → 先 Dumper-7/UE4SS 出 SDK；确认 `UWorld`、`GameInstance`、`LocalPlayers`、`PlayerController`、`Pawn`、`PlayerState`、`PlayerCameraManager` 的字段偏移。
2. Unity IL2CPP → 先 `Il2CppDumper` 出 `dump.cs`；从 `Camera`、`Player`、`GameManager` 等类入手；字段偏移直接可用。
3. 原生自研 → 用 CE 找血量/坐标/视角，再“找出是什么改写了这个地址”回溯代码；用 ReClass 建结构；对实体列表做指针扫描或特征码定位。
4. 混淆/加壳 → 先定位 OEP/解密后的模块，运行时 dump（Scylla/PE dump）后再分析；指针加密（XOR/ROL/异或常量）要在读写层实现对应解密函数，不要绕开。

---

## 4. 偏移定位方法

### 4.1 静态：特征码扫描

适用：函数、全局对象、字符串引用、虚表、常量。

- IDA 中生成签名：选中指令序列 → 复制字节 → 把随版本变化的立即数/位移改为通配符（`??`）；或手写。
- 例：`48 8B 05 ?? ?? ?? ?? 48 85 C0 74 1A` 匹配 `mov rax, [rip+disp]` 后接 `test rax,rax`。
- **唯一性**：在目标模块的 `.text`/`.rdata`/`.data` 全范围扫描，命中数必须为 1；命中 0 或 >1 均不可用。
- **RIP 相对解析**：若指令 `48 8B 05 disp32` 的地址为 `M`，disp 位于 `M+3`，下一条指令地址 `M+7`，则目标 `= M + 7 + *(int32_t*)(M+3)`。
- **指针型特征**：数据段中的绝对地址会受 ASLR 影响，不要直接扫绝对地址；改扫引用它的代码或 RVA。
- 版本更新时：重新在 IDA 中生成一次，记录旧/新 pattern 与 BuildID；不要长期依赖单一 pattern。

```python
# 示例：解析 RIP 相对 mov 的全局指针（配合 scripts/pattern_scan.py 的扫描结果）
import struct
hit = 0x140123000            # 命中地址
disp = struct.unpack_from("<i", buf, hit - base + 3)[0]
global_ptr_va = hit + 7 + disp
```

### 4.2 动态：指针扫描与调用回溯

- CE：数值扫描（精确/浮点/范围/未知初始值）→ 找改写指令 → 看 `[reg+offset]` 链条 → 指针扫描并重启游戏验证稳定性。
- 视角矩阵/相机：搜 FOV（如 90.0）、旋转角；找到后向上追 `PlayerCameraManager`/`Camera`。
- 实体列表：搜坐标附近内存、已知血量；找到单实体后向上追数组基址；用 `Find what accesses` 找遍历循环。
- **验证**：修改 → 观察游戏 → 重启游戏再验证；至少两次；不同地图/角色各一次。

### 4.3 偏移表与 BuildID 门禁

`offsets/offsets.json` 推荐结构：

```json
{
  "game": "TARGET_GAME",
  "platform": "win64",
  "builds": {
    "1.2.3.4567": {
      "pe_timestamp": "0x65A1B2C3",
      "size_of_image": "0x3A00000",
      "text_sha256": "OPTIONAL_HASH_OR_EMPTY",
      "verified": true,
      "static": {
        "uworld": {"pattern": "48 8B 05 ?? ?? ?? ?? 48 85 C0 74 ??", "kind": "rip32_mov", "disp_offset": 3, "instr_len": 7, "status": "verified"},
        "go_objects": {"pattern": "48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 4C 8B F0", "kind": "lea64", "disp_offset": 3, "instr_len": 7, "status": "candidate"}
      },
      "offsets": {
        "UWorld.OwningGameInstance": 0x1A0,
        "UGameInstance.LocalPlayers": 0x38,
        "UPlayer.PlayerController": 0x30,
        "APlayerController.AcknowledgedPawn": 0x2B8,
        "APlayerController.PlayerCameraManager": 0x2C0,
        "APlayerController.PlayerState": 0x2B0,
        "APawn.PlayerState": 0x2A8,
        "ACharacter.Mesh": 0x280,
        "USkeletalMeshComponent.BoneArray": "SDK_FUNC_OFFSET",
        "UPlayerState.TeamNumber": 0x2C0,
        "PlayerCameraManager.CameraCache": 0x1AA0
      },
      "entity_list": {"pattern": "OPTIONAL", "cached_ptr_seconds": 0.75, "stride": 8, "max_count": 512},
      "notes": "offsets from Dumper-7 SDK 2025-xx-xx; re-verify after patch"
    }
  }
}
```

解析器必须：

1. 读 PE 版本/`TimeDateStamp`/`SizeOfImage`（或文件 SHA）匹配 BuildID；匹配失败先进入“只读诊断”，不启用写功能。
2. 静态特征逐个扫描并检查唯一性；失败记录 `failed`，禁止用 0 或旧偏移硬顶。
3. 运行期做“结构自检”：如 `UWorld->OwningGameInstance` 可读且 `LocalPlayers` 数组合理；`PlayerController->AcknowledgedPawn` 可读；否则判为偏移失效。
4. 所有偏移集中管理，功能代码只引用字段名（`off::kUWorldGameInstance`），禁止散落魔数。

---

## 5. UE4 / UE5 偏移链

> 版本差异极大。下面是**定位路径**，不是可直接使用的固定偏移。以 Dumper-7/UE4SS dump 为准。

### 5.1 常见对象链

```
UWorld*
 ├─ OwningGameInstance : UGameInstance*
 │    └─ LocalPlayers : TArray<ULocalPlayer*>
 │           └─ [0] ULocalPlayer*
 │                  └─ PlayerController : APlayerController*
 │                        ├─ AcknowledgedPawn : APawn*        (有些版本是 Pawn 或 AcknowledgedPawn)
 │                        ├─ PlayerState : APlayerState*       (队伍/名字/分数)
 │                        ├─ PlayerCameraManager : APlayerCameraManager*
 │                        │      └─ CameraCachePrivate / CameraCache → FMinimalViewInfo (POV.Location/Rotation/FOV/ProjectionMatrix)
 │                        └─ ControlRotation : FRotator        (瞄准写入点)
 ├─ PersistentLevel : ULevel*
 │    └─ Actors : TArray<AActor*>                              (遍历全部 Actor)
 ├─ GameState : AGameStateBase*
 │    └─ PlayerArray : TArray<APlayerState*>                  (备选玩家遍历)
 └─ GameInstance / WorldSettings / etc.
```

实体常见链条：

```
AActor* → (Character/Pawn) → PlayerState → TeamNumber, PlayerNamePrivate
        → RootComponent (USceneComponent) → ComponentLocation / RelativeLocation
        → Mesh (USkeletalMeshComponent) → BoneArray (TArray<FTransform> 或 FVector[boneCount])
        → Health / MaxHealth 字段（GAS 项目在 AttributeSet 或自定义组件）
```

`UWorld` 本身可从 `UWorld::GetWorld`/全局指针、`GEngine->GameViewport->World` 或 `UObject` 数组过滤 `World` 类名拿到。Dumper-7 会给出 `UWorld` 的静态地址与 `InGame` 链；优先使用 SDK 自带 `UWorld* UWorld::GetWorld()` 地址（特征码定位函数）。

### 5.2 关键字段的逆向技巧

- **PlayerController 定位**：在 CE 搜相机坐标（POV.Location），或搜 `ControlRotation` 三浮点；向前追指针；与 `LocalPlayers[0]->PlayerController` 交叉验证。
- **CameraCache**：搜索 FOV 值 + 坐标组合；`FMinimalViewInfo` 通常包含 `Location`(Vec3)、`Rotation`(Rotator: Pitch/Yaw/Roll)、`FOV`、`OrthoWidth` 等；`CalcCamera` 函数可动态调用则不用硬读矩阵。
- **骨骼矩阵**：`USkeletalMeshComponent::GetBoneMatrix`/`GetSocketLocation` 在 SDK 中有函数偏移，用 `reinterpret_cast` 调用最稳；手读时确认 `BoneArray` 每项为 `FTransform`（4x4 或 3x4 + scale）还是 `FVector` 数组，不同版本不同。
- **GObjects**：`TUObjectArray` 布局随版本变；不要硬编码“NumElements 在 +0x14”。用 SDK dump 或动态扫描：找 `ObjectArray: %p` 字符串引用 → 找 `FUObjectArray` → 逐项校验 `UObject*`。
- **FName**：读 `FName` 后调用游戏内 `FName::ToString`（SDK 偏移）最稳；自己解析 `GNames` 需处理 `FNamePool` 分块和比较索引。

### 5.3 World→Screen（UE 行主序 + 行向量）

```cpp
// m 为 16 个 float，按行主序存储，含义为 v' = [x y z 1] * M（UE FMatrix 行向量习惯）
bool WorldToScreen(const float m[16], const Vec3& w, int sw, int sh, Vec2& out) {
    float cx = w.x * m[0] + w.y * m[4] + w.z * m[8]  + m[12];
    float cy = w.x * m[1] + w.y * m[5] + w.z * m[9]  + m[13];
    float cz = w.x * m[2] + w.y * m[6] + w.z * m[10] + m[14];
    float cw = w.x * m[3] + w.y * m[7] + w.z * m[11] + m[15];
    if (cw < 0.01f) return false;                 // 在相机后面
    float nx = cx / cw, ny = cy / cw;
    if (nx < -1.2f || nx > 1.2f || ny < -1.2f || ny > 1.2f) return false;
    out.x = (sw * 0.5f) * (1.0f + nx);
    out.y = (sh * 0.5f) * (1.0f - ny);
    return true;
}
```

- 如果 dump 的矩阵是列主序（`M[col][row]`，D3D 风格列向量），先转置再套上面的公式，或改用 `x' = x*m[0]+y*m[1]+z*m[2]+m[3]` 那一组。
- **必须用一组已知世界坐标验证**：本地玩家位置应投影到屏幕中心附近；视线前方 10m 与 100m 的两个点应投影在同一条射线上。验证不过不要调自瞄。

---

## 6. Unity IL2CPP 偏移链

### 6.1 准备

1. 取 APK/IPA 或 PC 版 `GameAssembly.dll` + `global-metadata.dat`（PC 通常在 `GameName_Data/il2cpp_data/Metadata/global-metadata.dat`；安卓在 `assets/bin/Data/Managed/Metadata/` 或 lib 同目录）。
2. `Il2CppDumper.exe GameAssembly.dll global-metadata.dat out/` → `dump.cs`、`il2cpp.h`、`script.json`。
3. 找类：`Camera`、`Player`、`Entity`、`GameManager`、`LocalPlayer`；看字段偏移、方法 RVA（`// RVA: 0x... Offset: 0x... VA: 0x...`）。
4. PC 上方法地址 = 模块基址 + RVA；安卓 = `libil2cpp.so` 基址 + RVA。字段偏移直接是“对象指针 + 偏移”。

### 6.2 数组与字符串布局

| 结构 | x64 | x86 / arm32 |
|---|---|---|
| `Il2CppObject` 头（klass + monitor） | 0x10 | 0x8 |
| `Il2CppArray.bounds` | +0x10 | +0x8 |
| `Il2CppArray.max_length` | +0x18 | +0xC |
| 数组元素起始 | +0x20 | +0x10 |
| `Il2CppString.length` | +0x10 | +0x8 |
| `Il2CppString.chars` | +0x14 | +0xC |

```cpp
template <typename T>
bool ReadIl2CppArray(uintptr_t arr, int maxCount, std::vector<uintptr_t>& out) {
    int32_t len = 0;
    if (!Read(arr + 0x18, len) || len < 0 || len > maxCount) return false;
    out.resize(len);
    return len == 0 || ReadArray(arr + 0x20, out.data(), len * sizeof(uintptr_t));
}
```

### 6.3 定位路径

- `Camera.main`：静态字段在 `Il2CppClass` 的静态字段区，`dump.cs` 会给出 `// 0x...`；或找 `Camera::get_main` 方法 RVA 直接调用。
- 主相机 → `transform.position` / `transform.rotation` 或用 `Camera::WorldToScreenPoint(Vector3, out)`；自己算需要 `worldToCameraMatrix` 与 `projectionMatrix`。
- `Player`：找 `Player.list` / `GameManager.players` / `PhotonView` / `NetworkBehaviour` 列表；字段常有 `hp`、`team`、`playerName`、`transform`、`head`/`aimPoint`。
- 骨骼：`Animator.GetBoneTransform(HumanBodyBones.Head)` 或 `SkinnedMeshRenderer.bones`（`Transform[]`），也可用 `Transform.Find("Head")`；缓存一次。
- 方法 Hook：`il2cpp_resolve_icall` 不适用于任意方法；方法 RVA 直接从 dump.cs 取，或运行期用 `il2cpp_class_get_method_from_name` 获取 `MethodInfo*` 再取 `methodPointer`（版本相关，用导出 API 校验）。

### 6.4 Frida 运行期（不依赖 dump 的兜底）

```javascript
// 需要 frida-il2cpp-bridge；仅示意：按安装版本 API 校对
Il2Cpp.perform(() => {
  const image = Il2Cpp.domain.assembly("Assembly-CSharp").image;
  const Player = image.class("Player");
  const hp = Player.field("hp");
  Interceptor.attach(Player.method("Update").virtualAddress, {
    onEnter(args) { this.self = args[0]; },
    onLeave() {
      hp.set(this.self, 1000);         // 若当前版本 API 为 field.set(obj, value)
    }
  });
});
```

无法确认 bridge 版本 API 时，用 `dump.cs` 偏移 + `Memory.readFloat(ptr.add(0x18))` / `Memory.writeFloat(...)`，更稳定。

---

## 7. 原生自研引擎路线

1. **找血量**：CE 搜当前血量 → 受伤再搜 → 找到 2–3 个地址 → 找改写指令 → 回溯 `this` 指针。
2. **找实体列表**：实体对象内通常有 `vtable` 指针 + 坐标；在 `this` 附近找指向其他实体的指针数组；或从血量地址向上 1–3 层找 `[base + 0x??]` 数组。
3. **找本地玩家**：视角写入指令（相机 yaw/pitch）→ 回溯 `PlayerController`/`Camera`；或从实体列表里找与相机位置一致的实体。
4. **找视角矩阵**：W2S 反推：移动相机采集屏幕点与世界点；或找到 `ViewMatrix` 全局指针；或用 `Camera` 的位置/旋转/FOV 自己构造投影。
5. **找渲染/Draw**：ESP 用外部 Overlay 时不需要游戏渲染；内部 Overlay 需找 Present/EndScene。原生游戏可能用 D3D11/12/Vulkan/OpenGL，按模块导入表选择 Hook 点。
6. **Packet 路线**：Wireshark 抓包 → 找长度/操作码/序列号 → 定位加密函数（x64dbg 下断 `send/recv/WSASend/WSARecv`）→ 还原协议 → 写代理。先确认服务端是否校验。

---

## 8. 版本更新后的重定位 SOP

1. 记录新 PE `TimeDateStamp`、`SizeOfImage`、游戏版本号；复制旧 offset DB 为新 BuildID。
2. 运行 `scripts/pattern_scan.py`（或 IDA 批量扫描）检查每个 pattern 的唯一命中和解析值。
3. 对失败项：打开新版本二进制，按“字符串引用 → 函数 → 结构偏移”重做；不要仅凭旧偏移加常数猜。
4. 启动只读诊断：显示 `UWorld`、`LocalPlayer`、实体数量、本地坐标、相机 FOV；验证链正确。
5. 再开写功能；把新 BuildID 标记 `verified`，保留旧版本条目。
6. 更新 `DETECTION_MATRIX.md`：特征码是否公开过、是否需要去特征化。

---

## 9. 侦察阶段交付模板

```markdown
## 目标画像
- 游戏/进程：TARGET_GAME.exe（x64）
- 引擎：UE5.x（SDK 来自 Dumper-7）
- BuildID：1.2.3.4567 / TimeDateStamp 0x65A1B2C3 / SizeOfImage 0x3A00000
- 反作弊：检测到 EasyAntiCheat.sys + BEService.exe（内核驱动、受保护句柄）
- 联机：服务端权威；客户端写血量会被回滚

## 偏移来源
| 字段 | 值 | 来源 | 状态 |
|---|---|---|---|
| UWorld.OwningGameInstance | 0x1A0 | SDK dump | 已验证 |
| UGameInstance.LocalPlayers | 0x38 | SDK dump | 已验证 |
| APlayerController.AcknowledgedPawn | 0x2B8 | SDK dump | 候选（需运行期验证） |
...

## 关键结论
- 外部用户态读会被句柄枚举发现 → 选 DMA / 内核驱动 + 外部 Overlay。
- 服务端权威 → 不实现无敌/刷物；优先 ESP/Aimbot/Trigger。
```

---

## 10. 常见错误

- 把 CE 静态地址当永久地址：ASLR 与重启后必失效；只保存“模块 + RVA”或指针链。
- 特征码太短/太通用：命中 10 处等于没有；至少 10–20 字节有效模式，并做全模块唯一性检查。
- 不验证矩阵布局就写 W2S：屏幕坐标全错，自瞄锁到天外。
- 把 32 位 UE 的偏移用在 64 位：结构对齐不同，必须按位数和版本分开。
- 只看进程名判定反作弊：同名/改名/多进程守护很常见；要看驱动、服务、模块、签名与行为。
- 用“游戏更新了”解释所有失败：先确认 BuildID 是否真的变化，再确认是偏移、Hook 点还是反作弊拦截。
