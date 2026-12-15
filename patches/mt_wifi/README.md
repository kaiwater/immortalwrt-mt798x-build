# mt_wifi 7.6.7.3 补丁（本地基线 8001 + RC2 9001/9002 + v1.1 9004/9005）

这些补丁随 `kaiwater/immortalwrt-mt798x-build` 发布，工作流在克隆
`chasey-dev/immortalwrt-mt798x-rebase` 25.12 后复制到
`openwrt/package/mtk/drivers/mt_wifi/patches-7673/`，按文件名顺序应用。

基线：chasey 25.12 @ `419ca3e139`（含 042–064），内核 6.12.118。

| 补丁 | 内容 |
| --- | --- |
| `8001-add-temperature-proc.patch` | 本地基线：mt_wifi 温度 proc 支持（与 256M board/UBoot 基线同批） |
| `9001-mtwifi-sae-lifecycle-hardening.patch` | SAE 实例三态回收/PMKID/代次/APCLI/repeater/init 失败路径加固 |
| `9002-mtwifi-wps-eapolstart-gate.patch` | `WSC_DISABLE` 时 EAPOL-Start 不置 WSC-capable |
| `9004-mtwifi-pmf-notrobust-log-ratelimit.patch` | PMF NOT_ROBUST 等错误日志 AP/STA 独立限速（5s/burst 5） |
| `9005-mtwifi-rate-limit-highfreq-mgmt-logs.patch` | 高频管理日志 per-callsite 限速（5s/burst 5，无全局桶） |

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

公开测试过程与 issue 文档：`docs/issues-public/README.md`。
