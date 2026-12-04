#!/usr/bin/env python3
"""Exact-anchor fixups used by regen_r32.sh. Abort on any mismatch."""
import re, sys
from pathlib import Path

def rep(path, a, b, n=1):
    p = Path(path); s = p.read_text()
    if s.count(a) != n:
        raise SystemExit(f"{path}: expected {n} anchor(s), got {s.count(a)}: {a[:70]!r}")
    p.write_text(s.replace(a, b))

def cleanup():
    # unifdef leaves a double blank line where the KSU input hook was; the
    # builder's inline-hook script anchors on the upstream layout.
    rep("drivers/input/input.c",
        "\tunsigned long flags;\n\n\n\tif (is_event_supported(type, dev->evbit, EV_MAX)) {",
        "\tunsigned long flags;\n\n\tif (is_event_supported(type, dev->evbit, EV_MAX)) {")

def headers(patch):
    # The SUSFS port rewrites both headers from line 4/2 to EOF; rebuild the
    # post-image from the patch body plus the untouched leading lines.
    p = Path(patch).read_text()
    for h, keep in (("susfs", 3), ("susfs_def", 1)):
        m = re.search(r"diff --git a/include/linux/%s\.h .*?\n@@[^\n]*\n(.*?)(?=\ndiff --git|\Z)" % h, p, re.S)
        body = [l[1:] for l in m.group(1).split("\n") if l[:1] in (" ", "+")]
        orig = Path(f"/tmp/.r32_{h}.h.orig").read_text().split("\n")
        Path(f"include/linux/{h}.h").write_text("\n".join(orig[:keep] + body) + "\n")

def susfs():
    # 1) avc: fuzzy apply landed the spoof block under the ssid branch.
    p = Path("security/selinux/avc.c"); s = p.read_text()
    i = s.index("\n#ifdef CONFIG_KSU_SUSFS\n\tif (static_branch_likely(&susfs_is_avc_log_spoofing_enabled))")
    j = s.index("#endif\n", i) + len("#endif\n")
    blk = s[i:j]; s = s[:i] + s[j:]
    s = s.replace('\tif (rc)\n\n\t\taudit_log_format(ab, "ssid=%d", ssid);',
                  '\tif (rc)\n\t\taudit_log_format(ab, "ssid=%d", ssid);', 1)
    a = "\trc = security_sid_to_context(state, tsid, &scontext, &scontext_len);\n"
    assert s.count(a) == 1
    p.write_text(s.replace(a, a + blk + "\n", 1))
    # 2) task_mmu: smap_gather_stats() is void on this tree.
    rep("fs/proc/task_mmu.c",
        "\tif (vma->vm_file && SUSFS_IS_INODE_SUS_MAP(file_inode(vma->vm_file)))\n\t\treturn 0;",
        "\tif (vma->vm_file && SUSFS_IS_INODE_SUS_MAP(file_inode(vma->vm_file)))\n\t\treturn;")
    # 3) readdir: the native old_readdir hunk landed in the compat variant
    #    (which therefore already has it); add it to the native one.
    p = Path("fs/readdir.c"); s = p.read_text()
    i = s.index("SYSCALL_DEFINE3(old_readdir, unsigned int, fd,"); j = s.index("\n}\n", i)
    f = s[i:j]
    assert "susfs" not in f and ".ctx.actor = fillonedir" in f
    f = f.replace("\t\t.dirent = dirent\n\t};\n",
                  "\t\t.dirent = dirent\n\t};\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tint path_err = -EINVAL;\n\tstruct path path;\n#endif\n", 1)
    f = f.replace("\t\treturn -EBADF;\n\n", """\t\treturn -EBADF;

#ifdef CONFIG_KSU_SUSFS_SUS_PATH
\tif (f.file->f_inode->i_sb->s_magic == FUSE_SUPER_MAGIC) {
\t\tpath_err = susfs_get_data_path(&path);
\t\tif (!path_err) {
\t\t\tbuf.sb = path.dentry->d_inode->i_sb;
\t\t\tgoto orig_flow;
\t\t}
\t}
\tbuf.sb = f.file->f_inode->i_sb;

orig_flow:
#endif
""", 1)
    assert f.endswith("\tfdput_pos(f);\n\treturn error;")
    f = f[:-len("\treturn error;")] + "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tif (!path_err)\n\t\tpath_put(&path);\n#endif\n\treturn error;"
    s = s[:i] + f + s[j:]
    assert s.count("SYSCALL_DEFINE3(old_readdir") == 2 and s.count("susfs_get_data_path(&path)") >= 2
    p.write_text(s)

def exec_hooks():
    f = "fs/exec.c"
    rep(f, "/*\n * sys_execve() executes a new program.\n */\nstatic int __do_execve_file(",
        "/*\n * sys_execve() executes a new program.\n */\n#ifdef CONFIG_KSU_MANUAL_HOOK\n"
        "extern int ksu_handle_execveat(int *fd, struct filename **filename_ptr,\n"
        "\t\t\t\tvoid *argv, void *envp, int *flags);\n"
        "extern int ksu_handle_post_execveat(int *fd,\n\t\t\t\tstruct filename **filename_ptr,\n"
        "\t\t\t\tvoid *argv, void *envp, int *flags,\n\t\t\t\tint *retval);\n#endif\n\n"
        "static int __do_execve_file(")
    rep(f, "\t\t\t    int flags, struct file *file)\n{\n\tchar *pathbuf = NULL;\n"
           "\tstruct linux_binprm *bprm;\n\tstruct files_struct *displaced;\n\tint retval;\n\n",
        "\t\t\t    int flags, struct file *file)\n{\n\tchar *pathbuf = NULL;\n"
        "\tstruct linux_binprm *bprm;\n\tstruct files_struct *displaced;\n\tint retval;\n\n"
        "#ifdef CONFIG_KSU_MANUAL_HOOK\n\t/* do_execve_file() passes a NULL filename */\n"
        "\tif (filename)\n\t\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);\n#endif\n\n")
    post = ("#ifdef CONFIG_KSU_MANUAL_HOOK\n\tif (filename)\n"
            "\t\tksu_handle_post_execveat(&fd, &filename, &argv, &envp, &flags, &retval);\n#endif\n")
    rep(f, "\tkfree(pathbuf);\n\tif (filename)\n\t\tputname(filename);\n\tif (displaced)\n\t\tput_files_struct(displaced);",
        "\tkfree(pathbuf);\n" + post + "\tif (filename)\n\t\tputname(filename);\n\tif (displaced)\n\t\tput_files_struct(displaced);")
    rep(f, "out_ret:\n\tif (filename)\n\t\tputname(filename);",
        "out_ret:\n" + post + "\tif (filename)\n\t\tputname(filename);")

if __name__ == "__main__":
    {"cleanup": cleanup, "headers": lambda: headers(sys.argv[2]), "susfs": susfs, "exec": exec_hooks}[sys.argv[1]]()
