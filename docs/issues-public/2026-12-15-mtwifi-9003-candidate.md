# mt_wifi 9003 SAE 回收热路径优化候选（2026-12-15）

状态：9003-v3 与 9004-v2 已通过 GPT 二审（9003 有条件通过、9004 通过），可进入 v1.1 候选性能对照；尚未合入 RC2/v1 路线。
补丁：`patches/9003-mtwifi-sae-reclaim-fastpath.patch`（<build-host> 构建树
`package/mtk/drivers/mt_wifi/patches-7673/9003-mtwifi-sae-reclaim-fastpath.patch`）。

## 背景

RC2 已冻结（9001/9002）。GPT 评审指出 9001 在认证入口引入扫描型 CPU 开销：

1. `sae_reap_pending()` 在 `sae_handle_auth()` 每次调用（budget=2）都会全表扫描，
   无 pending 时也逐槽加解锁，且每次都扫过期 ACCEPTED。
2. `sae_using_anti_clogging()` 每次持锁全表统计 active/open；由于 `active >= open`，
   判定可等价简化为 `open >= threshold`，且 `total_ins < threshold` 时可直接返回。
3. `search_sae_instance()` 未命中时全表扫描，9001 删除了 9001 之前的提前退出。

## 9003 设计（不改 9001/9002 安全语义）

### 1. 精确 pending 计数与统一状态迁移

`SAE_CFG` 增加：

- `UINT32 pending_reclaim`：锁内维护，**等于 `valid && !destroying==1` 的实例数**。
- `ULONG last_expiry_scan`：上次过期 ACCEPTED 扫描时间。

统一 helper（均要求已持 `sae_cfg_lock`）：

- `sae_mark_reclaim_locked()`：`0 -> 1` 时 `pending_reclaim++`；`1` 状态只补 `removable`。
- `sae_take_reclaim_locked()`：`1 -> 2` 时 `pending_reclaim--`；`0 -> 2` 不计数。
  `destroying == 2` 返回 FALSE（已被其他路径拥有）。

所有直接写 `destroying` 的位置（`delete_saeinstance_entry`、`sae_request_reclaim`、
`sae_reap_pending`、`delete_all_removable_sae_instance`、`delete_sae_instance`）
统一走上述 helper，避免计数漂移。

`delete_sae_instance()` / `delete_all_removable_sae_instance()` 仍保留同步
`RTMPShutdownTimer()` 后重校验 `valid/auth_gen/own_mac/peer_mac` 再释放的流程。

### 2. `sae_reap_pending(pSaeCfg, budget, force_expiry)`

- 每次调用取一次锁，先在锁内判断：
  - `pending_reclaim == 0` 且未到 `SAE_EXPIRY_SCAN_INTERVAL`（1 秒）：直接返回 0，
    不扫表、不逐槽加解锁。
  - 到期或 `force_expiry`：单次锁内扫描表，把过期 ACCEPTED 标记为待回收
    （`now - accepted_at > 300s`）。
- 仅当 `pending_reclaim > 0` 时循环取 `destroying==1` 实例（最多 budget 个），
  锁外 `RTMPShutdownTimer()`，锁内复核后释放。
- 表满回收（`delete_all_removable_sae_instance`）与 `sae_cfg_deinit` 传
  `force_expiry=TRUE`，强制扫描过期实例。
- 返回值由 `UCHAR` 改为 `UINT32`，避免 budget 大于 255 时截断。

重要：过期回收只延迟**物理释放**最多 1 秒；语义失效判定仍严格按 300 秒：

- `sae_get_pmk_cache()` / `sae_get_pmk_for_assoc()` 保留原有 300 秒检查。
- `search_sae_instance()` 增加过期 ACCEPTED 过滤：匹配到过期实例时标记待回收并
  继续查找，不返回过期实例；`same_mac_ins` 同样检查。
- `sae_handle_auth()` 成功出口仍按 300 秒与 `destroying` 校验后快照。

### 3. `sae_using_anti_clogging()`

- `threshold == 0` 保持原语义（TRUE）。
- 锁内快速路径：`total_ins < threshold` 直接 FALSE
  （`total_ins` 含 destroying，故必然 `active < threshold`）。
