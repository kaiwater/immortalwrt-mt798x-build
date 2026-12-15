# AP-A max 档日志分层压测（L0/L1/L2，2026-12-15）

固件：RC2 `r0+35-3fd6146165`（未改）。仅 `AP-A`（RAX3000Me 256M），
2.4G `<SSID-02>` / ch9；`mon-if-1` 注入、`mon-if-4` 监听；
4 模式 auth/assoc/action/data4 × target 2000fps，60s/档，30s 空档；
固定 token-bucket pacing；逐秒 CPU/softirq/IRQ/top，`/dev/kmsg` 完整流，
5Hz ping，air 响应计数。

四组日志环境（L3 为 GPT 讨论后追加）：
- L0 Default：`/proc/sys/kernel/printk = 8 7 1 15`，DebugCategory 默认 `0xfffefbff`
- L1 No-console：`/proc/sys/kernel/printk = 1 7 1 15`，DebugCategory 默认
- L2 Quiet（探索性运行时）：printk=1，DebugCategory=0x0（MTWF_DBG 全关）
- L3 console=4：`/proc/sys/kernel/printk = 4 7 1 15`，DebugCategory 默认（生产候选配置）

收尾：每组 hard_stop=False，无重启/crash，原有 2 客户端保持；
Kismet 每次恢复 1 进程/6 capture/HTTP 200；四台 ping OK；uptime 连续；
`AP-A` 已恢复 `printk=8 7 1 15`、`DebugCat=0xfffefbff`。

## 逐档结果（平均 busy / 峰值 / cpu1 / sys / softirq / kmsg / ping / air）

| 模式 | 环境 | busy avg/max | cpu1 avg | sys avg | softirq avg | kmsg/s avg(max) | auth_wrong/60s | ping P50/P95/P99 ms | air 响应/60s | top 进程 |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|
| auth | L0 | 61.37 / 100.0% | 91.22% | 54.93% | 1.50% | 98.28 (111) | 5833 | 0.359 / 7.472 / 8.645 | 66946.5 | RtmpMlmeTask core 98%, logread 4%, logd 2% |
| auth | L1 | 14.84 / 70.24% | 15.58% | 6.46% | 2.51% | 264.41 (348) | 15803 | 0.346 / 0.579 / 0.647 | 67137.9 | 无 RtmpMlmeTask 高占用 |
| auth | L2 | 11.19 / 61.97% | 11.71% | 5.26% | 1.36% | 0 | 0 | 0.396 / 0.596 / 0.659 | 66112.4 | 无 |
| auth | L3 (console=4) | 14.30 / 68.66% | 14.90% | 6.21% | 2.53% | 301.62 (382) | 18033 | 0.345 / 0.574 / 0.622 | 65926.4 | 无 RtmpMlmeTask 高占用 |
| assoc | L0 | 11.03 / 70.70% | 12.14% | 5.00% | 1.50% | 0 | 0 | 0.478 / 0.610 / 0.631 | 6480.6(尾迹) | 低 |
| assoc | L1 | 11.52 / 60.29% | 12.38% | 5.15% | 1.55% | 0 | 0 | 0.342 / 0.451 / 0.501 | 5740.6(尾迹) | 低 |
| assoc | L2 | 11.44 / 55.61% | 11.67% | 5.16% | 1.55% | 0 | 0 | 0.359 / 0.561 / 0.618 | 5839.2(尾迹) | 低 |
| assoc | L3 | 10.94 / 58.94% | 12.19% | 5.09% | 1.51% | 0 | 0 | 0.394 / 0.561 / 0.607 | 6467.3(尾迹) | 低 |
| action | L0 | 12.06 / 78.54% | 12.99% | 5.56% | 1.72% | 0 | 0 | 0.346 / 0.537 / 0.589 | 0 | 低 |
| action | L1 | 11.03 / 61.65% | 12.23% | 5.04% | 1.57% | 0 | 0 | 0.326 / 0.416 / 0.465 | 0 | 低 |
| action | L2 | 12.25 / 76.21% | 12.91% | 5.62% | 1.76% | 0 | 0 | 0.358 / 0.530 / 0.591 | 0 | 低 |
| action | L3 | 12.11 / 66.36% | 13.11% | 5.67% | 1.79% | 0 | 0 | 0.338 / 0.435 / 0.518 | 0 | 低 |
| data4 | L0 | 10.08 / 55.29% | 10.99% | 4.51% | 1.06% | 0 | 0 | 0.352 / 0.523 / 0.588 | 68778.6(deauth) | 低 |
| data4 | L1 | 10.09 / 55.02% | 10.55% | 4.44% | 1.02% | 0 | 0 | 0.431 / 0.600 / 0.639 | 69630.6(deauth) | 低 |
| data4 | L2 | 9.33 / 60.77% | 9.97% | 4.23% | 1.08% | 0 | 0 | 0.421 / 0.595 / 0.625 | 67375.4(deauth) | 低 |
| data4 | L3 | 10.02 / 59.42% | 10.61% | 4.54% | 1.16% | 0 | 0 | 0.416 / 0.555 / 0.589 | 66039.7(deauth) | 低 |

