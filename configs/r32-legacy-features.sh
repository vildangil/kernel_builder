#!/usr/bin/env bash
# Restore old BlackSide (evolution) features listed in r32-legacy.config.
set -euo pipefail
outside="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
config=arch/arm64/configs/rosemary_defconfig
[[ -f "$config" && -f scripts/config ]] || { echo "Run from the kernel source root" >&2; exit 2; }
while IFS= read -r line; do
  case "$line" in
    CONFIG_*=*) key="${line%%=*}"
      sed -i "/^${key}=/d; /^# ${key} is not set\$/d" "$config"
      echo "$line" >> "$config" ;;
  esac
done < "$outside/configs/r32-legacy.config"
echo "Restored legacy BlackSide features"