- 只统计 `valid && !destroying && state in {COMMITTED, CONFIRMED}` 的 open，
  达到 threshold 立即 TRUE；否则 FALSE。
  等价性：`active >= open`，原 `active>=th && open>=th` 等价于 `open>=th`。

### 4. `search_sae_instance()`

- 恢复按 `valid` 槽位计数（包含 destroying）的 `ins_cnt == total_ins` 提前退出。
- 增加 `now` 与过期 ACCEPTED 过滤/标记；保持 `same_mac_ins` 选择在锁内复核。

### 5. 不修改项

不改变 destroying 三态、同步 timer shutdown、PMKID 快照、auth_gen、300 秒有效期、
kernel RNG、PMF/RSN/EAPOL 校验；不引入新锁、游标、bitmap 或异步 worker。

## GPT 审计与修复（2026-12-15）

GPT 首轮审计结论：方向通过，但存在 1 个阻断项与若干建议项，已处理：

| 项 | 内容 | 处理 |
|---|---|---|
| B1（阻断） | `sta.c` 六处批量清理直接写 `destroying=1` 未维护 `pending_reclaim` | 将 `sae_mark_reclaim_locked()` 提升为 `sae_cmm.h` 中的 `static inline`（要求持锁），`sta.c` 六处统一调用 |
| M1 | search 与 getter 对过期 `same_mac_ins` 选择不一致 | 新增 `sae_pick_same_mac_locked()` 统一 search/getter；过期实例 mark 并跳过；getter 选中后过期也 mark 并 break |
| M2 | `sae_handle_auth()` 成功快照缺统一过期检查 | 快照锁内复用 `sae_instance_expired_locked()`，过期则 mark 并返回 FALSE |
| M3 | `sae_reap_pending()` 每次从槽位 0 重复扫描（最坏 O(N²)） | 单次调用内维护 `scan_start` 进度，避免重复扫描；仍保持解锁后复核所有权 |
| M4 | `search_sae_instance()` 空表仍全表扫描 | 锁内 `total_ins == 0` 直接返回 NULL |
| M5 | 调试期不变量诊断 | 暂不加入热路径 |

GPT 第二轮复审结果（2026-12-15）：

- 9003-v2/v3：B1、M2、M3、M4 关闭；无新计数/锁序阻断项；独立 C 单元测试
  覆盖 mark/take/expired/pick 局部状态迁移全部通过。
- M1：search/getter 已统一；`sae_pick_same_mac_locked()` 追加
  `same->same_mac_ins == pSaeIns` 与 own/peer MAC 一致的防御检查；
  “新认证失败后旧 ACCEPTED 重新获得关联资格”的语义边界（P1）保留到
  正式合入 v1.1 前确认；现有 auth_gen/PMK/removable/consumed 检查仍生效。
- 结论：**有条件通过，可进入 v1.1 候选性能对照**。

## 编译与静态验证

- 构建树：`<build-path>`，分支 `25.12-9003-candidate`
  @ `3290cb136f`（初版 `278ca7c7be` + 两轮 GPT 审计修复）。
- 已执行 clean prepare（重新解包并应用 9001/9002/9003）+ 交叉编译，
  结果见下方“编译结果”。
- 补丁应用顺序：`9001` → `9002` → `9003`（9003 diff 基于 9001 之后的
  `mt_wifi/embedded/security/sae.c` 与 `sae_cmm.h`）。

编译结果（2026-12-15）：

- [x] 初版 v1：clean prepare 仅 9001→9002→9003，compile 退出码 0
- [x] 审计修复版：clean prepare 9001→9002→9003-v2→9004-v1 全部 plaintext
  应用成功，`Package/mtk/drivers/mt_wifi/compile -j8` 退出码 0
- [x] 最终 v3/9004-v2 微调（pick 防御检查、9004 角色条件编译/注释）：
  `git apply --check` 通过，增量 `make package/mtk/drivers/mt_wifi/compile -j8`
  退出码 0，无新 error/warning
- [x] `sae.c`/`pmf.c` 无新增 warning（仅有未经改动的既有函数
  `-Wmissing-prototypes` 等）
- [x] `mt_wifi.ko` 生成，`strings` 含 `SAE deinit waiting` 标记；
  `nm -u` 含 `___ratelimit` 外部符号