## 关键观察

1. L0 的 auth 平均 busy 61.4% → L1（仅压低 printk console）14.8%，
   下降约 46.6 个百分点（约 4.1x）；P95 7.47→0.58ms；RtmpMlmeTask 98% 核
   占用消失。注入吞吐 ~750fps、线侧 Auth 响应 ~6.7 万/60s 三组基本一致，
   说明差异来自日志/console 而非驱动处理量变化。
2. L0 auth kmsg 98.3/s（峰值 111/s）与 115200 UART 约 96 行/s 的理论上限
   接近；L1 取消串口阻塞后同一测试的日志产生速率升至 264/s（峰值 348/s）。
   即默认 console_loglevel=8 时 UART 同步输出是最大 CPU hog，并反向限制了
   日志产生速率。
3. L1→L2 仅再降 3.6 个百分点（14.84→11.19%），对应 printk 格式化/ring/
   logd/logread 与日志链路成本；auth L2 已与 assoc/action/data4 的
   9.3–12.2% 接近。
   追加 L3（console_loglevel=4）：auth busy 14.30%（cpu1 14.9%，sys 6.21%，
   kmsg 301.62/s，auth_wrong 18033/60s，P95 0.574ms）与 L1 14.84% 基本一致，
   远低于 L0 61.37%，验证将 console_loglevel 降至 4 即可避免 WARN 日志进入
   UART，同时保留 ERROR/CRIT 串口输出与 ring/Graylog。
4. assoc/action/data4 在本次注入下不产生 MTWF_DBG 日志（kmsg=0），
   三组日志环境 CPU 基本一致；data4 触发 AP 侧大量 Deauth 响应，
   但 CPU 仍低。
5. 当前 max 档 auth 帧触发 `AUTH -Wrong algorithm` 早拒路径；L2 下 auth
   与其它模式接近，9003 的 SAE 扫描优化可能未在此 workload 中触达，
   需要与 GPT 讨论 9003 的评估 workload。

## 原始数据

- Mac 本地：`<tmp-path>`、`max-L1-144/`、`max-L2-144/`
  （analysis.json、apmon.log、kmsg.log、ping.log、air.csv、每档 inject/pre/post/top）
- `TEST-HOST` 归档：`<local-path>`
- 日志运行总记录：`<tmp-path>`


## GPT 讨论结论（2026-12-15）

- **UART console 性能归因高置信度**：L0→L1 差 46.53 个百分点（占
  L0-L2 总差 50.18 的约 92.7%）；L1→L2 仅 3.65 个百分点（约 7.3%）。
  P95 改善约 12.9 倍，P99 改善约 13.4 倍；P50 基本不变，符合同步 UART
  阻塞造成尾延迟的特征。115200 UART 理论 ~11,520 B/s ÷ 98.28 行/s ≈
  117.2 B/行，与 mtwifi 日志长度吻合。
- 统计口径修正：L0 vs L1 的 Wrong algorithm 计数差 2.71 倍（5833 vs 15803），
  说明内部执行次数/调度状态变化，不能精确量化每次 printk 成本；最终表述应为
  “相近外部负载与空口观测下，降低 console_loglevel 使 AUTH busy 从 61.37%
  降至 14.84%，确认 console 输出是主要性能瓶颈”。
- **生产建议**：将默认 `console_loglevel` 从 8 降至 **4**（不关闭 UART，
  保留 ERR/CRIT 串口输出；ERROR=3 可输出，WARN=4/NOTICE=5 不再上 console；
  ring/Graylog 保留）；不需要长期关闭 mtwifi DebugCategory。建议新增 L3 对照：
  RC2 + console=4。
- **9003**：当前 auth 负载是错误算法早拒，未触达 SAE 扫描热点；在当前
  “只做 AP-A max 档”约束下正式记录“非 SAE 管理负载性能回归通过，SAE 专属
  优化收益尚未量化”，降低 9003 发布优先级；不为此扩大压力测试范围。
- **9005**：通过候选审计；即使 console 降为 4，仍可解决 printk ring 过量写入、
  Graylog 日志膨胀、logread/logd 消耗、重要日志被挤出、ERROR 等级仍进 console
  等问题，与 console=4 互补。
- **下一步最小可信矩阵**：
  1. RC2 + console=4（L3）验证产品配置收益（本轮补测中）
  2. D=RC2+9004+9005 + L0(console=8) 验证代码限速独立收益
  3. D + L3(console=4) 验证推荐生产组合
  4. E=RC2+9003+9004+9005 + L0 非 SAE 性能回归
  5. E + L3 最终组合
  每组建议至少 3 轮；工程目标示例：AUTH busy ≤20%、CPU1 ≤30%、
  AUTH ping P95 ≤1ms、P99 ≤2ms、Wrong algorithm 原始日志约 60/60s、
  既有客户端保持、无故障。现阶段暂缓 A 纯上游 quiet 与正式 L2 quiet 镜像。
  RC2/v1 源码冻结维持。

