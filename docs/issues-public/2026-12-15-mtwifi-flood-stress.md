# 2026-12-15 mt_wifi flood / CPU 压测

> 范围：仅自有 AP `AP-D`、`AP-A`、`AP-B`、`AP-C` 的 2.4G 目标 BSS；未混跑 05/06。
> 方式：按模式重复注入认证/关联/PMF Action/4-address 帧，先单网卡基线，再多网卡并发。
> 注入期间 Kismet 停止，结束后已恢复。

## 时间与 Kismet

- 单网卡基线：2026-12-15 04:27:06–05:02:37，Kismet 停止；结束后恢复。
- 多网卡并发（含网卡注入验证）：05:04:51–05:16:01，Kismet 停止；05:15:55 启动 Kismet，05:16:01 恢复完成（HTTP 200，6 source）。
- 结束后确认：Kismet 1 进程、6 个 capture、HTTP 200；四台 AP 从 `TEST-HOST` ping 正常；`watchdog-8812.timer` 保持 disabled，`airodump-ng` 未恢复（按用户要求）。

## 目标（均为 2.4G，注入 2.4G 信道）

| AP | SSID | BSSID | 信道 |
|---|---|---|---|
| `AP-D` | `<SSID-15>` | `02:00:00:00:00:2d` | 4 |
| `AP-A` | `<SSID-02>` | `02:00:00:00:00:0f` | 9 |
| `AP-B` | `<SSID-02>` | `02:00:00:00:00:2b` | 4 |
| `AP-C` | `<SSID-13>` | `02:00:00:00:00:33` | 13 |

## 注入网卡验证（target `AP-D` ch4）

`<tmp-path>` 对每张网卡注入 1 个 Open System Auth 帧，另一张射频网卡用 tcpdump 抓 AP 的 Authentication-2 响应：

| 网卡 | 驱动/物理 radio | 地址 | 结果 |
|---|---|---|---|
| `mon-if-1` | mt76x2u / 1 | `02:00:00:00:00:1d` | 收到 AP Auth-2，注入有效 |
| `mon-if-4` | mt76x2u / 2 | `02:00:00:00:00:1e` | 收到 AP Auth-2，注入有效 |
| `mon-if-3` | rtw_8812au / 3（与 `<usb-wlan-adapter>` 同 radio） | `02:00:00:00:00:09` | 收到 AP Auth-2，注入有效 |
| `mon-if-0` | rt73usb / 4 | `02:00:00:00:00:02` | 收到 AP Auth-2，注入有效 |
| `mon-if-2` | mt7601u / 5 | `02:00:00:00:00:0a` | 收到 AP Auth-2，注入有效 |

- 注意：这些驱动在 monitor 模式下 `/sys/class/net/<if>/statistics/tx_packets` 始终为 0，不能作为发送计数；以另一 radio 抓到 AP Auth-2 响应作为 RF 注入验证。
- 并发时每张网卡使用独立 STA MAC 前缀，避免同一帧被 AP 当重传去重。

## 单网卡基线（`mon-if-1`）

每种模式 `auth` / `assoc` / `action` / `data4`，依次 100 fps（gap 10ms，512 帧）、500 fps（gap 2ms，2560 帧）、1000 fps（gap 1ms，4096 帧），每台 AP 12 次注入全部 `rc=0`，每次完成 28672 帧。

| AP | 测试中 AP 状态 | 重启 | 重启后 uptime 变化 | 峰值 load1 | 1s busy 峰值 | busy≥80% 样本数 |
|---|---|---|---|---|---|---|
| `AP-D` | ping 正常 | 否 | 持续增长 | 1.24 | 99% | ~10 |
| `AP-A` | ping 正常 | 否 | 持续增长 | 2.43 | 100% | ~5 |
| `AP-B` | ping 正常 | 否 | 持续增长 | 1.00 | 96% | ~2 |
| `AP-C` | ping 正常 | 否 | 持续增长 | 4.49 | 100% | ~13 |

- 单网卡阶段结束后四台 dmesg 未见 panic/OOM/soft lockup/watchdog/call trace；AP 均未重启。
- 单网卡 1000 fps 已能在 `AP-A` / `AP-C` / `AP-D` 打出 100% 的 1s CPU 峰值；AP 是 2 核 Cortex-A53（`/proc/stat` 仅 `cpu0`/`cpu1`）。

