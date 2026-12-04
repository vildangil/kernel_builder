#!/usr/bin/env bash
# Brand the blackside_r32 tree like the evolution BlackSide builds:
# uname "4.14.x-BlackSide-Rosemary-R32" (upstream: "-The-Shorekeeper-NEXT").
# Run from the kernel source root, before any config step or build.
set -euo pipefail
config=arch/arm64/configs/rosemary_defconfig
[[ -f Makefile && -f "$config" ]] || { echo "Run from the kernel source root" >&2; exit 2; }
grep -q '^EXTRAVERSION =' Makefile || { echo "Makefile has no EXTRAVERSION line" >&2; exit 1; }
sed -i 's/^EXTRAVERSION =.*/EXTRAVERSION =/' Makefile
rm -f localversion*
sed -i '/^CONFIG_LOCALVERSION=/d; /^CONFIG_LOCALVERSION_AUTO=/d; /^# CONFIG_LOCALVERSION_AUTO is not set$/d' "$config"
sed -i '1i CONFIG_LOCALVERSION="-BlackSide-Rosemary-R32"\n# CONFIG_LOCALVERSION_AUTO is not set' "$config"
# Shown by the AnyKernel3 installer instead of "(based on evolution kernel)".
echo "based on Shorekeeper r32 kernel" > banner_base
echo "Kernel branding: $(make -s kernelversion)-BlackSide-Rosemary-R32"
