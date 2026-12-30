# 05 内核驱动读写与 DMA 路线

适用：目标进程被 PPL/句柄回调保护、用户态 `OpenProcess`/读写被拒，或需要避免游戏进程句柄暴露。两条路线：

- **自写内核驱动**：延迟低、可读写、可扩展；代价是签名/加载/蓝屏/驱动枚举。
- **DMA 硬件**：目标机零驱动零句柄；代价是硬件成本、读延迟、IOMMU/DMA 检测。

---

## 1. 驱动 ↔ 用户态架构

```
[cheat.exe / overlay] ── DeviceIoControl ──▶ [cheat.sys]
                                               │ 校验 PID / 地址 / 长度
                                               ▼
                                     PsLookupProcessByProcessId
                                     MmCopyVirtualMemory / 物理内存
                                               │
                                               ▼
                                        [TARGET_GAME.exe]
```

用户态只负责组织请求与解析结果；**内核只做“目标进程内存的读写”一件事**，不要把菜单逻辑、网络、复杂字符串处理放进内核。

---

## 2. WDM 驱动骨架（METHOD_BUFFERED）

> 模板代码在 `templates/kernel_driver.c`。名字、IOCTL 码是占位，正式构建必须随机化。只支持 Windows 10/11 x64 为默认目标。

### 2.1 头文件与请求结构

```c
#include <ntddk.h>
#include <ntstrsafe.h>

#define DEVICE_NAME   L"\\Device\\RenderSvc_7f3a"
#define SYMLINK_NAME  L"\\DosDevices\\RenderSvc_7f3a"

#define IOCTL_READ_MEMORY  CTL_CODE(FILE_DEVICE_UNKNOWN, 0x8A1, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_WRITE_MEMORY CTL_CODE(FILE_DEVICE_UNKNOWN, 0x8A2, METHOD_BUFFERED, FILE_ANY_ACCESS)

#define MAX_XFER 0x100000UL   // 单次 ≤ 1MB

// 读：输入 {pid,size,address}；输出为 size 字节数据（覆盖 SystemBuffer 起始处）
typedef struct _MEM_READ_REQ {
    ULONG   pid;
    ULONG   size;
    ULONG64 address;
} MEM_READ_REQ;

// 写：输入头部 + size 字节数据（紧跟在结构体后）
typedef struct _MEM_WRITE_REQ {
    ULONG   pid;
    ULONG   size;
    ULONG64 address;
    UCHAR   data[1];
} MEM_WRITE_REQ;
```

**为什么用 `METHOD_BUFFERED` + 内联数据**：I/O 管理器替你把用户缓冲区拷进/拷出 `Irp->AssociatedIrp.SystemBuffer`，驱动不直接碰用户指针，避免 `METHOD_NEITHER` 的探测/竞争问题。读请求的输出直接复用 SystemBuffer；写请求的数据紧跟头结构。

### 2.2 校验与读写

```c
static NTSTATUS ReadTargetMemory(ULONG pid, ULONG64 address, ULONG size, PVOID out) {
    if (pid == 0 || size == 0 || size > MAX_XFER) return STATUS_INVALID_PARAMETER;
    if (address < 0x10000ULL || address > 0x00007FFFFFFEFFFFULL) return STATUS_INVALID_ADDRESS;
    if (size > 0x00007FFFFFFEFFFFULL - address) return STATUS_INVALID_ADDRESS;

    PEPROCESS process = NULL;
    NTSTATUS st = PsLookupProcessByProcessId((HANDLE)(ULONG_PTR)pid, &process);
    if (!NT_SUCCESS(st)) return st;

    SIZE_T copied = 0;
    __try {
        st = MmCopyVirtualMemory(process, (PVOID)(ULONG_PTR)address,
                                 PsGetCurrentProcess(), out, size, KernelMode, &copied);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        st = GetExceptionCode();
    }
    ObDereferenceObject(process);
    if (NT_SUCCESS(st) && copied != size) st = STATUS_PARTIAL_COPY;
    return st;
}

static NTSTATUS WriteTargetMemory(ULONG pid, ULONG64 address, ULONG size, const void* in) {
    if (pid == 0 || size == 0 || size > MAX_XFER) return STATUS_INVALID_PARAMETER;
    if (address < 0x10000ULL || address > 0x00007FFFFFFEFFFFULL) return STATUS_INVALID_ADDRESS;
    if (size > 0x00007FFFFFFEFFFFULL - address) return STATUS_INVALID_ADDRESS;

    PEPROCESS process = NULL;
    NTSTATUS st = PsLookupProcessByProcessId((HANDLE)(ULONG_PTR)pid, &process);
    if (!NT_SUCCESS(st)) return st;

    SIZE_T copied = 0;
    __try {
        st = MmCopyVirtualMemory(PsGetCurrentProcess(), (PVOID)in,
                                 process, (PVOID)(ULONG_PTR)address, size, KernelMode, &copied);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        st = GetExceptionCode();
    }
    ObDereferenceObject(process);
    if (NT_SUCCESS(st) && copied != size) st = STATUS_PARTIAL_COPY;
    return st;
}
```

