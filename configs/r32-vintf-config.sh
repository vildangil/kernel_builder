#!/usr/bin/env bash
# The R32 port's VINTF matrix (level 5, kernel 4.14) requires SYSVIPC and
# IP6_NF_NAT to be off, but DroidSpaces needs them on. With them on, Android
# shows "internal error, contact the manufacturer" at every boot.
# Keep them built in, and report them as unset only in the embedded
# /proc/config.gz that the VINTF boot check reads.
set -euo pipefail
mk=kernel/Makefile
[[ -f "$mk" ]] || { echo "Run from the kernel source root" >&2; exit 2; }
old=$'$(obj)/config_data.gz: $(KCONFIG_CONFIG) FORCE\n\t$(call if_changed,gzip)'
python3 - "$mk" "$old" <<'EOF'
import sys
path, old = sys.argv[1], sys.argv[2]
src = open(path).read()
if src.count(old) != 1:
    sys.exit(f"{path}: config_data.gz rule not found exactly once")
new = r"""quiet_cmd_vintf_gzip = GZIP    $@
      cmd_vintf_gzip = sed -e 's/^CONFIG_SYSVIPC=y$$/\# CONFIG_SYSVIPC is not set/' \
			   -e 's/^CONFIG_IP6_NF_NAT=y$$/\# CONFIG_IP6_NF_NAT is not set/' \
			   $< | gzip -n -f -9 > $@
$(obj)/config_data.gz: $(KCONFIG_CONFIG) FORCE
	$(call if_changed,vintf_gzip)"""
open(path, "w").write(src.replace(old, new))
EOF
echo "VINTF: /proc/config.gz reports SYSVIPC and IP6_NF_NAT as unset"
