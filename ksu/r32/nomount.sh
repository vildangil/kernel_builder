#!/usr/bin/env bash
# NoMount Suite "Prism" engine (CONFIG_NOMOUNT) for the 4.14 r32 kernel, so
# the 00_NoMount-Module metamodule can load modules without mounts.
# Run after susfs_r32.sh (both touch fs/proc/task_mmu.c).
set -euo pipefail
ref="${NOMOUNT_REF:-v1.3.220}"
[[ -f Makefile && -d fs ]] || { echo "Run from the kernel source root" >&2; exit 2; }
src="$(mktemp -d)"; trap 'rm -rf "$src"' EXIT
git clone -q --depth 1 -b "$ref" https://github.com/Bouteillepleine/NoMount-Suite "$src"
# The integration patch's task_mmu.c hunk ends on context that SUSFS changed
# (its SUS_KSTAT block follows the pgoff line), so apply that hook by anchor.
for p in nomount_kernel_integration.patch nomount_fionread_file_ioctl.patch; do
  git apply --check --exclude=fs/proc/task_mmu.c "$src/hookless/patches/$p" || {
    echo "NoMount $p does not apply to this tree" >&2; exit 1; }
  git apply --exclude=fs/proc/task_mmu.c "$src/hookless/patches/$p"
done
python3 - <<'PY'
from pathlib import Path
p = Path("fs/proc/task_mmu.c"); s = p.read_text()
a = ("\t\tdev = inode->i_sb->s_dev;\n\t\tino = inode->i_ino;\n"
     "\t\tpgoff = ((loff_t)vma->vm_pgoff) << PAGE_SHIFT;\n")
if s.count(a) != 1:
    raise SystemExit("fs/proc/task_mmu.c: show_map_vma() dev/ino anchor not found exactly once")
b = ("\t\tdev = inode->i_sb->s_dev;\n\t\tino = inode->i_ino;\n"
     "#ifdef CONFIG_NOMOUNT\n"
     "\t\t{ extern void vfs_map_meta_override(const struct inode *,\n"
     "\t\t\t\t\t\t\t  dev_t *, unsigned long *);\n"
     "\t\t  vfs_map_meta_override(inode, &dev, &ino); }\n"
     "#endif\n"
     "\t\tpgoff = ((loff_t)vma->vm_pgoff) << PAGE_SHIFT;\n")
p.write_text(s.replace(a, b))
PY
cp "$src/hookless/src/nomount.c" "$src/hookless/src/nomount.h" fs/
# Goodix fingerprint (gf_spi_tee.c GF_NETLINK_ROUTE) owns netlink proto 29 on rosemary;
# move NoMount to 30. The module's userspace nm must be built with the same value.
NOMOUNT_NL_PROTO="${NOMOUNT_NL_PROTO:-30}"
sed -i "s/^#define NOMOUNT_NL_PROTO 29$/#define NOMOUNT_NL_PROTO ${NOMOUNT_NL_PROTO}/" fs/nomount.h
grep -q "^#define NOMOUNT_NL_PROTO ${NOMOUNT_NL_PROTO}$" fs/nomount.h || { echo "nomount: failed to set NL proto" >&2; exit 1; }
config=arch/arm64/configs/rosemary_defconfig
sed -i '/^CONFIG_NOMOUNT=/d; /^# CONFIG_NOMOUNT is not set$/d' "$config"
printf '\nCONFIG_NOMOUNT=y\n' >> "$config"
printf 'Includes NoMount engine (%s)\n' "$ref" >> banner_append
echo "NoMount engine $ref integrated"
