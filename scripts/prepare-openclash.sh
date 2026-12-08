#!/bin/sh
set -eu
OC=
for p in package/feeds/*/luci-app-openclash; do
    if [ -e "$p" ]; then
        OC=$(readlink -f "$p")
        break
    fi
done
if [ -z "$OC" ]; then
    echo "luci-app-openclash is not installed in package/feeds" >&2
    exit 1
fi
CORE_DIR=$OC/root/etc/openclash/core
CORE_CACHE=dl/openclash-core-meta-arm64.tar.gz
mkdir -p $CORE_DIR
if [ ! -s $CORE_CACHE ]; then
    curl -fL --retry 3 -o $CORE_CACHE https://raw.githubusercontent.com/vernesong/OpenClash/core/master/meta/clash-linux-arm64.tar.gz
fi
rm -rf $CORE_DIR/.extract
mkdir -p $CORE_DIR/.extract
tar -xzf $CORE_CACHE -C $CORE_DIR/.extract
mv $CORE_DIR/.extract/clash $CORE_DIR/clash_meta
rm -rf $CORE_DIR/.extract
chmod 0755 $CORE_DIR/clash_meta
# 保留 Country.mmdb（约 200K）作为 GEOIP MMDB 兜底；只删大体积 GeoSite 和 chnlist，
# geodata 交给 OpenClash 的 geoip/geosite 自动更新（cron 或手动）。
rm -f $OC/root/etc/openclash/GeoSite.dat $OC/root/etc/openclash/chnlist
RULES=feeds/luci/applications/luci-app-passwall/root/usr/share/passwall/rules
cp -f $RULES/gfwlist $OC/root/etc/openclash/gfwlist
echo "package: $OC"
ls -lh $CORE_DIR/clash_meta $OC/root/etc/openclash/gfwlist
