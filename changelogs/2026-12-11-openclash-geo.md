# 2026-12-11 OpenClash geo 数据规范（RAX/WR30U）

`scripts/prepare-openclash.sh` 改为：

- 只注入 lite `geoip.metadb`（408,339 B，sha256 `4d0b6ee0…`）和全量
  `geosite.dat`（4,373,454 B，sha256 `95ff63fe…`）
- 从 MetaCubeX/meta-rules-dat `latest` 下载并校验 sha256；失败即终止构建
- 删除 `Country.mmdb`、`GeoIP.dat`、`GeoSite.dat`、`geosite-lite.dat`、
  `geoip.dat`、`chnlist`
- 保留 `GeoSite.dat -> geosite.dat` 相对 symlink，兼容 OpenClash 运行时
- 注入 `etc/uci-defaults/99-openclash-geo`，关闭 geo 自动更新

本次只准备仓库，未编译。
