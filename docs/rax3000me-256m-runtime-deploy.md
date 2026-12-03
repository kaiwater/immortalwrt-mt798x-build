# RAX3000Me 256MiB NAND 部署手册（给执行 agent）

> 适用设备：**CMCC RAX3000Me**（MT7981B，512 MiB RAM，Micron 256 MiB SPI NAND，无 USB）
> 重要：**这是 RAX3000Me，不是 RAX3000M**。两者的 BL2 / FIP / 镜像互不通用，刷错会砖。
> 本手册只用于 RAX3000Me。

---

## 0. 先确认设备（不确认不要动手）

```bash
cat /tmp/sysinfo/model            # 必须是 CMCC RAX3000Me
cat /proc/mtd                     # 看当前是 114MiB 还是 250MiB 布局
dmesg | grep -i "DRAM\|DDR"       # 确认内存类型（DDR3 / DDR4）
```

判断：

| /proc/mtd 里 ubi 大小 | 当前状态 | 走哪条路径 |
| --- | --- | --- |
| `0x07200000`（114 MiB） | 旧布局，需要迁移 | **路径 B（完整迁移）** |
| `0x0fa80000`（250 MiB） | 新布局，已迁移 | **路径 A（只刷系统）** |

如果 `cat /tmp/sysinfo/model` 不是 `CMCC RAX3000Me`，**立即停止**。

---

## 1. 文件清单与校验

目录内文件（全部是 RAX3000Me 专用）：

| 文件 | 大小 | sha256 |
| --- | --- | --- |
| `rax3000me-256m-bl2-preloader.bin` | 230,232 | `704dc38f2daa0768f7efb615200e9e3c0b822f00a81b14d43b0403f42391b7fb` |
| `rax3000me-256m-fip-uboot.bin` | 1,073,172 | `ff6fe43b605bfd99230ec258b7d123f18207399689ecff1aa53a819b03136cc2` |
| `rax3000me-256m-recovery.itb` | 60,358,656 | `ade2f6b258c7bb64e93e59da48c6eff2…`（见 SHA256SUMS.txt） |
| `rax3000me-256m-sysupgrade-passwall.itb` | 51,642,649 | `b3b24e72d7d75c03334e361782e53a5c…` |
| `rax3000me-256m-sysupgrade-openclash.itb` | 70,517,017 | `1808c01619eaf210d572c9b0892aecf7…` |

动手前先校验：

```bash
sha256sum -c SHA256SUMS.txt
```

**BL2 警告**：`rax3000me-256m-bl2-preloader.bin` 是 **DDR4** 版
（`mt7981-bl2 spim-nand-ddr4`）。正常迁移**不需要写 BL2**，只在 UART 救砖时使用。
如果设备实际是 DDR3，写这个 BL2 会变砖——第 0 步的 DDR 检查就是为此。

---

## 2. 备份（必须）

```bash
# 配置备份
sysupgrade -b /tmp/backup-$(date +%Y%m%d).tar.gz
# 取回本地保存

# 旧 FIP 备份（需要 NAND 可见时）
dd if=/dev/mtdX of=/tmp/old-fip.bin bs=64k     # mtdX = "fip" 分区
# 校验：2,097,152 字节，头部 01 00 64 aa 78 56 34 12
```

---

## 3. 路径 A：已经是 256MiB 布局

只刷系统，选择需要的版本：

```bash
# 二选一
sysupgrade /tmp/rax3000me-256m-sysupgrade-passwall.itb
sysupgrade /tmp/rax3000me-256m-sysupgrade-openclash.itb
```

- `sysupgrade` 会自动重建 `fit` 卷（新镜像更大也没问题）
- 默认保留配置；要全新系统加 `-n`
- 刷完自动重启，约 1–2 分钟

验收：

```bash
cat /proc/mtd                       # ubi 0fa80000
df -h /overlay                      # 约 157–171M
apk info -e luci-app-passwall xray-core sing-box      # 路径 A 的 passwall 版
apk info -e luci-app-openclash                        # openclash 版额外检查
ls -l /etc/openclash/core/clash_meta                  # 应存在，约 13M
```

---

## 4. 路径 B：从 114MiB 布局完整迁移

