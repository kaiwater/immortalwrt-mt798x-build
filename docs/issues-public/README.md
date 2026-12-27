# mt_wifi 7.6.7.3 安全加固与日志限速 — 公开文档与 issue

本目录归档 MT7981 / mt_wifi 7.6.7.3（chasey `25.12`）安全加固、性能压测与
生产验收全过程的脱敏文档和 issue。规范补丁本体在
[`../../patches/mt_wifi/`](../../patches/mt_wifi/)；`docs/issues/` 只保留本地
原始记录，不随仓库发布。

## 补丁

- [`8001-add-temperature-proc.patch`](../../patches/mt_wifi/8001-add-temperature-proc.patch)
  本地基线：温度 proc 支持
- [`9001-mtwifi-sae-lifecycle-hardening.patch`](../../patches/mt_wifi/9001-mtwifi-sae-lifecycle-hardening.patch)
  SAE 生命周期 / PMKID / 代次 / APCLI / repeater / init 失败路径加固
- [`9002-mtwifi-wps-eapolstart-gate.patch`](../../patches/mt_wifi/9002-mtwifi-wps-eapolstart-gate.patch)
  `WSC_DISABLE` 时 EAPOL-Start 不置 WSC-capable
- [`9004-mtwifi-pmf-notrobust-log-ratelimit.patch`](../../patches/mt_wifi/9004-mtwifi-pmf-notrobust-log-ratelimit.patch)
  PMF `NOT_ROBUST_UNICAST_FRAME` 等错误日志 AP/STA 独立限速
- [`9005-mtwifi-rate-limit-highfreq-mgmt-logs.patch`](../../patches/mt_wifi/9005-mtwifi-rate-limit-highfreq-mgmt-logs.patch)
  高频管理日志 per-callsite 限速（5s burst 5，无全局桶）
- [`9006-mtwifi-ap-single-akm.patch`](../../patches/mt_wifi/9006-mtwifi-ap-single-akm.patch)
  单一 AKM 校验与选择暂存，拒绝重复安全 IE，保留 FT/SHA256 别名
- [`9007-mtwifi-ap-no-native-owe.patch`](../../patches/mt_wifi/9007-mtwifi-ap-no-native-owe.patch)
  原生 AP OWE 关联返回 `MLME_INVALID_AKMP`（仅 PSK/SAE 部署的临时隔离）
- [`9008-mtwifi-ap-preserve-foreign-bss.patch`](../../patches/mt_wifi/9008-mtwifi-ap-preserve-foreign-bss.patch)
  跨 BSS 关联保留原 station 状态，不删除也不主动断开
- [`9009-mtwifi-sae-bound-assoc.patch`](../../patches/mt_wifi/9009-mtwifi-sae-bound-assoc.patch)
  原生 SAE 关联绑定同一 BSS/MAC/代次/PMK 的 SAE 事务
- [`9010-mtwifi-sae-reclaim-fastpath.patch`](../../patches/mt_wifi/9010-mtwifi-sae-reclaim-fastpath.patch)
  9003 v3 SAE 回收快路径：统一 `destroying`/`pending_reclaim` 计数、
  低负载跳过全表扫描、保留 9009 严格关联绑定（按 RC2 基线应用）

v1.2 预发布验证记录：

- [v1.2-rc1 候选与受控 PoC 回归](2026-12-22-mtwifi-v1.2-rc1.md)
- [v1.2-rc2 固件与升级验证](2026-12-25-mtwifi-v1.2-rc2.md)
- [v1.2-rc3 固件与升级验证、受控验收测试结果](2026-12-26-mtwifi-v1.2-rc3.md)
- [v1.2-rc3 正式发布前验收 TODO（归档）](2026-12-27-mtwifi-v1.2-rc3-release-todo.md)（2026-12-27 快照）

候选（未随 v1.1 发布）：
[9003-mtwifi-sae-reclaim-fastpath.patch](patches/9003-mtwifi-sae-reclaim-fastpath.patch)
（其最终进入发布补丁 `9010`）。

## 脱敏约定

- 测试设备统一写为 `AP-A`（RAX3000Me 256M）、`AP-B`（RAX3000M 128M）、
  `AP-C`（RAX3000M 256M）、`AP-D`（WR30U stock）
