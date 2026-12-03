# 2026-12-03 — RAX3000Me 256M：实机刷入 PassWall + OpenClash 版

## 背景

`rax3000me-256m-20261202` 发布时包含两个系统镜像：

```text
PassWall            b3b24e72…  51,642,649
PassWall + OpenClash 1808c016…  70,517,017
```

现场 256M 设备此前只刷了 PassWall 版；OpenClash 版已构建、归档并发布，
但没有实机验证。本次把该设备升级到 PassWall + OpenClash 版。

## 前置检查

```text
model            CMCC RAX3000Me
board            cmcc,rax3000me
ubi 分区          0x0fa80000（250 MiB，已是新布局 → 路径 A，只刷系统）
overlay          171.6 MiB（刷前）
当前固件          ImmortalWrt 25.12-SNAPSHOT r0-458d2f7 / 6.12.116
当前包            passwall + xray-core + sing-box，无 openclash
```

配置备份：

```text
sysupgrade -b /tmp/backup-rax3000me-<ts>.tar.gz
8,899,089 bytes
sha256 3594d170b6266496fc21135703a48a775740879fd4b1d870fd46bb7ac4985cef
（已取回本地保存）
```

## 刷写

```text
镜像    rax3000me-256m-sysupgrade-openclash.itb
大小    70,517,017
sha256  1808c01619eaf210d572c9b0892aecf77e48dc7611151345c6ce3fedb71a012e
校验    设备上 sha256sum 一致；sysupgrade -T → Signature check OK
命令    sysupgrade /tmp/rax3000me-256m-sysupgrade-openclash.itb
配置    保留（未加 -n）
```

## 刷后验收

```text
model / board     CMCC RAX3000Me / cmcc,rax3000me
固件              ImmortalWrt 25.12-SNAPSHOT r0-458d2f7
内核              6.12.116
ubi               0x0fa80000（250 MiB 布局）
overlay           154.9 MiB，可用 139.8 MiB
LAN               192.168.12.1/22（保留）
WAN               DHCP，地址未变
无线              2.4G / 5G 全部 SSID 正常
DNS               经 LAN 地址解析正常
出网              gstatic 204、cloudflare 200、github 200
```

包与服务：

```text
luci-app-passwall     installed
luci-app-openclash    installed
xray-core             installed
sing-box              installed
dnsmasq-full          installed
kmod-tun              installed

/etc/openclash/core/clash_meta   13,376,688 bytes
passwall    enabled（运行中）
openclash   enabled（开机启动），但 uci openclash.config.enable=0
```

说明：OpenClash 默认关闭，避免和 PassWall 同时接管流量；需要时在 LuCI 里
单独启用 OpenClash 并停用 PassWall。

## 文档修正

部署手册里的文件哈希表把 `recovery.itb` 和 `sysupgrade-openclash.itb`
的 sha256 写反了；`SHA256SUMS.txt` 和 GitHub Release 的 digest 是正确的。
本次已修正：

```text
recovery.itb             ade2f6b258c7bb64e93e59da48c6eff2…
sysupgrade-openclash.itb 1808c01619eaf210d572c9b0892aecf7…
```

## 备注

- 本次没有重新构建、没有新增 release；只是把已发布的 OpenClash 镜像刷到设备。
- Google/YouTube 直连测试返回 000，但 gstatic/Cloudflare/GitHub 正常，
  属于节点/线路策略问题，不是固件问题。
- 若以后从旧布局迁移，仍然只替换 FIP、不动 BL2；BL2 是 DDR4 版。
