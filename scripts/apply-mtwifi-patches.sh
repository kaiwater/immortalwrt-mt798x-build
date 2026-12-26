#!/bin/sh
# Apply archived mt_wifi patches to a chasey 25.12 source tree.
#
# Usage: sh scripts/apply-mtwifi-patches.sh <openwrt-tree>
#
# Classifies each patches/mt_wifi/*.patch by its first diff target:
#   - package/mtk/drivers/mt_wifi/... -> copy into driver patches-7673/
#     (buildroot quilt applies them when compiling kmod-mt_wifi)
#   - anything else (e.g. package/mtk/applications/luci-app-mtwifi-cfg/...)
#     -> git apply at the source tree root, idempotent when already applied
set -eu

SRC=${1:-}
[ -n "$SRC" ] && [ -d "$SRC" ] || {
	echo "usage: $0 <openwrt-source-tree>" >&2
	exit 2
}
REPO=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PDIR=${MTWIFI_PATCH_DIR:-"$REPO/patches/mt_wifi"}
[ -d "$PDIR" ] || { echo "ERROR: patch dir missing: $PDIR" >&2; exit 1; }

driver_dst="$SRC/package/mtk/drivers/mt_wifi/patches-7673"
for p in "$PDIR"/*.patch; do
	[ -f "$p" ] || continue
	name=${p##*/}
	target=$(sed -n -e 's|^diff --git a/||p' -e 's|^+++ b/||p' "$p" | head -n 1)
	[ -n "$target" ] || { echo "ERROR: cannot parse patch target: $p" >&2; exit 1; }
	case "$target" in
		mt_wifi/*|package/mtk/drivers/mt_wifi/*)
			[ -d "$driver_dst" ] || {
				echo "ERROR: driver patch dir missing: $driver_dst" >&2
				exit 1
			}
			cp -f "$p" "$driver_dst/$name"
			echo "driver patch: $name"
			;;
		*)
			if git -C "$SRC" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
				if git -C "$SRC" apply --reverse --check "$p" >/dev/null 2>&1; then
					echo "root patch already applied: $name"
				else
					git -C "$SRC" apply --check "$p"
					git -C "$SRC" apply "$p"
					echo "root patch applied: $name"
				fi
			else
				(cd "$SRC" && patch -p1 --forward --dry-run < "$p" >/dev/null && patch -p1 --forward < "$p" >/dev/null)
				echo "root patch applied (patch -p1): $name"
			fi
			;;
	esac
done