> 典型场景：设备当前运行 **stock OpenWrt / ImmortalWrt**，BL2（preloader）和 FIP（U-Boot）
> 都是原厂或旧版本，ubi 只有 114 MiB。迁移只替换 **FIP**，**不动 BL2**。

### 4.0 从 stock OpenWrt 的 BL2/FIP 迁移：注意事项与安全流程

#### 先理解三个分区

```text
bl2   0x000000 + 0x100000   ← stock 的 preloader（DDR 初始化 + 加载 FIP）
fip   0x380000 + 0x200000   ← stock 的 BL31 + U-Boot（本次只替换这个）
ubi   0x580000 + 0x0720000  ← stock 的系统（迁移后会变成 0x0fa80000）
```

**为什么只写 FIP**：

- BL2 负责 DDR 初始化。stock BL2 已经能在本机跑起来，说明它和内存类型匹配；
  我们的 FIP 只是 BL31 + U-Boot，跑在 BL2 初始化好的 DRAM 上。
- 我们附带的 BL2 是 **DDR4 版**。stock 机器可能是 DDR3，写错必砖。
  所以正常流程 **不写 BL2**。

#### 写 FIP 前的安全闸门

```text
[ ] cat /tmp/sysinfo/model        = CMCC RAX3000Me
[ ] /proc/mtd 里 fip 分区 offset = 3670016 (0x380000)、size = 2097152
[ ] 已用 sysupgrade -b 备份配置，并取回本地
[ ] 已 dd 出旧 fip（2 MiB），保存到本地
[ ] 输入文件 sha256 与清单一致
[ ] 供电稳定（UPS 或确认不会断电）；写 FIP 过程中断电是唯一会砖的操作
[ ] 如果条件允许，接好串口（115200 8N1，GND/TX/RX）
```

#### 安全流程

```text
1) 备份
   sysupgrade -b /tmp/backup.tar.gz        # 取回本地
   dd if=/dev/mtdX of=/tmp/old-fip.bin bs=64k     # mtdX = fip 分区

2) 校验旧 FIP（可选但推荐）
   wc -c /tmp/old-fip.bin                  # 必须是 2097152
   head -c 8 /tmp/old-fip.bin | od -An -tx1   # 01 00 64 aa 78 56 34 12

3) 写新 FIP
   mtd write /tmp/rax3000me-256m-fip-uboot.bin fip

4) 回读校验（不一致绝对不要重启）
   dd if=/dev/mtdX of=/tmp/fip-rb.bin bs=131072 count=9
   head -c 1073172 /tmp/fip-rb.bin > /tmp/fip-rb2.bin
   sha256sum /tmp/fip-rb2.bin              # 必须等于清单值

5) 断电 → 按住 RESET → 上电 10 秒 → 松开
   （新 U-Boot 会从 TFTP 拉 recovery；TFTP 服务器需先就绪）

6) 在 recovery 里验收 NAND
   cat /proc/mtd                          # 必须出现 0fa80000 "ubi"
   cat /proc/device-tree/soc/spi@1100a000/status   # okay

7) 格式化 UBI（旧 UBI 只覆盖 114 MiB，扩展区有残留，必须格式化）
   ubiformat /dev/mtd0 -y
   ubiattach -m 0

8) 写系统
   sysupgrade /tmp/rax3000me-256m-sysupgrade-passwall.itb
   # 或 openclash 版
```

#### 明确禁止

```text
× 不要把 BL2 写进 bl2 分区（除非确认是 DDR4 且在做 UART 救砖）
× 不要写 RAX3000M 的 fip/bootloader（型号不同，必砖）
× 不要在 mtd write 后、回读校验前重启或断电
× 不要在 NAND 不可见的系统里 sysupgrade
```

### 4.1 写 FIP（先换 bootloader）

在一个 **能看见 NAND** 的系统里执行（旧系统或恢复系统均可）：