- 内网地址替换为 RFC 5737 文档地址 `192.0.2.x` / `198.51.100.x`
- MAC/BSSID 替换为 `02:00:00:00:00:xx`；UUID 替换为 `<UUID-NN>`
- SSID 替换为 `<SSID-NN>`；注入/监听网卡统一为 `mon-if-N`
- 本地/构建机路径替换为 `<local-path>` / `<build-path>` / `<tmp-path>`
- 真实无线密钥在原始基线中已标为 `<redacted>`

## 最终结论与发布

- [v1.1 日志限速与 console 性能验收](2026-12-15-mtwifi-v1.1-log-ratelimit.md)
- [v1.1 生产验收与四台升级记录](2026-12-15-mtwifi-v1.1-rollout.md)
- [RC2 安全加固补丁与测试结果](2026-12-15-mtwifi-rc2-hardening.md)
- [脱钩 chasey 本地构建与 GHA 检查](2026-12-15-mtwifi-decoupled-build-gha.md)
- [v1.2-rc2 固件与升级验证](2026-12-25-mtwifi-v1.2-rc2.md)（预发布）
- [v1.2-rc3 固件与升级验证、受控验收测试结果](2026-12-26-mtwifi-v1.2-rc3.md)（预发布）
- [v1.2-rc3 正式发布前验收 TODO（归档）](2026-12-27-mtwifi-v1.2-rc3-release-todo.md)（2026-12-27 快照）

## 审计与设计过程（2026-12-13）

- [SAEnguine advisory 源码审计](2026-12-13-mtwifi-saenguine-audit.md)
- [SAEnguine 审计 GPT 讨论记录](2026-12-13-mtwifi-saenguine-gpt-discussion.md)
- [9005 / 9006 认证状态审计](2026-12-13-mtwifi-9005-9006-audit.md)
- [R2 认证状态设计](2026-12-13-mtwifi-r2-design.md)
- [R3 状态](2026-12-13-mtwifi-r3-status.md)
- [v3 整体 patch 代码审计](2026-12-13-mtwifi-v3-audit.md)
- [v5 全量代码审计与测试](2026-12-13-mtwifi-v5-audit.md)
- [上游 chasey 042–056 覆盖评估与切换决定](2026-12-13-mtwifi-upstream-042-056-decision.md)

## 现场基线与滚动记录

- [R1 现场基线摘要](2026-12-13-mtwifi-r1-baseline/SUMMARY.md)
  - [AP-A 基线](2026-12-13-mtwifi-r1-baseline/144-RAX3000Me256.txt)
  - [AP-B 基线](2026-12-13-mtwifi-r1-baseline/146-RAX3000M128.txt)
  - [AP-C 基线](2026-12-13-mtwifi-r1-baseline/148-RAX3000M256.txt)
  - [AP-D 基线](2026-12-13-mtwifi-r1-baseline/149-WR30U.txt)
- [R2 单机验证（AP-C）](2026-12-13-mtwifi-r2-test-148.md)
- [R3 四台 rollout](2026-12-13-mtwifi-r3-rollout.md)
- [上游 042–056 基线四台落地（R4）](2026-12-13-mtwifi-upstream-r4-rollout.md)
- [正式验收增量 9001/9002 与四台部署](2026-12-14-mtwifi-accept-delta.md)

## 安全复测、日志与压测分析（2026-12-15）

- [RC2 攻击面复测分析](2026-12-15-mtwifi-poc-analysis.md)
- [防护短测试（PoC，脱敏）](2026-12-15-mtwifi-protection-poc.md)
- [完整防护测试（AP-A / AP-C，脱敏）](2026-12-15-mtwifi-protection-poc-144-148.md)
- [flood / CPU 压测](2026-12-15-mtwifi-flood-stress.md)
- [高频日志与压测混杂分析](2026-12-15-mtwifi-log-ratelimit-analysis.md)
- [max 档日志分层压测（L0/L1/L2/L3）](2026-12-15-mtwifi-log-modemax-144.md)
- [9005 高频管理日志限速候选](2026-12-15-mtwifi-9005-candidate.md)
- [9003 SAE 回收热路径优化候选（未发布）](2026-12-15-mtwifi-9003-candidate.md)

> 历史过程文档按原日期和原始结论保留；最终生产结论以 v1.1 文档与 release
> notes 为准。早期迭代中的草稿补丁仅作本地归档，不在此仓库发布。
