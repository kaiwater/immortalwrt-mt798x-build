# mt_wifi 7.6.7.3 补丁（本地基线 8001 + RC2 9001/9002 + v1.1 9004/9005 + v1.2-rc1 9006–9009 + v1.2-rc3 9010 + v1.3-test 9011）

这些补丁随 `kaiwater/immortalwrt-mt798x-build` 发布。工作流在克隆
`chasey-dev/immortalwrt-mt798x-rebase` 25.12 后运行
`scripts/apply-mtwifi-patches.sh <openwrt>`：

- `package/mtk/drivers/mt_wifi/...` 的驱动补丁复制到
  `package/mtk/drivers/mt_wifi/patches-7673/`，由 OpenWrt quilt 按文件名应用；
- 根目录格式补丁（如 `package/mtk/applications/...` 的 LuCI 补丁）在源码树
  根执行 `git apply`（已应用时幂等跳过）。不要把这类补丁复制进驱动
  `patches-7673/`。

基线：chasey 25.12 @ `419ca3e139`（含 042–064），内核 6.12.118。

| 补丁 | 内容 |
| --- | --- |
| `8001-add-temperature-proc.patch` | 本地基线：mt_wifi 温度 proc 支持（与 256M board/UBoot 基线同批） |
| `9001-mtwifi-sae-lifecycle-hardening.patch` | SAE 实例三态回收/PMKID/代次/APCLI/repeater/init 失败路径加固 |
| `9002-mtwifi-wps-eapolstart-gate.patch` | `WSC_DISABLE` 时 EAPOL-Start 不置 WSC-capable |
| `9004-mtwifi-pmf-notrobust-log-ratelimit.patch` | PMF NOT_ROBUST 等错误日志 AP/STA 独立限速（5s/burst 5） |
| `9005-mtwifi-rate-limit-highfreq-mgmt-logs.patch` | 高频管理日志 per-callsite 限速（5s/burst 5，无全局桶） |
| `9006-mtwifi-ap-single-akm.patch` | 校验单一 AKM 套件计数与长度，拒绝重复安全 IE，保留 FT/SHA256 别名 |
| `9007-mtwifi-ap-no-native-owe.patch` | 原生 AP OWE 关联分支返回 `MLME_INVALID_AKMP`（临时隔离，不修改信标） |
| `9008-mtwifi-ap-preserve-foreign-bss.patch` | 跨 BSS 关联保留原 station 状态，不删除也不主动断开 |
| `9009-mtwifi-sae-bound-assoc.patch` | 原生 SAE 关联绑定同一 BSS/MAC/代次/PMK 的 SAE 事务 |
| `9010-mtwifi-sae-reclaim-fastpath.patch` | 9003 v3 SAE 回收快路径：统一 `destroying`/`pending_reclaim` 计数、跳过低负载全表扫描、保留 9009 严格关联绑定（按 RC2 基线应用） |
| `9011-mtwifi-owe-transition-bounds.patch` | v1.3-test：OWE Transition 信息接收边界加固（扫描 IE 长度、BSS 过渡缓存、STA 配对解析；不改变 9007/9009/9010 策略） |

手动作业：

```sh
dst=openwrt/package/mtk/drivers/mt_wifi/patches-7673
cp patches/mt_wifi/*.patch "$dst/"
```

v1.1 生产配置：UCI `system.@system[0].conloglevel='4'`，保留厂商默认
`DebugCategory` 和 UART console。

构建来源：`chasey-dev/immortalwrt-mt798x-rebase` 25.12 @ `419ca3e139`
叠加本仓库 `patches/mt_wifi/` 补丁；与本地候选提交 `f6b7e92985`
（tree `a4f4c9b68255886ff4824ce899293ce6d9054d21`）等价，不依赖
`kaiwater` 源码 fork。

v1.2-rc1 候选来源：`kaiwater/immortalwrt-mt798x-rebase`
`25.12-accept-v1.2-rc1` @ `7496b505c0e6b50e13bc401fd68be8b71ad0e145`
（父提交 `25.12-accept-v1.1` @ `0a55702f297b`），在 8001 + 9001/9002/
9004/9005 之上追加 9006–9009。该候选的 9007 仅适用于未提供 OWE 的
原生 AP；未完成 24–48 小时观察前按预发布候选对待。

v1.2-rc3 追加 LuCI 发射功率衰减档位补丁
`0001-luci-app-mtwifi-cfg-txpower-steps.patch`（仅修改
`luci-app-mtwifi-cfg` 的 `wireless-mtk.js` 与 `zh_Hans/mtwifi-cfg.po`，
6 档功率衰减下拉菜单；档位显示为 `-1/-3/-6/-9/-12 dB (UCI ...)`；
不修改驱动、固件或 UCI 转换）。适用范围：
`chasey 25.12`（含当前 v1.2-rc3 基线）的 `luci-app-mtwifi-cfg`。

v1.2-rc2/rc3 来源：`kaiwater/immortalwrt-mt798x-rebase`
`25.12-accept-v1.2-rc3` @ `910bfbd0304f6868a510c83387062129d04c368b`
（基于 `25.12-accept-v1.2-rc1` @ `f344d1f8c7b1f12a2426d419054fe1f691cc78fa`
与 chasey `25.12` @ `0d8b624d6d33f7ba371086734201870839bef5de`，内核
`6.12.122`、Dropbear `2026.95-r2`、MT7981 firmware `20261117`）。
RC3 追加 `9010-mtwifi-sae-reclaim-fastpath.patch`（9003 v3），排在 9009
之后应用，保持 `sae_assoc_matches()` 严格代次绑定不变。

v1.3-test 追加 `9011-mtwifi-owe-transition-bounds.patch`，在保留 044–064、
8001、9001/9002、9004–9010 的基础上增加扫描/STA 路径的 OWE Transition
边界检查；并新增 `scripts/verify-mt7981-release.sh` 校验 MT7981 7673 +
20261117 firmware 与 9011 摘要（构建完整性检查，不等同于 MCU 固件签名）。
该补丁为测试候选，未宣称关闭全部公开审计项。

公开测试过程与 issue 文档：`docs/issues-public/README.md`。

v1.3 final-rc1 来源：`kaiwater/immortalwrt-mt798x-rebase`
`25.12-accept-v1.3-test` @ `1e1ed3aa20cdcc01cc2c0cdd1a9d765a6d5eb070`
（含 9011）叠加本仓库 `9013-mtwifi-addba-decline-handling.patch`
（BA Response 拒绝路径：`BufSize==0` 校验限定到成功状态，Status=1/37 拒绝走既有退避/清理路径）与
`9014-mtwifi-ratelimit-ba-sanity-log.patch`（30s/2 burst 限速并输出 suppressed 计数）；
共 78 个 `patches-7673` 补丁，不含临时 9902 诊断补丁。新增 9012b
`scripts/verify-mt7981-image.py` 与负向自测脚本，在 RAX3000M/Me 与 WR30U
工作流构建后校验实际交付镜像（6 个 profile）。