- `__try/__except` 必须包住 `MmCopyVirtualMemory`：目标地址无效/页被释放时会抛异常，不接住就是蓝屏（`IRQL_NOT_LESS_OR_EQUAL`/`KMODE_EXCEPTION_NOT_HANDLED`）。
- `PsLookupProcessByProcessId` 返回的 `PEPROCESS` 带引用，**每个成功路径都要 `ObDereferenceObject`**；失败路径不用。
- `KernelMode` 参数告知内核缓冲区是内核地址：`out`/`in` 指向 `SystemBuffer`，在调用者进程上下文里是有效的内核地址。若改为用户缓冲区指针，必须改用 `UserMode` 并做 `ProbeForRead/Write` + 地址对齐/范围校验；不要混用。
- 限制 `size` 与地址范围，避免整数溢出；高地址判断按 x64 用户态上界（0x00007FFFFFFFFFFF 以下，可按目标系统调整）。
- `MmCopyVirtualMemory` 对 PPL/受保护进程可能返回 `STATUS_ACCESS_DENIED`；这不是换参数能解决的，走 DMA 或合法内核接口。

### 2.3 IRP 分发

```c
static NTSTATUS DispatchCreateClose(PDEVICE_OBJECT dev, PIRP irp) {
    UNREFERENCED_PARAMETER(dev);
    irp->IoStatus.Status = STATUS_SUCCESS;
    irp->IoStatus.Information = 0;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return STATUS_SUCCESS;
}

static NTSTATUS DispatchDeviceControl(PDEVICE_OBJECT dev, PIRP irp) {
    UNREFERENCED_PARAMETER(dev);
    PIO_STACK_LOCATION sp = IoGetCurrentIrpStackLocation(irp);
    ULONG code = sp->Parameters.DeviceIoControl.IoControlCode;
    ULONG inLen  = sp->Parameters.DeviceIoControl.InputBufferLength;
    ULONG outLen = sp->Parameters.DeviceIoControl.OutputBufferLength;
    PVOID buf = irp->AssociatedIrp.SystemBuffer;
    NTSTATUS st = STATUS_INVALID_DEVICE_REQUEST;
    ULONG_PTR info = 0;

    if (code == IOCTL_READ_MEMORY) {
        if (buf && inLen >= sizeof(MEM_READ_REQ)) {
            MEM_READ_REQ* r = (MEM_READ_REQ*)buf;
            if (outLen >= r->size && r->size > 0) {
                st = ReadTargetMemory(r->pid, r->address, r->size, buf);
                if (NT_SUCCESS(st)) info = r->size;
            } else st = STATUS_BUFFER_TOO_SMALL;
        } else st = STATUS_INFO_LENGTH_MISMATCH;
    } else if (code == IOCTL_WRITE_MEMORY) {
        if (buf && inLen >= sizeof(MEM_WRITE_REQ)) {
            MEM_WRITE_REQ* r = (MEM_WRITE_REQ*)buf;
            if (r->size > 0 && r->size <= MAX_XFER && inLen >= sizeof(MEM_WRITE_REQ) - 1 + r->size) {
                st = WriteTargetMemory(r->pid, r->address, r->size, r->data);
            } else st = STATUS_INVALID_PARAMETER;
        } else st = STATUS_INFO_LENGTH_MISMATCH;
    }

    irp->IoStatus.Status = st;
    irp->IoStatus.Information = info;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return st;
}
```

