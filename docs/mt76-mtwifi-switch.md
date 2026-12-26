# MT7981 在 OpenWrt mainline（mt76）与 chasey（mt_wifi）之间切换

适用：CMCC RAX3000M（128M/256M）、RAX3000Me（256M）、Xiaomi WR30U
（MT7981 / filogic）。本文记录 **mt76/mac80211 ↔ mt_wifi 厂商驱动** 互相切换
时容易丢失配置或导致管理口/WiFi 不上线的点，配套模板见
[`scripts/utils/rc.local.example`](../scripts/utils/rc.local.example)。

> 所有命令只在本机/自有设备执行；备份含 SSID/密钥，禁止把真实地址、SSID、
> BSSID/MAC、密钥或原始终端日志提交到仓库。

## 1. 无线配置不是同一套格式

| 栈 | `/etc/config/wireless` 设备段 | 接口段 | 关键字段 |
| --- | --- | --- | --- |
| OpenWrt mainline（mt76） | `wifi-device 'radio0'` / `'radio1'` | `device 'radio0'` / `'radio1'` | `type 'mac80211'`、`path 'platform/soc/18000000.wifi'` / `...wifi+1'`、`band '2g'/'5g'` |
| chasey（mt_wifi） | `wifi-device 'MT7981_1_1'` / `'MT7981_1_2'` | `device 'MT7981_1_1'` / `'MT7981_1_2'` | `type 'mtwifi'`、`phy 'ra0'` / `'rax0'`、`band '2g'/'5g'`，可含厂商私有选项（如 `dbdc_main`、`sae_*` 等） |

切换时不能原样保留另一栈的 `/etc/config/wireless`：

- **mainline → mt_wifi**：`radio0/radio1` + `type 'mac80211'` 对 `mtwifi-cfg`
  无效，无线不会按原配置拉起。刷机前恢复该机自己的 chasey `mtwifi` 无线备份
  （`MT7981_1_1` / `MT7981_1_2`，`phy ra0` / `rax0`），再把当前 mainline 的
  `channel`、`htmode`、`country`、`beacon_int` 以及各接口的 `ssid`、`encryption`、
  `key`、`network`、`disabled`、`hidden`、`ieee80211w` 同步进去。
- **mt_wifi → mainline**：`type 'mtwifi'` 与 `MT7981_1_*`/`phy ra*` 对
  mac80211 无效；改为 `radio0/radio1`（`type 'mac80211'` + `path`）并删除
  `sae_*`、`kicklow` 等厂商私有选项。`macaddr 'random'` 等标准选项按需启用。
- 刷前备份、刷后验证：

  ```sh
  cp -a /etc/config/wireless /root/wireless.before-switch
  uci -q show wireless    # 检查 wifi-device 只有目标栈的一套
  iw dev                  # 或 iwinfo / iwpriv（mt_wifi）
  iw dev | grep -E 'Interface|type|channel'
  ```

- 无线配置因设备而异：不要把另一台机器的配置或 `.dat` 直接复制过来。

## 2. GMAC 命名保护：`eth1` ↔ `wan`

chasey 与 mainline 可能把 GMAC1 命名为不同名字（常见 `eth1` 与 `wan`）。
保留配置刷机时若 `/etc/config/network` 仍把不存在的名字放进
`device`/`br-wan-bypass` 的 `ports`，桥会没有端口，管理地址或 WAN 不可用。

在 `/etc/rc.local` 加一段**幂等**检查（完整模板见
[`scripts/utils/rc.local.example`](../scripts/utils/rc.local.example)）：

- 检测 `/sys/class/net/wan` 存在且 `eth1` 不存在时，把
  `/etc/config/network` 里的 `option name|device|ifname 'eth1'`、
  `list ports 'eth1'` 改为 `'wan'`；
- 反向检测 `/sys/class/net/eth1` 存在且 `wan` 不存在时，把 `'wan'` 改为
  `'eth1'`；
- 只在确有修改时 `logger -t gmac-guard ...` 并异步重启 network。

刷机前也可按目标内核手动预转换（设备项与桥 `ports` 都改），但保留 guard
作为开机兜底。`/etc/rc.local` 需在 `/etc/sysupgrade.conf` 保留，并确认：

```sh
ls -l /etc/rc.local                 # 可执行
sh -n /etc/rc.local                 # 语法检查
ip -br addr show                    # 管理桥拿到了预期地址
uci -q get network.@device[2].ports # 桥端口与实际网卡一致
grep -E 'wan|eth1' /etc/config/network
logread | grep gmac-guard
```

