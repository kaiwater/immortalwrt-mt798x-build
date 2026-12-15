# mt_wifi 高频日志与压测混杂分析（2026-12-15）

## Graylog 6h 统计（19:16–07:16 CST 对应 17:16–23:16 UTC）

Graylog 6.2 API：`/api/views/search/sync` pivot 可按 source / 字段聚合；
`/api/search/universal/absolute` 的 `total_results` 可精确计数。

AP 源 6h 总量 83,035（其中 `message:kernel` 80,499）：

| source | 6h 总量 | 6h kernel | 压测窗 (06:20–07:10) 总量 |
|---|---:|---:|---:|
| AP-D (AP-D) | 40,099 | 38,960? | 30,016（kernel 29,302） |
| AP-A (AP-A) | 24,967 | 24,438? | 13,878（kernel 13,488） |
| AP-B (AP-B) | 9,255 | 8,977? | 191 |
| AP-C (AP-C) | 8,714 | 8,358? | 116 |

（非 AP 源 <local-host> 等另有约 37k，已排除。）

### 高频日志类型计数（AP 四源合计）

| 类型 | 6h | 压测窗 06:20–07:10 | 备注 |
|---|---:|---:|---|
| `AUTH -Wrong algorithm` | 33,314 | 26,845 | 绝对多数；AP-D 13,636 / AP-A 13,209 |
| `entrytb_aid_aquire` | 9,080 | 3,205 | AP-D 3,129 / AP-A 65 |
| `wifi_sys_disconn_act` | 5,973 | 3,205 | AP-D 3,129 |
| `Del Sta` | 5,954 | 3,200 | AP-D 3,129 |
| `New Sta` | 5,772 | 3,200 | AP-D 3,129 |
| `Disassoc STA` / `MacTableMaintenance` | 5,365 | 3,129 | AP-D 3,129 |
| `Recv Assoc from STA` / `ASSOC Send response` | 2,170 | 12 | 多数来自更早的 05:xx 压测 |
| `invalid status code` | 1,431 | 0 | 更早压测 |
| `WPAValidateRSNIE` | 1,059 | 0 | 更早压测 |
| `NOT_ROBUST_UNICAST_FRAME`（9004 目标） | 352 | 0 | 仅更早 action 压测 62 条等 |
| `dropbear` | 2,483 | 1,218 | 管理访问，不属驱动日志 |

结论：9004 仅 PMF 两条日志，不是当前全面刷屏主体；首要目标是
`AUTH -Wrong algorithm`，其次是 entrytb/MacTable/disconn 系列，assoc/RSN
在 assoc 压测中也有明确峰值。9005 应覆盖这些站点。

## GPT 方法论建议（2026-12-15）

- 9004 保持 PMF-only；新增 9005 覆盖高频管理日志；通用 `MTWF_DBG_RL`
  per-callsite 独立静态 ratelimit_state，保留原 DBG 编译与
  DebugCategory/DebugSubCategory 过滤顺序；过滤通过后才进入
  `___ratelimit`；不改变控制流/返回值；默认 5s burst 5。
- 不采用全局限速桶，避免普通拒绝日志挤占重大故障额度；panic/OOM/
  firmware assert/DMA/ring/SAE 不变量/timer shutdown/key 安装等关键日志
  不得纳入通用限速。
- 日志环境三层：
  - L0 Default：生产默认。
  - L1 No-console：运行时压低 console（`/proc/sys/kernel/printk` → 1，
    测试后恢复原值），保留 printk ring/logd。
  - L2 Quiet：测试构建关闭所选普通高频日志（保留 ERROR/安全诊断），
    或先用运行时 Debug/DebugCat 做探索性对照；正式对照用独立构建。
- 最小可信矩阵：B-L0、B-L1、B-L2 先在同一 RC2 设备完成；随后
  A-L2/B-L2/C-L2；B-L0/C-L0/D-L0/E-L0（D=9004+9005，E=9003+9004+9005）；
  可选单独 RC2+9004 L0。A=419ca3e quiet 用于量化 9001/9002 净成本。
- 每轮预热 60s、采样 180–300s、恢复观察 ≥60s；每组重复 ≥3 次，交错顺序；
  记录 CPU 频率/温度/内存/实际业务完成量；CPU 饱和时用吞吐、延迟、恢复
  时间判断，不直接相减 100% busy。
- 指标：每核 CPU P50/P95、softirq、实际驱动处理计数、ping P95/P99、正常
  无线客户端延迟、日志 attempted/eligible/emitted/suppressed 计数、
  printk 字节量、logd CPU、SSH 建连耗时、恢复时间、load1 仅参考。
- 先完成 L0/L1/L2 归因，再决定 9003/9005 的对照顺序；8005/9005 实现后
  再送 GPT 审计。
