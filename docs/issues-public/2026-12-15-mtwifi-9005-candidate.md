# mt_wifi 9005 高频管理日志定向限速候选（2026-12-15）

状态：候选实现已通过 clean prepare + 交叉编译与 GPT 候选审计；已清理 debug.h 无关 diff 并重编译通过；尚未合入 RC2/v1 路线。

## 背景

Graylog 6.2 最近 6 小时 AP 四源计数（总 83,035，kernel 80,499）：

| 类型 | 6h | 压测窗 06:20–07:10 | 目标 |
|---|---:|---:|---|
| `AUTH -Wrong algorithm` | 33,314 | 26,845 | P0 |
| `entrytb_aid_aquire` | 9,080 | 3,205 | P0 |
| `wifi_sys_disconn_act` | 5,973 | 3,205 | P0 |
| `Del Sta` | 5,954 | 3,200 | P0 |
| `New Sta` | 5,772 | 3,200 | P0 |
| `Disassoc STA` / `MacTableMaintenance` | 5,365 | 3,129 | P0 |
| `Recv Assoc` / `Send Assoc response` | 2,170 | 12 | P0 |
| `invalid status` / `WPAValidateRSNIE` | 1,431 / 1,059 | 0 | P1 |
| `NOT_ROBUST_UNICAST_FRAME` | 352 | 0 | 9004 独立 |

## 设计（GPT 审计方向）

- 保持 9004 = PMF-only；9005 负责高频管理日志。
- `debug.h` 新增通用 per-callsite 宏：
  - `MTWF_DBG_RL(pAd, Category, SubCategory, Level, ...)`
  - `MTWF_LOG_RL(Category, SubCategory, Level, Fmt)`（保留 `MTWF_LOG`+`MTWF_PRINT` 格式）
  - 保留 `DBG` 编译条件；先做原 `DebugCategory` /
    `DebugSubCategory[Level][Category]` 检查，通过后才进入
    `___ratelimit(&_state, __func__)`；每个调用点独立
    `static DEFINE_RATELIMIT_STATE(_state, 5 * HZ, 5)`。
  - 非 `DBG` 构建为空宏；不改变控制流、返回值或 PMF 行为。
- 纳入站点（独立桶，5s / burst 5）：
  1. `embedded/fsm/ap_mgmt_auth.c`: `AUTH -Wrong algorithm`
  2. `embedded/mgmt/mgmt_entrytb.c`: `entrytb_aid_aquire`（MTWF_LOG_RL）、
     `New Sta`、`Del Sta`
  3. `embedded/ap/ap.c`: `MacTableMaintenance` 的 `Disassoc STA ... RSSI Kickout`
  4. `embedded/fsm/ap_mgmt_assoc.c`: `invalid status code`、
     `Recv Assoc from STA`、`%s Send %s response (Status=...)`
  5. `embedded/security/cmm_wpa.c`: `WPAValidateRSNIE` 的
     `Encryption of the AP can't allow sta with use None Encryptype access`
  6. `embedded/common/wifi_sys_info.c`: `wifi_sys_disconn_act` 的 `wdev_idx` 日志
- 不纳入：panic/BUG/Oops/OOM/firmware assert/DMA/ring/SAE 不变量/timer shutdown/
  密钥安装/认证内部状态不一致等关键日志。

## 分支与补丁

- 补丁：`../../patches/mt_wifi/9005-mtwifi-rate-limit-highfreq-mgmt-logs.patch`
- 仅 9005：分支 `25.12-9005-candidate` @ `10cc76c3c8`（基于 RC2 `3fd6146165`）
- RC2 + 9004 + 9005：分支 `25.12-9004-9005-candidate` @ `f6b7e92985`
- RC2 + 9003 + 9004 + 9005：分支 `25.12-9003-9004-9005-candidate` @ `ea6f7d7f5a`
- 9005 可独立应用于 RC2（不依赖 9003/9004 文件改动）。

## 编译状态

- [x] clean prepare 9001→9002→9003→9004→9005 全部 plaintext 应用成功
- [x] `make package/mtk/drivers/mt_wifi/compile -j8` 退出码 0（分支
  `25.12-9003-9004-9005-candidate` @ `1f92b1fbe6`）
- [x] 无新增 error；`MTWF_DBG_RL/MTWF_LOG_RL` 宏内 static
  `DEFINE_RATELIMIT_STATE` 编译通过
- 产物 sha256（9001+9002+9003+9004+9005）：
  - 未 strip：`build_dir/.../mt_wifi/mt_wifi_ap/mt_wifi.ko`
    `433e139b1f32c6a3099475c0c1f4d260e9aac2c36aeef4cb6496f3ba0f4cbfff`
    （清理 MTWF_DBG_NP 无关 diff 后增量重编译哈希不变）
  - 安装用 strip 后：`build_dir/.../mt_wifi/ipkg-aarch64_cortex-a53/kmod-mt_wifi/lib/modules/6.12.118/mt_wifi.ko`
    `aee7980b9d7aca07a713e7e08c25029a8e3c45e723a1c766bd1625967ef8bd90`
  - apk：`bin/targets/mediatek/filogic/packages/kmod-mt_wifi-6.12.118.7.6.7.3-r1.apk`
    `183d53d01777f2a55551ff3594698b26d776cd34f10e407a02b411384d0fe8c2`

## GPT 审计与压测方法论结论

- GPT 建议先剥离日志成本再评价 9003；9004 保持 PMF-only，9005 独立；
  不使用全局日志桶。
- 日志环境三层：L0 Default / L1 No-console（运行时压低
  `/proc/sys/kernel/printk`）/ L2 Quiet（关闭高频普通日志，保留 ERROR/安全日志；
  探索可用运行时 `DebugCat=0`，正式需独立测试构建）。
- 先在同一 RC2 测试 AP 上做 L0/L1/L2 归因；本机目标只对 `AP-A` max 档执行。


## GPT 审计结论（9005）

- 9005 代码审计：**通过候选审计**。
  - per-callsite `static DEFINE_RATELIMIT_STATE` 展开在独立块作用域，桶独立；
    同一调用点跨客户端/BSS/部分 adapter 共享，符合要求。
  - 过滤顺序保留 DBG → DebugCategory → DebugSubCategory → ratelimit → 原日志；
    `MTWF_LOG_RL` 保持 `MTWF_PRINT Fmt` 括号式接口。
  - `__func__` 作为 ratelimit tag 合适；同一函数多站点汇总无法区分调用点，
    但不影响桶独立性。
  - 5s / burst 5 合理：以当前 Wrong algorithm 5,833–15,803/60s 估算，
    理论上限压缩到约 60/60s（约 99%）。
  - 站点覆盖占 6h kernel 日志约 87.10%（9004+9005 约 87.54%）；暂时不再扩大站点。
  - 已按要求修复与 9005 无关的 `MTWF_DBG_NP` 格式 diff。
- GPT 建议 Graylog 统计区分原始日志条数、suppressed 汇总条数及汇总内 suppressed 数量，
  避免把限速误判为异常事件下降 99%。
