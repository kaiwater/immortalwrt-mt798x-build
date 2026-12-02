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
| `rax3000me-256m-recovery.itb` | 60,358,656 | `1808c01619eaf210d572c9b0892aecf7…`（见 SHA256SUMS.txt） |
| `rax3000me-256m-sysupgrade-passwall.itb` | 51,642,649 | `b3b24e72d7d75c03334e361782e53a5c…` |
| `rax3000me-256m-sysupgrade-openclash.itb` | 70,517,017 | `ade2f6b258c7bb64e93e59da48c6eff2…` |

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
