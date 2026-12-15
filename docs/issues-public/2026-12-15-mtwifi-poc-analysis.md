# mt_wifi RC2 攻击面复测分析（AP-A / AP-C / AP-D）

日期：2026-12-15
固件：RC2 `r0+35-3fd6146165`（chasey `419ca3e` + 9001/9002）
测试：`https://git.sr.ht/~paravoid/mtpoc`，Kismet 停止期间完成；未运行 05/06 之外的破坏性操作。

## 跨设备结果

| 用例 | AP-D | AP-A | AP-C | 判定 | 说明 |
|---|---|---|---|---|---|
| 01 WPS IE assoc | 未复现 | 未复现 | 未复现 | ✅ 合格 | no-RSN+WPS 被 status 10 拒绝；带合法 RSN+WPS 正常接受 |
| 02 zero-PMK WPS | 未进入候选 | 未进入候选 | 未进入候选 | ✅ 合格（前置阻断） | primer 被 31/53 拒绝；01 的 WPS/RSN 绕过已关闭，02 失去前置条件 |
| 03 stale SAE | 未复现 | 未复现 | 未复现 | ✅ 合格 | 关联 status 53/1，未进入 zero-PMK |
| 04 preauth plaintext | 未复现 | 未复现 | 未复现 | ✅ 合格 | 无 AP ARP 应答，AP `/proc/net/arp` 无测试条目 |
| 05 OWE null deref | 未崩溃 | 未崩溃 | 未崩溃 | ✅ 合格 | AP 持续 beacon，未重启 |
| 06 msg4 null deref | 未崩溃 | 未崩溃 | 未崩溃 | ⚠️ 待补 | 但未看到 Msg1，未真正进入该路径（测试盲区），不能判合格 |
| 07 auth client removal | 非 PMF 成功；PMF 未复现 | 同左 | 同左 | ⚠️ PMF 合格 / 非 PMF 不合格 | PMF 客户端由 054 的 SA Query 保护；非 PMF 无加密保护，需 PMF required |
| 08 4-address removal | 未复现 | 未复现 | 未复现 | ✅ 合格 | 051 生效 |
| 09 PMF category bit | 未复现（AP 日志 NOT_ROBUST） | 判为背景帧 | 判为背景帧 | ✅ 合格 | 无 AP 侧处理证据；脚本易被 RRM 背景帧误报 |

### 判定口径

- ✅ 合格：攻击预期效果未出现，且有空中/AP 侧证据支持。
- ⚠️ 待补：测试未真正进入目标代码路径，不能判定安全。
- ❌ 不合格：攻击效果复现。
- 07 必须按 PMF/非 PMF 分开判定；非 PMF 的移除是协议固有限制，不是 RC2 回归。

## 与补丁的对应

- 01/044：WPS IE 不再绕过 RSN；C/D 拒绝符合预期。B 被接受是因为同时携带合法 RSN，不是绕过。
- 02/043+044：zero-PMK 路径依赖 WPS 绕过；前置被拒后无法进入候选，属于“无法利用”的正向结果。
- 03/047+055+9001：无 stale SAE record，关联被 53/1 拒绝；无 zero-PMK 握手。
- 04/041+045：未写入 ARP 表。
- 05/046：OWE 构造失败路径未崩溃。
- 06/045：未触发，需补测（见下）。
- 07/054：PMF 已授权客户端收到 Protected Action / SA Query，不立刻 Deauth；非 PMF 属 802.11 固有限制。
- 08/051：4-address 对端学习检查生效。
- 09/053：AP 日志（AP-D）明确 `NOT_ROBUST_UNICAST_FRAME` 丢弃；AP-A/AP-C 的 Protected Action 为周期性背景帧（baseline 非零），不能判定为绕过。

## 仍需补测