```bash
# 核对目标分区
cat /sys/class/mtd/mtdX/name        # 必须是 fip
cat /sys/class/mtd/mtdX/offset      # 必须是 3670016 (0x380000)
cat /sys/class/mtd/mtdX/size        # 必须是 2097152
cat /sys/class/mtd/mtdX/bad_blocks  # 期望 0

# 校验输入
sha256sum /tmp/rax3000me-256m-fip-uboot.bin   # 必须等于清单里的值

# 写入（OpenWrt 的 mtd 自带逐块擦除）
mtd write /tmp/rax3000me-256m-fip-uboot.bin fip

# 回读校验
dd if=/dev/mtdX of=/tmp/fip-rb.bin bs=131072 count=9
head -c 1073172 /tmp/fip-rb.bin > /tmp/fip-rb2.bin
sha256sum /tmp/fip-rb2.bin          # 必须与写入文件一致
```

回读不一致就**不要重启**。

### 4.2 进入 TFTP 恢复

新 FIP 的 U-Boot 支持「按住 RESET 上电即从 TFTP 启动」：

```text
断电 → 按住 RESET → 上电 → 保持约 10 秒 → 松开
```

需要一台 TFTP 服务器：

```text
服务器地址：192.168.1.254（U-Boot 默认 serverip）
路由器地址：192.168.1.1
```

把 `rax3000me-256m-recovery.itb` 放到 TFTP 根目录，并**同时准备两个文件名**
（旧环境和新环境用的名字不同，两个都指向同一个文件）：

```text
immortalwrt-mediatek-filogic-cmcc_rax3000me-initramfs-recovery.itb
immortalwrt-mediatek-filogic-cmcc_rax3000me-256m-initramfs-recovery.itb
```

成功标志：

```text
TFTP 日志出现请求并 sent
约 20–30 秒后设备在 192.168.1.1 起来（SSH 可用）
```

没按住 RESET 会走旧的启动流程（可能仍进旧恢复系统），不会写入任何东西。

### 4.3 格式化 UBI（必须做一次）

旧 UBI 只覆盖 114 MiB，250 MiB 视图会把扩展区的残留数据扫进来，
导致 attach 失败（`bad attaching information, error 1`）。所以：

```bash
ubiformat /dev/mtd0 -y
ubiattach -m 0
ubinfo -a            # 期望 2004 LEBs / 237 MiB 可用 / 0 个卷
```

### 4.4 写入系统

```bash
sysupgrade /tmp/rax3000me-256m-sysupgrade-passwall.itb
# 或 openclash 版
```

`sysupgrade` 会自动创建 `fit` 卷并写入，然后重启。

---

## 5. 验收（两条路径都做）

```bash
cat /proc/mtd                        # mtd0: 0fa80000 "ubi"
ubinfo -a | grep -E "^Name|^Size"    # fit + rootfs_data
df -h /overlay                       # 150M 以上可用
ip -br link | grep -cE "^ra[0-9]"    # 无线接口存在
```

PassWall 版：

```bash
apk info -e luci-app-passwall xray-core sing-box
/etc/init.d/passwall enabled && echo enabled
```

OpenClash 版（同时含 PassWall）：

```bash
apk info -e luci-app-openclash luci-app-passwall
ls -l /etc/openclash/core/clash_meta     # 约 13M
```

---

## 6. 回滚

| 场景 | 做法 |
| --- | --- |
| 只想换回旧 bootloader | 把备份的旧 fip 写回 `fip` 分区，同样回读校验 |
| 系统起不来 | 按住 RESET + TFTP 仍然可用（不依赖 U-Boot 里的环境变量） |
| UBI 状态混乱 | 重新 `ubiformat /dev/mtd0 -y`，再按 4.4 写系统 |
| 配置丢失 | 用第 2 步的 backup.tar.gz 恢复（`sysupgrade -r`） |

---

## 7. 禁止事项

1. **不要把 RAX3000M 的 BL2/FIP/镜像刷到 RAX3000Me**：文件名里 `rax3000m` 与
   `rax3000me` 只差一个字母，但 DTS/交换机/分区定义不同。
2. **不要用 DDR3 设备刷 DDR4 的 BL2**。
3. **不要在 NAND 不可见的系统里 sysupgrade**（会写不进去或写坏）。
4. **不要跳过 `ubiformat`**：从 114 MiB 迁移时不做这一步，UBI 无法 attach。
5. **不要在没有备份的情况下写 FIP**。