- 读请求：用户态 `DeviceIoControl` 输入 `MEM_READ_REQ`、输出缓冲区大小 ≥ `size`；返回后输出缓冲即数据（覆盖了请求头）。不要用同一个缓冲区同时当输入和输出又期望头部还在。
- 写请求：用户态传 `sizeof(MEM_WRITE_REQ)-1+size` 字节；数据紧跟 `data`。
- 以上只处理两个 IOCTL；`IRP_MJ_CREATE/CLOSE` 走 `DispatchCreateClose`，其他给 `STATUS_INVALID_DEVICE_REQUEST`。
- 生产版：把 IOCTL 码、设备名、结构体布局随机化；记录允许的 PID；限制并发（驱动内自旋锁/原子计数器）避免多个线程同时大批量写导致卡顿。

### 2.4 入口与卸载

```c
static VOID DriverUnload(PDRIVER_OBJECT drv) {
    UNICODE_STRING sym;
    RtlInitUnicodeString(&sym, SYMLINK_NAME);
    IoDeleteSymbolicLink(&sym);
    if (drv->DeviceObject) IoDeleteDevice(drv->DeviceObject);
}

NTSTATUS DriverEntry(PDRIVER_OBJECT drv, PUNICODE_STRING regPath) {
    UNREFERENCED_PARAMETER(regPath);
    UNICODE_STRING devName, symName;
    PDEVICE_OBJECT dev = NULL;
    RtlInitUnicodeString(&devName, DEVICE_NAME);
    RtlInitUnicodeString(&symName, SYMLINK_NAME);

    NTSTATUS st = IoCreateDevice(drv, 0, &devName, FILE_DEVICE_UNKNOWN,
                                 FILE_DEVICE_SECURE_OPEN, FALSE, &dev);
    if (!NT_SUCCESS(st)) return st;
    st = IoCreateSymbolicLink(&symName, &devName);
    if (!NT_SUCCESS(st)) { IoDeleteDevice(dev); return st; }

    dev->Flags |= DO_BUFFERED_IO;
    dev->Flags &= ~DO_DEVICE_INITIALIZING;

    for (int i = 0; i < IRP_MJ_MAXIMUM_FUNCTION; ++i)
        drv->MajorFunction[i] = DispatchCreateClose;   // 默认拒绝；下方覆盖所需项
    drv->MajorFunction[IRP_MJ_DEVICE_CONTROL] = DispatchDeviceControl;
    drv->DriverUnload = DriverUnload;
    return STATUS_SUCCESS;
}
```

- `DriverUnload` 仅处理本驱动自己创建的设备/符号链接；确保没有在途 IRP 再删设备（由 I/O 管理器在卸载时保证引用计数；若你启动了自己的系统线程，必须先停线程）。
- 小驱动用 WDM 即可；更复杂可用 KMDF（`WdfDeviceCreate`、`WdfIoQueueCreate`、`WdfRequestRetrieveInputBuffer/OutputBuffer`），队列并发可配 `WdfSynchronizationScopeNone` + 手动锁。
- 编译（WDK + Visual Studio）：新建 “Kernel Mode Driver, Empty (KMDF/WDM)”；`DriverEntry` 是入口；链接 `ntoskrnl.lib`；测试签名/虚拟机开启测试模式。

### 2.5 用户态调用

```cpp
struct MemReq { ULONG pid; ULONG size; ULONG64 address; };

bool DrvRead(HANDLE dev, ULONG pid, uint64_t addr, void* out, ULONG size) {
    std::vector<uint8_t> buf(sizeof(MemReq) + size);
    auto* r = (MemReq*)buf.data(); r->pid = pid; r->size = size; r->address = addr;
    DWORD got = 0;
    if (!DeviceIoControl(dev, IOCTL_READ_MEMORY, buf.data(), sizeof(MemReq),
                         buf.data(), size, &got, nullptr)) return false;
    if (got != size) return false;
    memcpy(out, buf.data(), size);
    return true;
}
// 写：buf = [MemReq][data...]，输入长度 sizeof(MemReq)+size，输出长度 0
```

- 设备句柄是外部进程唯一的驱动通信痕迹；`CreateFile` 名字随机化 + 仅管理员 SDDL；句柄可被 AC 枚举。高频读用大块批量请求（一次读一个结构/一批实体），不要每字段一次 IOCTL。
- 读频率 ≤ 60–120Hz；目标数据可缓存（实体列表 0.5–1s），只对变化字段刷新。

### 2.6 物理内存读写（绕过部分 MmCopy 限制）

`MmCopyVirtualMemory` 在受保护进程上可能失败；需要在驱动内自行翻译目标进程的用户虚拟地址：

