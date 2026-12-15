# 脱钩 chasey 本地构建与 GHA 检查（2026-12-15）

## 1. 脱钩构建（不依赖 kaiwater/immortalwrt-mt798x-rebase）

- 构建机：<build-host> `rax-src`
- 上游：`chasey-dev/immortalwrt-mt798x-rebase` `25.12` @
  `419ca3e139f3052a243fed30ae2795552910ac59`
- 本地临时分支：`25.12-decoupled-v1.1`（HEAD 即 chasey `419ca3e139`）
- 按 build repo `kaiwater/immortalwrt-mt798x-build` main `2fb50d8`
  的 GHA 步骤应用：
  - `scripts/inject-rax3000m-256m.py .`
  - `scripts/inject-rax3000me-256m.py .`
  - `patches/dropbear/*.patch`（dropbear 2025.89，0009–0012）
  - `patches/mt_wifi/*.patch`（8001 + 9001/9002/9004/9005）
  - `scripts/stamp-version.sh` / `scripts/prepare-openclash.sh`
- 与 release 分支 `f6b7e92985` 源码树对比：仅
  `scripts/prepare-openclash.sh`（由 build repo 外部提供）和无关
  `.config.wr30u-bak` 有差异；编译相关文件完全一致。
- 使用 build repo main `defconfig/rax3000m-openclash.config`（本地仅补
  ccache/go-bootstrap 环境项）执行 clean `mt_wifi` 编译与 `make -j8`。
- 构建结果：版本 `r0+33-419ca3e139`，`BUILD_STAMP='20261215 173943'`，
  产物归档 `<build-path>`（四 RAX profile）。

### mt_wifi.ko 哈希对比

| 项目 | 脱钩构建 | 当前 release D (f6b7e92985) | 结果 |
|---|---|---|---|
| build_dir 未 strip ko | `c3884200ec1df1548137b02a005ad0938f97885876753396bfda5a9e77c66a70` | `c3884200ec1df1548137b02a005ad0938f97885876753396bfda5a9e77c66a70` | 一致 |
| ipkg/rootfs strip ko | `a1e0fa3e4dfe5feea4c5dcf99853d294ca4770e01d40b79a0e96f3913d246062` | `a1e0fa3e4dfe5feea4c5dcf99853d294ca4770e01d40b79a0e96f3913d246062` | 一致 |

四 profile（`cmcc_rax3000m`、`cmcc_rax3000m-256m`、
`cmcc_rax3000me-256m`、`cmcc_rax3000me`）rootfs 内 `mt_wifi.ko` 均为
`a1e0fa3e…`。镜像整体 SHA256 因 revision/BUILD_STAMP 不同而不同：
- `cmcc_rax3000m-squashfs-sysupgrade.itb`：`f19eb31c…`
- `cmcc_rax3000m-256m-squashfs-sysupgrade.itb`：`8a6df4b0…`
- `cmcc_rax3000me-256m-squashfs-sysupgrade.itb`：`48d201d3…`
- `cmcc_rax3000me-squashfs-sysupgrade.itb`：`c829d235…`

## 2. GHA 可用状况检查与修复

- 用 `actionlint 1.7.12` 检查 `.github/workflows/*.yml`：
  - 修复原问题：`softprops/action-gh-release@v1` runner 过旧，
    5 个 workflow 全部升级为 `@v3`
  - `auto_360T7.yml` 补齐 `permissions: contents: write`，修正 artifact 名
  - `defconfig/rax3000m-360T7.config` 关闭导致 `rust [host]` 失败的
    `Shadowsocks_Rust` / `shadowsocks-rust` 选项
  - `rax3000m.yml` 补充 `stamp-version.sh` 版本标记
  - 修复后 actionlint 0 报错
- 当前 GitHub 状态：`auto_rax3000m.yml`、`keepalive-rax3000m-cache.yml`、
  `rax3000m.yml`、`redmi_ax6000.yml`、`wr30u.yml` 为 active；
  `auto_360T7.yml` 仍为 `disabled_manually`（配置已修，暂未重新启用）。
- build repo `main` / tag `mtwifi-sae-accept-v1.1` →
  `2fb50d82baf7c8e5fd17a941b6b95d13c4577288`。