## 多网卡并发（3 NIC / 5 NIC）

每台 AP、每种模式跑两档：3 网卡（`mon-if-1+mon-if-4+mon-if-3`）和 5 网卡（增加 `mon-if-0+mon-if-2`）。每张网卡目标 4096 帧（512 帧 × 8 轮，gap 1ms，`--noack`），单进程 `timeout 15`；并发启动。超时进程日志因缓冲为空，下面只统计 `rc=0` 且打印 `sent 4096` 的完整计数，`rc=124` 表示 15s 被截断、仍有部分发送但未完整计数。

| AP | 并发完成帧数（完整计数） | 完整 NIC 运行 / 超时 NIC 运行 | 是否 down | 重启 | pre/post uptime |
|---|---:|---:|---|---|---|
| `AP-D` | 98,304 | 24 / 8 | 否 | 否 | 18002.85 → 18121.16（+118.3s） |
| `AP-A` | 114,688 | 28 / 4 | 否 | 否 | 18361.58 → 18477.43（+115.8s） |
| `AP-B` | 73,728 | 18 / 14 | 否 | 否 | 18714.00 → 18842.04（+128.0s） |
| `AP-C` | 114,688 | 28 / 4 | 否 | 否 | 23704.47 → 23819.39（+114.9s） |

- 超时主要是较慢的 `mon-if-0`（rt73usb）在 5-NIC 档 15s 内没跑完；`AP-D` 的 assoc、`AP-B` 的 auth/assoc/data4 也出现其他 NIC 超时，说明 3–5 路同时注入时存在空中时间/USB/主机侧竞争，某些进程实际吞吐远低于单路 1000 fps。
- 每档后从 `TEST-HOST` ping AP 均为 `AP_PING_OK`，无一台掉线；`iwconfig` 目标 BSSID/SSID 均存在；dmesg 无 panic/OOM/soft lockup/watchdog/call trace。

### 并发 CPU 峰值

| AP | 并发峰值 load1 | 并发峰值 load5 | 1s busy 峰值 | busy≥80% 样本数 | 相对单网卡说明 |
|---|---:|---:|---:|---:|---|
| `AP-D` | 4.56 | 1.12 | 100% | ~19 | 明显高于单网卡 load1 1.24，出现连续约 10s 100% 窗口 |
| `AP-A` | 1.64 | 0.54 | 91% | ~4 | 本轮并发低于单网卡峰值 2.43（存在发送超时/竞争） |
| `AP-B` | 1.84 | 0.57 | 99% | ~5 | 峰值略高于单网卡 1.00，间歇 99% |
| `AP-C` | 7.00 | 1.82 | 100% | ~20 | 高于单网卡 load1 4.49，出现约 20s 的 queued/100% 窗口 |

- 采样为从 Mac 通过 root SSH 每秒读取 AP `/proc/loadavg` 和 `/proc/stat`；1s busy 按相邻采样 delta 计算，样本数按 1s 近似。
- `AP-A` 的 dmesg 在 action 并发阶段出现 62 条 `PMF_PerformRxFrameAction() ... NOT_ROBUST_UNICAST_FRAME, FC->SubType=13`（Action 帧），未出现 panic/OOM；`AP-B/AP-C/AP-D` 本轮 dmesg 无 PMF 新增日志。

## 结论

1. 5 张 monitor 网卡均实测可注入；本次并发最高使用 5 个独立 radio 同时向同一目标 AP 发帧。
2. 4 台 2 核 MT7981 AP 在本轮有界并发压测中均未崩溃/重启，均保持 SSH、ping 与目标 SSID/BSSID；并发可在 `AP-D`/`AP-C` 把 CPU 压到 100% 并抬升 load1 到 4.56/7.00，说明 CPU 余量很小。
3. 当前结果仍不能证明 patch 在持续 flood 下安全：并发进程存在 15s 超时与吞吐失真，且没有做长时稳态/业务客户端延迟测试；下一步如需精确验收，应改为固定帧率 pacing + 逐秒发送计数，并做更长时长的分级压测。
4. 首次单网卡编排末尾打印的 `AP ... NOT_BACK` 是误报：Mac 本机 ICMP ping 不到 `192.0.2.0/24`（但 SSH 可达），而 `TEST-HOST` ping 与 AP uptime 均正常；非 AP 掉线。

## 日志