- 最终构建产物 sha256（9001+9002+9003-v3+9004-v2，分支
  `25.12-9003-9004-candidate` @ `b0529442de`）：
  - 未 strip：`build_dir/.../mt_wifi/mt_wifi_ap/mt_wifi.ko`
    `79ef16487b7607518c1098083297e056b948f4cd38200bb6bfc410bb31a7dcd9`
  - 安装用（strip 后）：`build_dir/.../mt_wifi/ipkg-aarch64_cortex-a53/kmod-mt_wifi/lib/modules/6.12.118/mt_wifi.ko`
    `1eddcaab5e34dd948570336719acfa486160e8eb6029f0e28a7d9d71110b34dc`
  - apk：`bin/targets/mediatek/filogic/packages/kmod-mt_wifi-6.12.118.7.6.7.3-r1.apk`
    `68709ceb02041fcd92a88f684fc5c6f49a316d3d5142e9b6ee4c0158b9272cde`

## 对照准备

### 对照版本

| 代号 | 版本 | 说明 |
|---|---|---|
| A | 上游基线 `a050e198d5`（mt_wifi = 419ca3e 042–064） | 保留本机板级支持；无 9001/9002/9003 |
| B | RC2 `3fd6146165` | 9001 + 9002，当前四台运行版本 `r0+35-3fd6146165` |
| C | RC2 + 9003 `3290cb136f` | 9001 + 9002 + 9003-v3（两轮审计修复版） |
| D | RC2 + 9004 `a4bd4685ae` | 9001 + 9002 + 9004-v2（PMF 日志限速） |
| E | RC2 + 9003 + 9004 `b0529442de` | 集成候选，用于最终集成收益评估 |

GPT 建议：至少先测 B/C/E；资源允许时补 A/D，避免只比较 B/E 而无法区分 SAE 扫描与 printk 的收益。

### 对照镜像构建注意（沿用 RC2 踩坑经验）

mt_wifi 补丁改变后仅 `make package/.../compile` 不足以保证 rootfs 用新 ko；
构建对照镜像前需：

```sh
make package/mtk/drivers/mt_wifi/clean
rm -rf build_dir/target-*/linux-mediatek_filogic/target-dir-* \
       build_dir/target-*/root-mediatek
rm -f bin/targets/mediatek/filogic/packages/kmod-mt_wifi-*.apk
make package/mtk/drivers/mt_wifi/compile
make -j6
```

刷机后用 `DISTRIB_REVISION`、镜像 sha256 和 `mt_wifi.ko` sha256 确认版本。
三版分支/提交：A=`a050e198d5`（上游 mt_wifi 419ca3e），B=`3fd6146165`（RC2），
C=`278ca7c7be`（`25.12-9003-candidate`）。

### 测试设备与约束

- 优先在测试 AP（`AP-D`，WR30U）上完成 A/B/C 轮换；不在主 AP `AP-C` 做持续压测。
- 同一 AP、同一 2.4G 目标 BSS/radio、同一注入网卡（优先 `mon-if-1`）与
  同一 `inject` 参数。
- 每版刷入后记录镜像 sha256、`mt_wifi.ko` sha256、`DISTRIB_REVISION`、内核版本，
  重启后等待系统/服务稳定再开始。
- 测试期间停止 Kismet，结束后恢复并确认 1 进程/6 capture/HTTP 200；
  `watchdog-8812.timer` 保持 disabled，`airodump-ng` 不恢复。
- 每版之间保留上一版 sysupgrade 回滚镜像；每版均保持 Kismet 停止窗口合规。

### 压测矩阵（与重测会话的分段压测对齐）

- 固定 pacing（token bucket），逐秒发送计数；不依赖 sleep/timeout。
- 模式：`auth` / `assoc` / `action` / `data4`（可行时加 SAE / EAPOL / WPS）。
- 档位：100 / 500 / 1000 / 2000 fps；每档 60–120s；档前 30s 空档；先跑 60s 空载基线。
- 每版重复 2–3 轮，A/B/C 轮换顺序或交叉执行，减少环境漂移。
- 采样（AP 侧每秒）：逐核 `cpu0/cpu1`、`/proc/softirqs`、`/proc/interrupts`
  （无线 IRQ）、`/proc/loadavg`、`/proc/meminfo`、`/proc/net/softnet_stat`、
  dmesg 行速率；每阶段采 `top -b -n1` / `/proc/<pid>/stat` 进程 CPU 排名快照
  （重点 `ksoftirqd/0,1`、kworker、mt_wifi 相关内核线程）。
