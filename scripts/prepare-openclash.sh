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
GEO_DIR=$OC/root/etc/openclash

GEOIP_URL=https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/geoip-lite.metadb
GEOSITE_URL=https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/geosite.dat
GEOIP_SHA=4d0b6ee09fd6ba41972dbd3cfb666ef0d5db511047a98d085b707cab7dee077d
GEOSITE_SHA=95ff63fe192d2254a53bf7791af55cce7bece1008c4a3b236bbea4c4fed11275

fetch_verified() { # url out sha
    url=$1
    out=$2
    sha=$3
    if [ -s "$out" ] && [ "$(sha256sum "$out" | cut -d' ' -f1)" = "$sha" ]; then
        return 0
    fi
    rm -f "$out"
    curl -fL --retry 3 -o "$out" "$url" || return 1
    if [ "$(sha256sum "$out" | cut -d' ' -f1)" != "$sha" ]; then
        rm -f "$out"
        return 1
    fi
}

mkdir -p "$CORE_DIR"
if [ ! -s "$CORE_CACHE" ]; then
    curl -fL --retry 3 -o "$CORE_CACHE" https://raw.githubusercontent.com/vernesong/OpenClash/core/master/meta/clash-linux-arm64.tar.gz
fi
rm -rf "$CORE_DIR/.extract"
mkdir -p "$CORE_DIR/.extract"
tar -xzf "$CORE_CACHE" -C "$CORE_DIR/.extract"
mv "$CORE_DIR/.extract/clash" "$CORE_DIR/clash_meta"
rm -rf "$CORE_DIR/.extract"
chmod 0755 "$CORE_DIR/clash_meta"

# 只发布 lite geoip.metadb + 全量 geosite.dat；清掉会优先加载或体积过大的旧文件。
mkdir -p "$GEO_DIR"
rm -f "$GEO_DIR"/Country.mmdb "$GEO_DIR"/country*.mmdb \
      "$GEO_DIR"/GeoIP.dat "$GEO_DIR"/GeoSite.dat \
      "$GEO_DIR"/geosite-lite.dat "$GEO_DIR"/geoip.dat "$GEO_DIR"/chnlist

if ! fetch_verified "$GEOIP_URL" dl/openclash-geoip-lite.metadb "$GEOIP_SHA"; then
    echo "geoip-lite.metadb download or sha256 check failed" >&2
    exit 1
fi
if ! fetch_verified "$GEOSITE_URL" dl/openclash-geosite.dat "$GEOSITE_SHA"; then
    echo "geosite.dat download or sha256 check failed" >&2
    exit 1
fi
cp -f dl/openclash-geoip-lite.metadb "$GEO_DIR/geoip.metadb"
cp -f dl/openclash-geosite.dat "$GEO_DIR/geosite.dat"
# OpenClash 运行时仍按大写 GeoSite.dat 加载；用相对 symlink 兼容。
ln -sf geosite.dat "$GEO_DIR/GeoSite.dat"

mkdir -p "$OC/root/etc/uci-defaults"
cat > "$OC/root/etc/uci-defaults/99-openclash-geo" <<'EOF'
#!/bin/sh
uci -q set openclash.config.geo_auto_update='0'
uci -q set openclash.config.geoip_auto_update='0'
uci -q set openclash.config.geosite_auto_update='0'
uci -q set openclash.config.geoasn_auto_update='0'
uci -q commit openclash
exit 0
EOF
chmod 0755 "$OC/root/etc/uci-defaults/99-openclash-geo"

RULES=feeds/luci/applications/luci-app-passwall/root/usr/share/passwall/rules
if [ -f "$RULES/gfwlist" ]; then
    cp -f "$RULES/gfwlist" "$GEO_DIR/gfwlist"
fi

echo "package: $OC"
ls -lh "$CORE_DIR/clash_meta" "$GEO_DIR/geoip.metadb" "$GEO_DIR/geosite.dat"
