#!/bin/sh
# Only for the RAX3000M/Me and WR30U 7673 + 20261117 profiles.
# The optional second path is an unpacked or staged rootfs.
set -eu
export LC_ALL=C
fail() { echo "mt7981 release check: $*" >&2; exit 1; }
[ "$#" -ge 1 ] && [ "$#" -le 2 ] || fail "usage: $0 OPENWRT [ROOTFS]"
tree=$1
cfg=$tree/.config
pkg=$tree/package/mtk/drivers/mt_wifi
[ -f "$cfg" ] || fail "make defconfig first"
for item in CONFIG_PACKAGE_kmod-mt_wifi=y CONFIG_MTK_CHIP_MT7981=y \
    CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7673=y CONFIG_MTK_WIFI_FW_BIN_LOAD=y \
    CONFIG_MTK_MT_WIFI_MT7981_20261117=y \
    'CONFIG_MTK_MT_WIFI_FIRMWARE_PATH_MT7981="mt7981-fw-20261117"'
do
    key=${item%%=*}
    grep -Fqx "$item" "$cfg" || fail "$key mismatch"
    [ "$(grep -c "^$key=" "$cfg")" -eq 1 ] || fail "$key duplicated"
done
[ "$(grep -Ec '^CONFIG_MTK_MT_WIFI_MT7981_.*=y$' "$cfg")" -eq 1 ] || fail "ambiguous firmware choice"

verify_file() {
    [ -f "$1" ] && [ ! -L "$1" ] || fail "missing or symlink: $1"
    sum=$(sha256sum < "$1") || fail "read failed: $1"
    [ "${sum%% *}" = "$2" ] || fail "SHA256 mismatch: $1"
}
verify_fw() {
    verify_file "$1/WIFI_RAM_CODE_MT7981.bin" 4066ca3118a0b550dbd7d36aa9bd33725a1a2fc4dfb569ae806cc90ee8a1e2e3
    verify_file "$1/7981_WACPU_RAM_CODE_release.bin" 0284e9639ddf861392562b0c68bc9830f0dd819a677728966148afaf6bb7e766
    verify_file "$1/mt7981_patch_e1_hdr.bin" 44d78cb3c8a5b51a7f2647b249eb109e773e1b7c4aa580ecfc54a6c1beeb1d65
}
verify_file "$pkg/patches-7673/9011-mtwifi-owe-transition-bounds.patch" 249f6967f982f948dddb9f970f36178b5bca7cb74a9deb4a755f9e27fea45667
fw=$pkg/files/mt7981-fw-20261117
verify_fw "$fw"
# Package installation copies the whole directory via '*'.
for path in "$fw"/*; do
    case ${path##*/} in
        WIFI_RAM_CODE_MT7981.bin|7981_WACPU_RAM_CODE_release.bin|mt7981_patch_e1_hdr.bin) ;;
        *) fail "unexpected firmware payload: $path" ;;
    esac
done
echo "PASS: MT7981 7673 source selection, firmware and 9011 digest"
if [ "$#" -eq 2 ]; then
    [ -n "$2" ] && [ -d "$2" ] || fail "invalid rootfs path"
    verify_fw "$2/lib/firmware"
    echo "PASS: staged MT7981 WM/WA/ROM"
fi