> guard 只应改写 `/etc/config/network` 中精确的 `'wan'`/`'eth1'`
> 设备名与 ports，不要放宽为全局字符串替换，也不要改动防火墙/VLAN 名称。

## 3. `rmac`：mt_wifi 专用 MAC 维护与 LuCI 命令

mt_wifi 不使用 OpenWrt 自带 MAC 随机化；`/root/rmac.sh`（仓库源文件
[`scripts/utils/rmac.sh`](../scripts/utils/rmac.sh)，说明见
[`rmac.md`](rmac.md)）生成随机本地管理 MAC 并写入 per-band `.dat`，最后重载
无线。**LuCI Custom Commands 的 `rmac` 必须指向该脚本，而不是 `/sbin/wifi`**：

| 项目 | mt_wifi（正确） | mt76/通用（不要混用） |
| --- | --- | --- |
| MAC 维护命令 | `name 'rmac'` → `/root/rmac.sh` | `/sbin/wifi` 只做通用重载，不会更新 `.dat` |
| 取噪声/STA 命令 | `name 'getDbm_mtwifi.sh'` → `/root/getDbm_mtwifi.sh` | `name 'getDbm'` → `/root/getDbm.sh`（QCA/mt76 nl80211 版） |

注意：

- **mainline → mt_wifi** 刷回后，`/etc/config/luci` 可能仍残留 mainline 的
  `remac`（`/sbin/wifi`）或 `getDbm`（`/root/getDbm.sh`）条目，检查并改回：

  ```sh
  uci show luci | grep -E 'command.*=|\.name=|\.command='
  uci get luci.cfg099944.command   # 期望 /root/rmac.sh
  uci get luci.cfg0a9944.command   # 期望 /root/getDbm_mtwifi.sh
  # 若 section 名不同，按 .name 找到对应 command 再改；保持 section ID 不变
  ```

  不要把真实密钥/接口输出贴进 issue；`getDbm` 公开接口通常固定为
  `cfg0a9944`，测试时不要直接调用 `rmac` 端点，除非已准备重新随机化 MAC
  并接受客户端断线。
- `/root/rmac.sh`、`/root/getDbm_mtwifi.sh`、`mtwifi_dash` 等位于 `/root/` 或
  自定义目录，需在 `/etc/sysupgrade.conf` 保留（至少 `/root/`）；mainline
  清理过的条目要按需恢复。切换完成后验证：

  ```sh
  ls -l /root/rmac.sh /root/getDbm_mtwifi.sh /etc/init.d/mtwifi_dash
  /etc/init.d/mtwifi_dash status 2>/dev/null || ps w | grep '[m]twifi_dash'
  /root/getDbm_mtwifi.sh | head
  ```

## 4. 切换前备份与恢复边界

- 任何 sysupgrade 前先 `sysupgrade -b` 备份并校验 SHA256，同时把固件副本归档。
- 备份只恢复到同一台设备；`.dat` 是 per-device profile，不同设备 MAC/BSSID
  会冲突（参见 `docs/issues-public/` 中 BSSID clone storm 案例）。
- 保留配置升级通常会保留 `/etc/config/*` 与 `/root/`，但**不会自动修复**
  跨栈格式、GMAC 命名或 mainline 清理过的自定义工具条目，需要按上面清单
  逐项核对。

## 5. 快速检查清单

**mainline → mt_wifi**

1. 备份并校验 SHA256。
2. 恢复/转换 chasey `MT7981_1_1`/`MT7981_1_2` 无线配置并同步 SSID/加密/信道等。
3. `/etc/config/network` 改回 `eth1`，并保留 `rc.local` GMAC guard。
4. 恢复 `/root/rmac.sh`、mt_wifi air-quality 工具、sysupgrade 条目；LuCI
   `rmac`/`getDbm_mtwifi.sh` 指向 mt_wifi 脚本。
5. 刷机保留配置，核对版本/内核/`mt_wifi.ko`/firmware 哈希、`eth1` 与管理地址、
   2.4G/5G VAP、`mtwifi_dash` 与 `getDbm` 接口。

**mt_wifi → mainline（mt76）**

1. 备份并校验 SHA256。
2. 无线配置转换为 `radio0/radio1`（`mac80211`），去掉厂商私有项。
3. `/etc/config/network` 的 `eth1` 改回 `wan`（或依赖 guard），确认桥端口。
4. 停用/移除 mtwifi 专用自启与 iwinfo 覆盖，避免影响 mainline 的 mac80211/iwinfo；
   LuCI 命令不要继续指向 `getDbm_mtwifi.sh`/`rmac.sh`。
5. 刷机保留配置，核对 `eth1`/`wan`、无线接口、`iwinfo`、管理地址与服务。