- 业务指标：有线 ping P50/P95/P99/丢包、SSH、目标 SSID/BSSID、已连客户端、
  内存趋势、uptime。
- 硬停止：SSH/ping 持续失败、SSID 消失、soft lockup/watchdog/Oops/panic、
  业务明显受影响。

### 对比与验收

- 对比指标：各模式/档位每核 CPU busy、softirq/IRQ 增量、Top 进程分布、
  ping P95/P99 与丢包、内存/日志速率、恢复情况。
- 功能回归：WPA3-SAE 连续重连、300 秒边界失效、混和模式、reload/重启、
  `SAE deinit waiting` 计数为 0、无 panic/OOM/soft lockup。
- 合入门槛：C 相对 B 在 auth/SAE 热路径可测降低 CPU 或 softirq 成本，
  且无功能/稳定性回归；否则 9003 仅留候选，不进入 v1。
- 9004（PMF NOT_ROBUST 日志限速）独立评估，不混入 9003。


## 9004 候选（PMF 重复错误日志限速）

独立补丁 `../../patches/mt_wifi/9004-mtwifi-pmf-notrobust-log-ratelimit.patch`
（分支 `25.12-9004-candidate` @ `a4bd4685ae`，基于 RC2，仅修改 `pmf.c`）。

GPT 审计裁决：方案 B，独立 ratelimit state；AP/STA 分开，5s / burst 5；
必须保留原 `MTWF_DBG` 的编译条件与 category/level 过滤顺序；第一版不新增
proc 节点或自定义 suppressed 计数；保留 kernel ratelimit 自身统计。

实现：

- `pmf.c` 顶部 `#ifdef DBG` 下按角色条件编译定义：
  - `#ifdef CONFIG_AP_SUPPORT`：`static DEFINE_RATELIMIT_STATE(pmf_not_robust_ap_rl, 5 * HZ, 5);`
  - `#ifdef CONFIG_STA_SUPPORT`：`static DEFINE_RATELIMIT_STATE(pmf_not_robust_sta_rl, 5 * HZ, 5);`
- `PMF_LOG_NOT_ROBUST_AP/STA` 宏顺序：
  1. 检查原 `DebugCategory` 与 `DebugSubCategory[DBG_LVL_ERROR][DBG_CAT_SEC]`；
  2. `___ratelimit(&state, "PMF_NOT_ROBUST_UNICAST_AP/STA")`；
  3. 调用原 `MTWF_DBG(..., DBG_LVL_ERROR, ...)`。
  非 `DBG` 构建为空宏。
- 仅替换 `PMF_PerformRxFrameAction()` 中 AP（含 wcid）与 STA 两条
  `NOT_ROBUST_UNICAST_FRAME` err 日志；PMF 分类、丢弃、SAQuery、`return FALSE`
  行为不变。
- 已确认本树 Linux 6.12.118 `___ratelimit` 为 `EXPORT_SYMBOL`（非 GPL-only）。


GPT 第二轮复审（9004）：**通过**。

- 过滤顺序正确：未定义 DBG 为空宏；DebugCategory/DebugSubCategory 关闭时不消耗
  额度；原日志允许且有额度才调用原 MTWF_DBG；DBG_ENHANCE 路径不变。
- PMF 分类/丢弃/SAQuery/return FALSE/输出格式/level 均未改变，仅频率变化。
- AP/STA 独立桶 5s/burst 5 符合 6.12.118 ratelimit 实现；
  `___ratelimit` 为 `EXPORT_SYMBOL`；内核 suppressed 汇总行为可接受。
- M6/M7 已修：两个 ratelimit state 分别放入 `CONFIG_AP_SUPPORT`/`CONFIG_STA_SUPPORT`
  条件编译，修正注释拼写为 `NOT_ROBUST_UNICAST_FRAME`。