1. **06 msg4**：脚本关联成功但 AP 未发 Msg1，未进入 `WPABuildPairMsg4` 路径。**判定为“待补测”，不是“需继续修补”**：
   - 当前 `WpaEAPOLKeyAction()` 在 `peerKeyInfo.KeyAck == 1` 时先判断 `ap_role`，AP 角色直接 return，发生在 `PeerPairMsg3Action` 之前（045 的门禁）。
   - `WPABuildPairMsg4()` 只有一个调用点，位于 `PeerPairMsg3Action` 内；AP 角色无法到达。
   - 06 没有发出 0x01ff 帧，因此没有证据表明该路径仍可触发。
   - 补测方式：关联后补发 EAPOL-Start 触发真实 Msg1，或让真实客户端先完成 M1，再用捕获的 ANonce 注入 0x01ff；预期 AP 丢弃、不崩溃。只有复现崩溃才需要继续修补。
2. **02**：不要为了测试去重新打开 WPS/RSN 绕过；可记录为“前置条件已被 044 阻断”。
3. **09**：若要彻底排除，需要在 AP 侧抓包并关联请求/响应，或关闭 RRM/邻居报告后重测。
4. **07 非 PMF**：若要防护，应评估将 SSID 改为 PMF required；这不是驱动补丁能完全解决的协议限制。

## 压测/CPU 观察计划

用户已另行 brief 压测；收到结果后按以下口径分析：

- 目标：`AP-D` 先测，`AP-A` 次之；`AP-C` 主 AP 仅在批准窗口。
- 压测面：01/04 的 Auth+Assoc（RSN/WPS）、07 的伪造 Auth、09 的 Action、02 的 EAPOL/CCMP（当前无法进入）。
- 指标：AP `/proc/loadavg`、ping、SSID、内存、`dmesg` 的 soft lockup/RCU/OOM、业务客户端延迟、`SAE deinit waiting`。
- 停止条件：ping 失败、SSID 消失、load 超阈值、soft lockup/watchdog、真实客户端受影响。
- 对照：空载基线 vs 每档 5–10 秒；记录峰值和恢复时间。

## 运行状态

- `AP-A/AP-C/AP-D` 均 RC2，测试窗口内 uptime 连续（未重启），无 Oops/panic/soft lockup。
- Kismet 已恢复（6 source，HTTP 200）。
- 后续 TODO：基于 Kismet 采集做 mt_wifi 攻击指纹识别。


## Flood / CPU 压测补充（2026-12-15）

- 4 台 2.4G 目标，5 张 monitor 注入卡。
- 单卡 100/500/1000 fps × 4 模式 × 12 次，全部完成 28672 帧，未崩溃/重启。
- 3/5 卡并发：最高完整计数 114688 帧；无 AP 掉线/重启；15s 超时多因 rt73usb 慢卡/竞争。
- CPU 峰值：2 核均能被压到 100%，load1 峰值约 4.5–7.0；说明余量小。
- `AP-A` action 并发出现 62 条 PMF `NOT_ROBUST_UNICAST_FRAME` 丢弃日志；无 panic/OOM/soft lockup。
- 结论：有界压测未崩溃，但不是长时稳态；下一步需固定 pacing + 逐秒发送计数 + 业务客户端延迟。
- 日志侧注意：Action 帧丢弃日志为 err 级，持续 flood 会产生大量 printk，后续可评估限速/降级。
- 结合 `AP-D` 的 PMF 丢弃日志与 `AP-A` action 并发丢弃记录，09 的 1/3 背景帧更明确为假阳性。

## CPU 性能关注点（GPT flood 讨论 + 9003 候选）

GPT 对“整体缓解是否增加 MTK CPU 占用”的分析指出 9001 的扫描型开销：

1. `sae_reap_pending()` 每个认证入口调用 budget=2，但 `done` 只在成功释放后增加；
   没有 pending 时仍全表扫描、逐槽加解锁；且每次都会扫描过期 ACCEPTED。
2. `sae_using_anti_clogging()` 取消低占用快速路径，改为持锁全表统计；
   由于 `active >= open`，判定可等价简化为 `open >= threshold`。