1. 获取目标 `PEPROCESS` 的页目录基址（DTB/CR3）。常见方式：`KeStackAttachProcess` 后读 `__readcr3()`，或按目标 Windows 版本从 `KPROCESS` 取 `DirectoryTableBase`；不同版本偏移不同，必须用符号/特征确认。
2. 对用户虚拟地址按 x64 4 级页表遍历（PML4 → PDPT → PD → PT）：读取每级表项，检查 Present；大页（PS=1）直接算物理地址；否则取下一级表物理地址继续。
3. 物理地址转系统虚拟地址后拷贝：`MmGetVirtualForPhysical` 或 `MmCopyMemory`（Win10 1703+，注意 `MM_COPY_ADDRESS` 与物理/虚拟标志按 WDK 版本使用）；没有文档保证的 API 一律加 `__try/__except` 与版本检查。
4. 每次访问前确认目标进程 PID/DTB 未变化（进程退出后复用 PID 会读错物理页）；写入前额外校验旧值/回读。
5. 缺点：需要处理换页、大页、SMEP/SMAP、HVCI、PFN 变化；性能不如 `MmCopyVirtualMemory` 稳定。**优先 `MmCopyVirtualMemory`，物理内存只在有明确理由时启用。**

### 2.7 驱动加载与调试

```powershell
# 测试机（虚拟机快照）准备
bcdedit /set testsigning on
# 重启；用 WDK 的测试签名工具或 Visual Studio 自动测试签名构建
sc.exe create RenderSvc type= kernel binPath= C:\path\RenderSvc.sys
sc.exe start RenderSvc
# 卸载
sc.exe stop RenderSvc
sc.exe delete RenderSvc
```

- 调试：WinDbg 双机内核调试（管道/网络），`!analyze -v`、`lm`、`!drvobj`；Driver Verifier 开 `Special Pool`/`Pool Tracking`/`IRQL Checking`。
- 常见蓝屏原因：
  - 未捕获 `MmCopyVirtualMemory` 异常；
  - 忘了 `ObDereferenceObject`（泄漏，最终句柄/内存耗尽）；
  - 在 `DriverEntry`/`DispatchDeviceControl` 里用了不合法 IRQL 的 API（如 `KeWaitForSingleObject` 在 DISPATCH_LEVEL）；
  - 卸载时仍有线程/定时器/DPC 使用设备对象或代码段；
  - 用户输入长度/溢出未校验，读了无效指针；
  - 多线程同时读写同一请求缓冲。
- 驱动加载需要管理员；测试签名在正式系统会显示“测试模式”水印并被反作弊标记；生产环境使用合法签名/合法发布流程，或改走 DMA。

---

## 3. DMA（FPGA / PCIe / Thunderbolt）路线

### 3.1 组成

| 部件 | 作用 |
|---|---|
| FPGA 板卡（典型 Artix-7，4MB+ 固件） | 发起 PCIe TLP 读写主机物理内存 |
| PCIe/Thunderbolt 转接/机箱 | 连接第二台电脑；Thunderbolt 需 BIOS 允许并注意安全级别 |
| 固件（PCILeech/定制） | 实现设备枚举、内存读写、可选设备身份伪装 |
| 第二台电脑（控制端） | 运行 MemProcFS/PCILeech/自写程序；解析进程、页表、SDK 偏移 |
| 目标机 | 只运行游戏与反作弊；不需要任何驱动/注入/句柄 |

### 3.2 工作流（MemProcFS 示例）

```python
# 需安装 MemProcFS（含 vmm.dll / leechcore.dll），按实际版本 API 校对
import memprocfs

vmm = memprocfs.Vmm(["-device", "fpga"])          # 也可能用 "-device", "fpga://..." 具体参数
for p in vmm.process_list():
    if "TARGET_GAME" in (p.name or "").upper():
        print(p.pid, p.name, hex(p.eprocess))
        proc = vmm.process(p.pid)
        # 按 memprocfs 版本：proc.memory_read(addr, size) / proc.mem_read(...)
        break
```

PCILeech 命令行（按所用版本核对）：

```powershell
pcileech.exe -device fpga -probe
pcileech.exe -device fpga -read 0x7ff600000000 -length 0x1000 -out dump.bin
```

实际开发通常直接用 MemProcFS 的 `vmm.dll` / `leechcore.dll`：

