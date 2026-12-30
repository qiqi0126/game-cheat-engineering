// kernel_driver.c — WDM kernel read/write template for Windows 10/11 x64
// Build: WDK + Visual Studio "Kernel Mode Driver, Empty (WDM)"; test-sign in a VM/snapshot first.
// Device name, symlink and IOCTL codes below are PLACEHOLDERS: randomize them per build.
// Scope: only read/write the target process's user-mode memory. Do not expose arbitrary kernel R/W.

#include <ntifs.h>
#include <ntstrsafe.h>

#define DEV_NAME    L"\\Device\\RenderSvc_7f3a"
#define SYM_NAME    L"\\DosDevices\\RenderSvc_7f3a"

#define IOCTL_READ_MEMORY   CTL_CODE(FILE_DEVICE_UNKNOWN, 0x8A1, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_WRITE_MEMORY  CTL_CODE(FILE_DEVICE_UNKNOWN, 0x8A2, METHOD_BUFFERED, FILE_ANY_ACCESS)

#define MAX_XFER 0x100000UL  // 1 MiB per request

// All structs are METHOD_BUFFERED: SystemBuffer is kernel memory managed by the I/O manager.
typedef struct _MEM_READ_REQ {
    ULONG   pid;
    ULONG   size;
    ULONG64 address;
} MEM_READ_REQ;

// Input is header + data, where data starts at FIELD_OFFSET(MEM_WRITE_REQ, data).
typedef struct _MEM_WRITE_REQ {
    ULONG   pid;
    ULONG   size;
    ULONG64 address;
    UCHAR   data[1];
} MEM_WRITE_REQ;

static NTSTATUS ReadTargetMemory(ULONG pid, ULONG64 address, ULONG size, PVOID out)
{
    PEPROCESS process = NULL;
    NTSTATUS status;
    SIZE_T copied = 0;

    if (pid == 0 || out == NULL || size == 0 || size > MAX_XFER) return STATUS_INVALID_PARAMETER;
    if (address < 0x10000ULL || address > 0x00007FFFFFFEFFFFULL) return STATUS_INVALID_ADDRESS;
    if (size > 0x00007FFFFFFEFFFFULL - address) return STATUS_INVALID_ADDRESS;

    status = PsLookupProcessByProcessId((HANDLE)(ULONG_PTR)pid, &process);
    if (!NT_SUCCESS(status)) return status;

    __try {
        status = MmCopyVirtualMemory(process, (PVOID)(ULONG_PTR)address,
                                     PsGetCurrentProcess(), out, size, KernelMode, &copied);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        status = GetExceptionCode();
    }

    ObDereferenceObject(process);
    if (NT_SUCCESS(status) && copied != size) status = STATUS_PARTIAL_COPY;
    return status;
}

static NTSTATUS WriteTargetMemory(ULONG pid, ULONG64 address, ULONG size, const void* in)
{
    PEPROCESS process = NULL;
    NTSTATUS status;
    SIZE_T copied = 0;

    if (pid == 0 || in == NULL || size == 0 || size > MAX_XFER) return STATUS_INVALID_PARAMETER;
    if (address < 0x10000ULL || address > 0x00007FFFFFFEFFFFULL) return STATUS_INVALID_ADDRESS;
    if (size > 0x00007FFFFFFEFFFFULL - address) return STATUS_INVALID_ADDRESS;

    status = PsLookupProcessByProcessId((HANDLE)(ULONG_PTR)pid, &process);
    if (!NT_SUCCESS(status)) return status;

    __try {
        status = MmCopyVirtualMemory(PsGetCurrentProcess(), (PVOID)in,
                                     process, (PVOID)(ULONG_PTR)address, size, KernelMode, &copied);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        status = GetExceptionCode();
    }

    ObDereferenceObject(process);
    if (NT_SUCCESS(status) && copied != size) status = STATUS_PARTIAL_COPY;
    return status;
}

static NTSTATUS DispatchCreateClose(PDEVICE_OBJECT device, PIRP irp)
{
    UNREFERENCED_PARAMETER(device);
    irp->IoStatus.Status = STATUS_SUCCESS;
    irp->IoStatus.Information = 0;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return STATUS_SUCCESS;
}

