#!/usr/bin/env bash
# One-time generator: turns blackside_r32 (SUSFS 1.5.11 + old KSU hooks) into
# a tree that accepts the builder's BakaSU + SUSFS 2.3.0 pipeline, and emits
# exact patches. Run from the kernel root. $1 = kernel_builder checkout.
set -euo pipefail
KB=$(realpath "$1"); T=$(dirname "$(realpath "$0")")
git diff --quiet && git diff --cached --quiet || { echo "dirty tree" >&2; exit 1; }
base=$(git rev-parse HEAD)
git show HEAD:include/linux/susfs.h > /tmp/.r32_susfs.h.orig
git show HEAD:include/linux/susfs_def.h > /tmp/.r32_susfs_def.h.orig

# 1) strip SUSFS 1.5.11 and legacy KernelSU(-Next) hooks
syms=$(grep -rhoE "CONFIG_KSU[A-Z0-9_]*" --include=*.c --include=*.h . | sort -u | sed 's/^/-U/')
for f in $(grep -rlE "CONFIG_KSU" --include=*.c --include=*.h . | grep -v susfs); do
  unifdef $syms -o "$f" "$f" || [ $? -eq 1 ]
done
git rm -q fs/susfs.c include/linux/susfs.h include/linux/susfs_def.h
sed -i '/obj-$(CONFIG_KSU_SUSFS) += susfs.o/d' fs/Makefile
python3 "$T/fixups.py" cleanup
printf '\nCONFIG_KSU=y\n' >> arch/arm64/configs/rosemary_defconfig
git add -A; git -c user.name=r32 -c user.email=r32@local commit -qm r32-clean
clean=$(git rev-parse HEAD)

# 2) SUSFS 2.3.0 (builder's port) on the clean tree
P="$KB/ksu/sus/test-susfs.patch"
python3 "$T/fixups.py" headers "$P"
git apply -C1 --reject --exclude=include/linux/susfs.h --exclude=include/linux/susfs_def.h "$P" 2>/dev/null || true
for r in $(git status --porcelain | awk '/\.rej$/{print $2}'); do
  f=${r%.rej}
  [[ -f "$f" ]] && tail -n +2 "$r" | sed "1i --- a/$f\n+++ b/$f" | patch -s -p1 -F3 --no-backup-if-mismatch -r /dev/null "$f" || true
  rm -f "$r"
done
python3 "$T/fixups.py" susfs
git add -A; git -c user.name=r32 -c user.email=r32@local commit -qm r32-susfs

# 3) BakaSU manual hooks (exec.c differs on this tree)
M="$KB/ksu/hooks/test_resukisu_hooks.patch"
git apply -C1 --exclude=fs/stat.c --exclude=fs/exec.c "$M"
python3 "$T/fixups.py" exec
git add -A; git -c user.name=r32 -c user.email=r32@local commit -qm r32-hooks

mkdir -p "$KB/ksu/r32"
git diff --binary "$base" "$clean" > "$KB/ksu/r32/01-drop-builtin-susfs-1.5.11.patch"
git diff --binary "$clean" HEAD > "$KB/ksu/r32/02-susfs-2.3.0-and-hooks.patch"
git reset -q --hard "$base"
echo "patches written to $KB/ksu/r32"