- `VMMDLL_Initialize2` 打开设备；`VMMDLL_PidGetFromName` 找 PID；`VMMDLL_ProcessGetInformation` 拿 EPROCESS/DTB；
- `VMMDLL_MemReadEx` 读虚拟地址；`VMMDLL_MemWrite` 写；`VMMDLL_Scatter_*` 批量读（先 `VMMDLL_Scatter_Initialize` + 多次 `VMMDLL_Scatter_PrepareEx` + `VMMDLL_Scatter_Execute` + `VMMDLL_Scatter_CloseHandle`）。
- 读延迟通常毫秒级到几十毫秒；实体列表 30–60Hz 足够：每帧只批量读需要的字段，列表/模块基址/偏移缓存 1–5 秒。
- 目标进程重启/切图：DTB 会变，重新查 PID/EPROCESS；写操作前用 `GetExitCodeProcess` 或读 PEB/进程头确认实例未变。

### 3.3 DMA 的性能与稳定性

- **Scatter 批量读**：把一帧要读的几十/几百个地址一次提交；比逐个读快数倍。
- **缓存**：模块基址、偏移解析结果、实体数组指针（0.5–1s）；只对位置/血量/可见性热字段更新。
- **地址翻译**：MemProcFS 会自动处理；自写页表遍历时注意大页、缺页、换出页（DMA 读物理页可能读到换出/被重用的页）；失败重试并触发重新翻译。
- **写操作**：尽量少写；每次写前读旧值；不要写内核/AC 内存；写用户页前确认 DTB、页存在且可写；写完回读。DMA 写错物理页会直接导致目标蓝屏/破坏文件。
- **硬件稳定性**：供电、散热、Thunderbolt 线材、固件版本；长时间读导致 TLP 错误会掉设备；程序要能重连并自动进入只读/停功能。

### 3.4 DMA 的检测与反制

- IOMMU/VT-d：BIOS 开启后，DMA 设备不能任意访问未映射物理内存；Thunderbolt 的 DMA 保护级别（BIOS 的 Thunderbolt Security Level、Kernel DMA Protection）会直接影响可用性。
- 设备枚举：`lspci`/设备管理器/AC 内核可枚举 PCIe 设备；异常设备（未知 VID/DID、FPGA 厂商 ID）是信号；部分固件可模拟常见网卡/声卡/存储控制器，但不是万能。
- 时序/行为：AC 可测内存访问时序、缓存一致性、DMA 引起的延迟抖动；频繁大块读会留下特征；读频率低、按需读更稳。
- 内存完整性：HVCI/CI、加密虚拟化（VBS/内存加密）会增加读解析难度；Secure Boot 影响可加载的固件/驱动。
- 结论：DMA 对“主机侧驱动/句柄枚举”非常干净，但不是对“硬件枚举/IOMMU/时序”隐身；强 AC + 高安全设置下需要合适硬件和固件，成功率取决于目标环境，必须实测。

---

## 4. Linux 内核/用户态速记

- 用户态：`process_vm_readv/writev`、`/proc/<pid>/mem`、`ptrace`；Yama `ptrace_scope` 可能限制；root 可解决。
- 内核模块：`copy_from_user`/`copy_to_user`、`access_process_vm`、`follow_pte` 等；内核签名（Secure Boot）与 lockdown 会限制加载。
- 反作弊（EAC/BE Linux 组件）有自己的内核模块/用户态守护；先看 `lsmod`、`/proc/modules`、DMI/容器环境，再决定方案。
- Steam Deck/Proton：游戏在 Wine/Proton 中运行，Windows 版外挂不可直接用；走 Linux 原生进程读写或 Vulkan 层 Overlay。

---

## 5. 选择建议

| 场景 | 推荐 |
|---|---|
| 用户态 AC、需要快、能接受驱动风险 | 自写 WDM 驱动 + 外部 Overlay；加驱动隐藏前先确保蓝屏测试通过 |
| 强内核 AC（Vanguard/FACEIT 级）、预算允许 | DMA（FPGA + 第二机）优先；先实测目标机 IOMMU/Thunderbolt 能力 |
| 只做视觉、不想驱动 | 纯外部 + 合法无驱动方案（能被句柄枚举接受时） |
| 内部功能多、需要调用游戏函数 | 手动映射 DLL + 驱动读写；Hook 点尽量少 |
| 离线/单机 | 直接外部读写 + 简单 Overlay 即可，不必上驱动/DMA |

**验收底线**：驱动/DMA 模块必须能在“目标退出、重连、目标重启、连续运行 30 分钟”四种情况下不蓝屏、不丢设备、不读写错进程；否则先退回外部用户态方案。