## D/E 对照（AP-A max 档，2026-12-15）

镜像均为完整包集配置（`rax3000m-openclash-nopw128.config`，三 profile 构建，
`AP-A` 文件名 `...cmcc_rax3000me-256m-squashfs-sysupgrade.itb`；rootfs 含
OpenClash，排除此前错误精简配置构建）。

| 版本 | 分支/commit | 镜像 SHA256 | 设备 `mt_wifi.ko` SHA256 |
|---|---|---|---|
| D = RC2+9004+9005 | `25.12-9004-9005-candidate` @ `f6b7e92985` | `a4c890bca039a09326efe71ea366b9952d9ef45d67b524f211e477382cce0fbe` | `a1e0fa3e4dfe5feea4c5dcf99853d294ca4770e01d40b79a0e96f3913d246062` |
| E = RC2+9003+9004+9005 | `25.12-9003-9004-9005-candidate` @ `ea6f7d7f5a` | `078d045f3e9aca7cc075728121627d418662a8a30b5f3f48b0f87c91f5a521ae` | `aee7980b9d7aca07a713e7e08c25029a8e3c45e723a1c766bd1625967ef8bd90` |

测试条件：max 档 4 模式 auth/assoc/action/data4，target 2000fps × 60s，
30s gap，每组合 1 轮初筛；测试前停 `sta-zombie-watch`、`mtwifi_dash`、`cron`，
结束后恢复；Kismet 每组停止并恢复验证 `1 进程/6 capture/HTTP 200`；四台 ping OK。
全部 `hard_stop=False`，无重启/crash，SSID/BSSID 保持，结束后恢复
`printk=8 7 1 15`、`DebugCat=0xfffefbff`。

AUTH 模式结果（平均/峰值）：

| 版本/配置 | busy avg/max | cpu1 avg | sys+softirq avg | kmsg/s avg/max | auth_wrong/60s | ping P50/P95/P99 |
|---|---:|---:|---:|---|---:|---|
| RC2-L0 | 61.37/100.00% | 91.22% | 56.43% | 98.28/111 | 5,833 | 0.359/7.472/8.645 ms |
| RC2-L3 | 14.30/68.66% | 14.90% | 8.74% | 301.62/382 | 18,033 | 0.345/0.574/0.622 ms |
| D-L0 | 11.42/83.81% | 10.85% | 6.94% | 1.23/6 | 60 | 0.420/0.614/0.680 ms |
| D-L3 | 10.09/57.35% | 9.71% | 5.96% | 1.20/6 | 60 | 0.391/0.589/0.622 ms |
| E-L0 | 10.72/79.15% | 11.19% | 6.27% | 1.20/6 | 60 | 0.411/0.578/0.614 ms |
| E-L3 | 11.02/59.81% | 11.76% | 6.41% | 1.20/6 | 60 | 0.370/0.565/0.596 ms |

- 其余模式 assoc/action/data4：busy 平均 8.87–11.22%，kmsg 0–0.42/s，
  全部 PASS，ping 无丢包；偶发单点峰值 68–91%，无持续抬升。
- 9005 限速实际效果：auth_wrong 从 5,833–18,033/60s 降到 60/60s，
  符合 5s/burst 5 上限。
- 边界说明：重启后 ra0–ra4 原有 assoc 客户端为 0（D 全程 0）；E 的 assoc
  阶段有 1 客户端接入并保持到 E-L3 结束；无 missing_clients。9003 SAE 路径
  仍未触达（auth max 档为错误算法早拒），E 与 D 差异在噪声内，未观察到额外
  开销。9004 PMF 限速本轮 0 触发，无回归迹象。

### GPT 审计结论（D/E 初筛后）

- D/E 初筛通过；D-L0 在保留原始 console=8 下已将 busy 61.37%→11.42%，
  证明 9005 独立部署价值；AUTH ping P95 改善约 12.69 倍、P99 约 13.90 倍。
- **版本决策**：v1.1 = D（RC2+9004+9005，`f6b7e92985`）为生产推荐；
  v1.2-candidate = E（含 9003）继续评估，暂缓生产合入；9003 SAE 收益未量化
  且改动状态机内部逻辑，不部署到四台。
- **生产配置**：四台统一 UCI `system.@system[0].conloglevel='4'`
  （原生 `/etc/init.d/system` 通过 `dmesg -n` 应用），保留厂商默认
  `DebugCategory=0xfffefbff`；不额外使用 sysctl.d/rc.local/自定义 init。
- **追加验收**：D-L0/E-L0/E-L3 单轮已够；D-L3 是实际部署组合，追加 2 轮
  repeat（共 3 轮，尽量有真实客户端在场）作为生产验收。
- 四台升级顺序：`AP-A`（回 D、L3 补 2 轮）→ `AP-B` → `AP-C` → `AP-D`
  （WR30U 最后升级）。逐台完成 P0 后再下一台。