3. `search_sae_instance()` 未命中时也全表扫描（9001 删除了原提前退出）。

设计评审结论（GPT 通过）：

- 新建 9003（性能优化，独立于 9001/9002）：
  - SAE_CFG 增加 `pending_reclaim`（= valid && destroying==1 数量）和 `last_expiry_scan`；
  - 统一 `sae_mark_reclaim_locked()` / `sae_take_reclaim_locked()` 维护状态迁移与计数；
  - `sae_reap_pending()` 在 pending==0 且未到 1s 过期扫描间隔时直接返回；
  - 表满/deinit 强制全扫；过期回收只延迟物理释放，`get_pmk_cache/get_pmk_for_assoc`
    及新认证成功出口/搜索必须继续按 300 秒判定失效；
  - `sae_using_anti_clogging()` 恢复锁内 `total_ins < threshold` 快速返回，
    统计 open 达阈值立即返回；保留 threshold==0 原语义；
  - `search_sae_instance()` 恢复按 valid 槽位计数（包含 destroying）的提前退出。
- 9004 独立：PMF `NOT_ROBUST` 重复 err 日志限速（保留判定/丢弃/统计）。
- 不改 destroying 三态、同步 timer shutdown、PMKID 快照、auth_gen、300s、
  kernel RNG、PMF/RSN/EAPOL 校验。
- 不引入游标、bitmap、异步回收线程或新锁。

性能对照要求：

- 四台当前均为 RC2，缺纯上游对照；需在同一测试 AP 上轮换
  A=纯上游 419ca3e / B=RC2 / C=RC2+9003，固定 pacing 100–2000 fps，
  5 分钟稳态，比较每核 CPU/softirq/MLME、业务延迟、管理面、恢复时间。
- 主 AP 不用于持续压测。

版本路线：

- RC2 源码冻结；v1 门槛 = 06 防御性验证、服务可用性、300s 边界、24–48h soak。
- 9003/9004 作为 v1.1 候选，先做对照再合入。


## 9003 候选实现状态（2026-12-15）

- 9003-v3 在 rax-src 分支 `25.12-9003-candidate` @ `3290cb136f`；9004-v2 在
  `25.12-9004-candidate` @ `a4bd4685ae`；集成分支
  `25.12-9003-9004-candidate` @ `b0529442de`。
- GPT 首轮审计发现 B1（sta.c 六处 direct mark 漏计数）；已修并统一
  `sae_mark_reclaim_locked` 到 sae_cmm.h；同时修 M1（same_mac 统一+防御检查）、
  M2（快照过期）、M3（reap scan_start）、M4（空表快退）；M6/M7 已修。
- 二轮 GPT 复审：9003-v3 有条件通过（M1 旧 ACCEPTED fallback 语义边界 P1 留到
  正式合入 v1.1 前确认），9004-v2 通过；可进入 v1.1 候选性能对照。
- 编译：clean prepare（9001→9002→9003-v2→9004-v1）成功，compile 退出码 0；
  v3/9004-v2 微调 apply-check 通过并增量编译通过；集成 ko sha256
  `1eddcaab5e34dd948570336719acfa486160e8eb6029f0e28a7d9d71110b34dc`
  （strip 后）/`79ef16487b7607518c1098083297e056b948f4cd38200bb6bfc410bb31a7dcd9`（未 strip）。
- 对照准备：A=`a050e198d5`（419ca3e 上游 mt_wifi）、B=`3fd6146165`（RC2）、
  C=`3290cb136f`（RC2+9003-v3）、D=`a4bd4685ae`（RC2+9004-v2）、
  E=`b0529442de`（RC2+9003+9004）；GPT 建议至少 B/C/E，资源允许补 A/D。
  优先在 WR30U `AP-D` 轮换，不在主 AP 做持续压测。
  已准备 B（RC2）WR30U sysupgrade 副本到 `<build-path>`，
  A/C/D/E 全量镜像尚未构建。