```text
# 单网卡基线（TEST-HOST 上）
<tmp-path>
<tmp-path>
<tmp-path>
<tmp-path>
<tmp-path>

# 并发压测（TEST-HOST 上）
<tmp-path>
<tmp-path>
<tmp-path>
<tmp-path>
<tmp-path>
<tmp-path>

# AP 监控（Mac 本地）
<tmp-path>
<tmp-path>
<tmp-path>
<tmp-path>
```

## 数据缺口与二次分段（2026-12-15 复核）

复核确认：本轮压测**没有**按模式/档位分段整理 CPU，也**没有**采集 AP 侧的进程 CPU 排名快照。

- 当时 AP 侧每秒只采了 `/proc/loadavg` + `/proc/stat` 的聚合 `cpu` 行（无逐核 `cpu0/cpu1`、无 `/proc/softirqs`、无 `top`/`ps` 进程快照、无 dmesg 日志速率）。
- 单网卡每档仅 5s 左右，`load1` 是 60s 指数衰减值，跨档串扰严重，不能按档位直接比较；只能回溯用 1s `/proc/stat` 差分得到每档 busy%。
- 按 `### pat fps` 起始时间与 `elapsed_s`、并发 `start_epoch/end_epoch` 重新对齐 apmon 后，可从旧日志恢复每模式每分钟级 CPU busy%（±1s 对齐误差）。

### 单网卡（mon-if-1）分段结果

| AP | auth 峰值/均值 | assoc 峰值/均值 | action 峰值/均值 | data4 峰值/均值 |
|---|---|---|---|---|
| `AP-D` | 99.2% / 66→85→90% | 99.2%（仅 100fps 前段）/ 后两档 ≤6% | 6.9% / 44.4%（1000fps 末段 usr+sys 短 spike） | 6.4% / 44.4%（100fps 段短 spike） |
| `AP-A` | 100% / 64→60→69% | 84.4% / 43→38→35% | 61.5% / 9→10→22% | 63.1% / 18→2→2% |
| `AP-B` | 96.4% / 34→69→57% | 61.6% / 44→15→9% | 37.3% / 4→5→13% | 55.0% / 3→5→14% |
| `AP-C` | 100% / 67→93→98% | 98.2%（仅 100fps 前段）/ 后两档 ≤6% | 54.5% / 3→4→21% | 8.0% / 2→3→3% |

- CPU 主要被 **auth 阶段** 吃掉，高负载窗口是 `sys + softirq` 为主（如 `AP-D` auth 段 sys 900+ ticks、softirq ~170 ticks）；action/data4 多数时段接近空闲，但在 1000fps 档末出现 `usr+sys` 短 spike（`AP-C` 约 54%，`AP-D` 约 44%），原因需进程快照确认。
- assoc 100fps 阶段的高 busy 部分来自 auth 1000fps 尾部的处理滞后/时钟对齐，说明阶段边界需要 30s 空档 + 稳态持续时间才能精确归因。

### 多网卡并发分段结果

- 四台的高 busy 同样集中在 **auth** 档（`AP-D` tier3/5 均值 83%/99%，`AP-C` 84%/98%，`AP-B` 63%/65%，`AP-A` 62%/58%）。
- assoc tier3 在 `AP-D/AP-C` 有 86%/98% 峰值（均值 36%/24%），tier5 反而降到 ≤7%（与超时/实际吞吐下降一致）；action/data4 峰值 47–74%，均值多在 3–17%。
- 结论：之前文档的“峰值 load1/合并 busy”掩盖了模式差异；真实成本主要是 auth 解析/响应路径，action/data4 的管理面开销应单独测。

### 需要重测补齐

1. 每模式独立稳态段：auth / assoc / action / data4（可选 SAE / EAPOL / WPS），固定 pacing、逐秒发送计数、每段 ≥60–120s，段间 30s 空档。
2. AP 侧按秒采集：逐核 `cpu0/cpu1`、`/proc/softirqs`、`/proc/interrupts`、`/proc/loadavg`、`/proc/meminfo`、`/proc/net/softnet_stat`、dmesg 行速率；每个阶段末采 `top -b -n1`/`ps` CPU 排名快照（若 busybox top 不支持需改用 `/proc/<pid>/stat` 差分）。
3. 保留 RC2 当前镜像的触达模块/路径证据（auth/assoc/action/data4 各自命中的 mt_wifi 处理分支、日志签名与计数器），作为 RC2 基线。
