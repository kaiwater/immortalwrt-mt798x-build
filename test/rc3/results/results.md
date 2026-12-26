# mt_wifi v1.2-rc3 脱敏测试结果

- 被测固件：`r0-910bfbd`（`r0+38578-910bfbd0304`），内核 `6.12.122`
- 模块与固件：rootfs `mt_wifi.ko` `344153b4…`，`20261117` firmware
  `4066ca31…` / `0284e963…` / `44d78cb3…`
- 设备：AP-A = RAX3000Me 256M；AP-D = WR30U stock
- 记录日期：2026-12-26（T09 48h soak 仍在进行，非最终结果）

## 汇总

| 用例 | AP-A（RAX3000Me 256M） | AP-D（WR30U stock） | 备注 |
| --- | --- | --- | --- |
| T00 离线白盒 | PASS（C 桩 7/7；Python 单测 5/5） | — | 见 `offline.txt` |
| T01 pre | PASS | PASS | 版本/内核/KO/firmware/日志级别/有线 ping |
| T02 series | PASS 20/20，loss 0，p50 5230.07ms | FAIL（测试距离远/信号弱：SAE commit 重发、4Way-MSG1 超时等） | AP-D 失败属 RF 条件，不判定固件回归 |
| T03 cache | PASS 5/5 | PASS 5/5 | 客户端缓存重连 |
| T04 expiry | PASS（等待后 SAE+PMF 恢复） | FAIL（同上 RF 条件） | 仅 AP-A 得到有效证据 |
| T05 mixed | PSK 3/3 PASS；SAE 3/3 PASS | 未运行 | |
| T06 hold | PASS 600s（117 个采样） | — | 首次未取 DHCP 租约被断开约 142s；测试 netns 获取租约后重跑 PASS |
| T07 reload | 自动判定 FAIL | — | 脚本未观察到预期断开事件；AP 日志显示 `hostapd: Reload all interfaces`，boot ID 不变、客户端未断线，实际 reload 已生效且无中断；按脚本结果保留 FAIL 记录 |
| T08 reboot | PASS（109.8s 恢复） | — | boot ID 变化，身份与模块哈希复核一致 |
| T09 soak 48h | 已启动，进行中 | 已启动，进行中 | 未到 24/48h 节点，不作最终 PASS |
| T10 RC2/RC3 对照 | 未运行 | — | 未授权回刷 RC2；不以 AP-D 替代 |
| T11 Kismet | 已恢复 | — | 1 个 kismet 主进程、6 个 capture 子进程、HTTP 200；未做带认证的 all_sources API 复核 |

初始 T02 首轮曾因脚本把 SAE 后的 `PMK from PMKSA cache` 误报为缓存歧义得到
REVIEW，核对后修正判定并重跑，上表采用重跑后的 20/20 PASS。所有测试均在自有
AP 上执行，测试结束后专用 STA、测试网络命名空间与临时配置均已清理。

## 补充迁移验证（非 T 套件）

同一天 AP-B（RAX3000M 128M）与 AP-C（RAX3000M 256M）从 OpenWrt mainline
迁回 RC3：保留配置转换 GMAC 命名与 mtwifi 无线配置后顺序升级，两台均启动到
`r0-910bfbd` / `6.12.122`，`mt_wifi.ko` 与 firmware 哈希一致，2.4G/5G VAP、
管理地址、GMAC 命名、`mtwifi_dash`/`getDbm_mtwifi.sh`/LuCI 命令恢复均通过
（升级后工具检查 28 PASS / 0 FAIL）。该验证未执行 T00–T11 无线用例。

## 证据文件

- `offline.txt`：T00 7 项 C 桩 PASS 原文。
- `T01-pre-AP-{A,D}.json`、`T02-series-AP-{A,D}.json`、`T03-cache-AP-{A,D}.json`、
  `T04-expiry-AP-{A,D}.json`、`T05-mixed-{psk,sae}-AP-A.json`、
  `T06-hold-AP-A.json`、`T07-reload-AP-A.json`、`T08-reboot-AP-A.json`：
  从原始 `summary.json` 脱敏（删除 `radio` 随机标签，`ap` 映射为 AP-A/AP-D）。
- 原始终端日志与 `events.jsonl` 未发布；如需复核，仅按脱敏流程离线保存。
