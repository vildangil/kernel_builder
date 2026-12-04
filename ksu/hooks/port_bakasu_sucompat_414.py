#!/usr/bin/env python3
"""Wire BakaSU/SUSFS su-path probes on rosemary Linux 4.14.

BakaSU's SUSFS variants of stat/faccessat use struct filename **, which
matches newer integrated SUSFS syscall lookup paths, NOT rosemary 4.14's
const char __user * syscall wrappers. Select BakaSU's older userspace-pointer
variant for this kernel, then enable only the matching manual call sites
when CONFIG_KSU_SUSFS is selected. This preserves the original Linux lookup.
Abort on any source-layout change: never guess kernel modifications.
"""
from pathlib import Path


def replace_exact(source: str, before: str, after: str, name: str, count: int = 1) -> str:
    found = source.count(before)
    if found != count:
        raise RuntimeError(f"{name}: expected {count} anchors; got {found}")
    return source.replace(before, after)


def main():
    mk = Path("Makefile").read_text()
    if "VERSION = 4\n" not in mk or "PATCHLEVEL = 14\n" not in mk:
        raise RuntimeError("This BakaSU hook adaptation is only for Linux 4.14")

    su = Path("KernelSU/kernel/feature/sucompat.c")
    src = su.read_text()
    for symbol in ("ksu_handle_faccessat", "ksu_handle_stat"):
        before = f"#ifdef CONFIG_KSU_SUSFS\nint {symbol}(int *dfd, struct filename **filename,"
        after = (f"#if defined(CONFIG_KSU_SUSFS) && "
                 f"LINUX_VERSION_CODE >= KERNEL_VERSION(5, 10, 0)\n"
                 f"int {symbol}(int *dfd, struct filename **filename,")
        src = replace_exact(src, before, after, f"BakaSU {symbol}")
    su.write_text(src)

    # sucompat.h declares the same functions using the newer struct filename
    # signatures whenever SUSFS is selected. Match its ABI to the C file on
    # Linux 4.14 or Clang rejects both definitions with conflicting types.
    header = Path("KernelSU/kernel/feature/sucompat.h")
    header_src = header.read_text()
    header_src = replace_exact(
        header_src,
        "#ifdef CONFIG_KSU_SUSFS\nint ksu_handle_faccessat(",
        "#if defined(CONFIG_KSU_SUSFS) && "
        "LINUX_VERSION_CODE >= KERNEL_VERSION(5, 10, 0)\n"
        "int ksu_handle_faccessat(",
        "BakaSU sucompat.h signatures",
    )
    header.write_text(header_src)

    manual_guard = "#ifdef CONFIG_KSU_MANUAL_HOOK"
    shared_guard = "#if defined(CONFIG_KSU_MANUAL_HOOK) || defined(CONFIG_KSU_SUSFS)"
    op = Path("fs/open.c")
    src = op.read_text()
    src = replace_exact(src, manual_guard, shared_guard, "fs/open.c guards", count=2)
    op.write_text(src)

    stat = Path("fs/stat.c")
    src = stat.read_text()
    src = replace_exact(src,
        manual_guard + "\nextern int ksu_handle_stat(",
        shared_guard + "\nextern int ksu_handle_stat(",
        "fs/stat.c declarations")
    stat_call = (manual_guard + "\n"
                 "\tksu_handle_stat(&dfd, &filename, &flag);\n#endif")
    shared_call = (shared_guard + "\n"
                   "\tksu_handle_stat(&dfd, &filename, &flag);\n#endif")
    src = replace_exact(src, stat_call, shared_call, "fs/stat.c stat calls", count=2)

    # BakaSU's SUSFS inline hook check requires ksu_handle_vfs_fstat in
    # fs/stat.c. It grows init.rc's fstat size for BakaSU's injected rc.
    statx_fd_before = (
        "int vfs_statx_fd(unsigned int fd, struct kstat *stat,\n"
        "\t\t u32 request_mask, unsigned int query_flags)\n"
        "{\n")
    statx_fd_after = (
        "#ifdef CONFIG_KSU_SUSFS\n"
        "extern void ksu_handle_vfs_fstat(int fd, loff_t *kstat_size_ptr);\n"
        "#endif\n"
        + statx_fd_before)
    src = replace_exact(src, statx_fd_before, statx_fd_after,
                        "fs/stat.c vfs_statx_fd declaration")
    getattr_before = (
        "\t\terror = vfs_getattr(&f.file->f_path, stat,\n"
        "\t\t\t\t    request_mask, query_flags);\n"
        "\t\tfdput(f);\n")
    getattr_after = (
        "\t\terror = vfs_getattr(&f.file->f_path, stat,\n"
        "\t\t\t\t    request_mask, query_flags);\n"
        "#ifdef CONFIG_KSU_SUSFS\n"
        "\t\tif (!error)\n"
        "\t\t\tksu_handle_vfs_fstat(fd, &stat->size);\n"
        "#endif\n"
        "\t\tfdput(f);\n")
    src = replace_exact(src, getattr_before, getattr_after,
                        "fs/stat.c vfs_statx_fd hook")
    stat.write_text(src)

    print("BakaSU 4.14 SUSFS: restored stat/faccessat su probes + vfs_fstat hook with compatible ABI")


if __name__ == "__main__":
    main()