static NTSTATUS DispatchUnsupported(PDEVICE_OBJECT device, PIRP irp)
{
    UNREFERENCED_PARAMETER(device);
    irp->IoStatus.Status = STATUS_INVALID_DEVICE_REQUEST;
    irp->IoStatus.Information = 0;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return STATUS_INVALID_DEVICE_REQUEST;
}

static NTSTATUS DispatchDeviceControl(PDEVICE_OBJECT device, PIRP irp)
{
    PIO_STACK_LOCATION sp;
    ULONG code, in_len, out_len;
    PVOID buf;
    NTSTATUS status = STATUS_INVALID_DEVICE_REQUEST;
    ULONG_PTR info = 0;

    UNREFERENCED_PARAMETER(device);
    sp = IoGetCurrentIrpStackLocation(irp);
    code = sp->Parameters.DeviceIoControl.IoControlCode;
    in_len = sp->Parameters.DeviceIoControl.InputBufferLength;
    out_len = sp->Parameters.DeviceIoControl.OutputBufferLength;
    buf = irp->AssociatedIrp.SystemBuffer;

    if (code == IOCTL_READ_MEMORY) {
        if (buf != NULL && in_len >= sizeof(MEM_READ_REQ)) {
            MEM_READ_REQ* req = (MEM_READ_REQ*)buf;
            if (req->size > 0 && req->size <= MAX_XFER && out_len >= req->size) {
                status = ReadTargetMemory(req->pid, req->address, req->size, buf);
                if (NT_SUCCESS(status)) info = req->size;
            } else {
                status = STATUS_BUFFER_TOO_SMALL;
            }
        } else {
            status = STATUS_INFO_LENGTH_MISMATCH;
        }
    } else if (code == IOCTL_WRITE_MEMORY) {
        const ULONG header = FIELD_OFFSET(MEM_WRITE_REQ, data);
        if (buf != NULL && in_len >= header) {
            MEM_WRITE_REQ* req = (MEM_WRITE_REQ*)buf;
            if (req->size > 0 && req->size <= MAX_XFER && in_len - header >= req->size) {
                status = WriteTargetMemory(req->pid, req->address, req->size, req->data);
                if (NT_SUCCESS(status)) info = req->size;
            } else {
                status = STATUS_INVALID_PARAMETER;
            }
        } else {
            status = STATUS_INFO_LENGTH_MISMATCH;
        }
    }

    irp->IoStatus.Status = status;
    irp->IoStatus.Information = info;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return status;
}

static VOID DriverUnload(PDRIVER_OBJECT driver)
{
    UNICODE_STRING sym;
    RtlInitUnicodeString(&sym, SYM_NAME);
    IoDeleteSymbolicLink(&sym);
    if (driver->DeviceObject != NULL) IoDeleteDevice(driver->DeviceObject);
}

NTSTATUS DriverEntry(PDRIVER_OBJECT driver, PUNICODE_STRING registry_path)
{
    UNICODE_STRING dev_name, sym_name;
    PDEVICE_OBJECT device = NULL;
    NTSTATUS status;
    ULONG i;

    UNREFERENCED_PARAMETER(registry_path);
    RtlInitUnicodeString(&dev_name, DEV_NAME);
    RtlInitUnicodeString(&sym_name, SYM_NAME);

    status = IoCreateDevice(driver, 0, &dev_name, FILE_DEVICE_UNKNOWN,
                            FILE_DEVICE_SECURE_OPEN, FALSE, &device);
    if (!NT_SUCCESS(status)) return status;

    status = IoCreateSymbolicLink(&sym_name, &dev_name);
    if (!NT_SUCCESS(status)) {
        IoDeleteDevice(device);
        return status;
    }

    device->Flags |= DO_BUFFERED_IO;
    device->Flags &= ~DO_DEVICE_INITIALIZING;

    for (i = 0; i <= IRP_MJ_MAXIMUM_FUNCTION; ++i)
        driver->MajorFunction[i] = DispatchUnsupported;
    driver->MajorFunction[IRP_MJ_CREATE] = DispatchCreateClose;
    driver->MajorFunction[IRP_MJ_CLOSE] = DispatchCreateClose;
    driver->MajorFunction[IRP_MJ_DEVICE_CONTROL] = DispatchDeviceControl;
    driver->DriverUnload = DriverUnload;

    return STATUS_SUCCESS;
}
