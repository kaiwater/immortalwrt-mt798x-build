# RAX3000M / RAX3000Me U-Boot 导出文件

本目录保存从当前在网设备实际导出的 BL2 preloader、FIP（BL31 + U-Boot）和
U-Boot 环境文本。文件按机型/容量分目录；所有二进制均为从设备分区读取后去除
尾部 `0xFF` 填充的原始镜像，未做重打包或修改。

> 当前在网可导出的 RAX 设备为：
> - RAX3000M 128M（`cmcc_rax3000m`）
> - RAX3000M 256M（`cmcc_rax3000m-256m`）
> - RAX3000Me 256M（`cmcc_rax3000me-256m`）
>
> 当前没有 RAX3000Me 128M 实机，因此未提供该变体的实机导出。
> 不同型号（RAX3000M vs RAX3000Me）以及不同 NAND 布局的 BL2/FIP 不能混用。

## 文件清单

| 变体 | 文件 | 大小 (bytes) | SHA256 |
|---|---|---:|---|
| `rax3000m-128m` | `bl2.bin` | 226133 | `8c76f59f30fc95e99d398c6bf9d1c2a0af7f015b4438a16f96b2486ea86c6e9c` |
| | `fip.bin` | 1036353 | `00a158446afeeb47d0ccf917a6facd89cc97f698465cd76bf67f9895df94ebe6` |
| | `bootenv.txt` | 4904 | `2276c0cdbbcde7cc1de7b62052b44f301a3db2a9cf3e595c8fcbea0b724dc807` |
| `rax3000m-256m` | `bl2.bin` | 226133 | `7b87abe283b039d976a8a7dcbd4b7b6d90d00c991b17db641d6880d9d848b4c1` |
| | `fip.bin` | 1073012 | `816f02b8bd39a693f459cd5ded999fb3298b713deb77bc84fde0cf3945599ee0` |
| | `bootenv.txt` | 4572 | `76f404f28f7c42dd189ea72383393bf0acf71613c3f07cb158d0893bb075f30e` |
| `rax3000me-256m` | `bl2.bin` | 226133 | `410de9ab3b1521aeb985c9ab0fe667849bb00312b09b2c9f24bd4a8ea4533851` |
| | `fip.bin` | 1073172 | `ff6fe43b605bfd99230ec258b7d123f18207399689ecff1aa53a819b03136cc2` |
| | `bootenv.txt` | 4877 | `a9e6508205907f6d26a0fa3e05dcd0dc8d7803468a08b2da78430c749502dc08` |

## 导出方式

- 分区布局（三台 RAX 设备一致）：`bl2` = mtd4（1MiB）、`fip` = mtd1（2MiB）、
  `u-boot-env` = mtd3（512KiB）；使用 `/dev/mtdXro` 只读导出。
- `bl2.bin` / `fip.bin` 从对应分区原样导出后仅裁掉末尾 `0xFF` 填充。
- `bootenv.txt`：
  - `rax3000m-256m`：设备 UBI 卷 `ubootenv`/`ubootenv2` 存在，使用
    `fw_printenv` 导出当前生效环境；其中的真实 `ethaddr` 已脱敏为
    `02:00:00:00:00:00`，刷回前请恢复本机 MAC。
  - `rax3000m-128m`：无 UBI `ubootenv` 卷且 `u-boot-env` 分区为空，当前生效
    环境为 FIP 内建默认环境；从 FIP 提取为文本。
  - `rax3000me-256m`：当前 UBI 无 `ubootenv`/`ubootenv2` 卷，当前生效环境为
    FIP 内建默认环境；从 FIP 提取为文本。
- `bootenv.txt` 保留 U-Boot 默认的 `ipaddr=192.168.1.1` /
  `serverip=192.168.1.254`（上游默认值，不包含现场内网信息）；目标机器
  MAC 等设备专属字段请使用本地备份或 factory 数据。

## 风险提示

- BL2 负责 DDR 初始化，型号/DDR 类型选错会无法启动；写 FIP/BL2 前必须确认
  分区布局和供电稳定。
- 这些导出文件用于备份/恢复参考，不替代上电前的串口与刷机校验。
