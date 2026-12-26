# MT7981 RC3 验收套件（mt_wifi v1.2-rc3）

对应 release：`mtwifi-sae-accept-v1.2-rc3`
设备版本：`r0-910bfbd`，内核 `6.12.122`
被测设备：

- **AP-A**：RAX3000Me 256M（`cmcc_rax3000me-256m`，`--ap a`）
- **AP-D**：WR30U stock（`xiaomi_mi-router-wr30u-stock`，`--ap d`）

测试用例与结果条目：

- [`results/results.md`](results/results.md)：T00–T11 汇总与脱敏统计
- [`results/offline.txt`](results/offline.txt)：T00 离线白盒输出
- [`results/`](results/)：选定运行轮次的脱敏 `summary.json`

## 目录

| 文件 | 说明 |
| --- | --- |
| `qa.py` | 真机用例：`pre kismet soak series cache expiry mixed hold reload reboot` |
| `offline.py` | T00 离线白盒：给定 B1 源码两文件的 SHA256 后编译 C 桩并断言 |
| `test_qa.py` | 套件自身单元测试（5 项，无真机操作） |
| `compare.py` | T10 RC2/RC3 成对 series 对照统计 |
| `radio.sh` | 把整块专用 PHY 放入临时 netns 的 wpa_supplicant 控制层 |
| `borrow.sh` | 维护窗口内短暂停止/恢复 Kismet 的辅助脚本 |

## 环境配置

测试脚本不内置任何真实内网地址、用户名或设备接口名。按测试台设置：

```sh
export QA_AP_A_IP=192.0.2.11        # AP-A 地址；示例为 RFC 5737 文档地址
export QA_AP_D_IP=192.0.2.12        # AP-D 地址
export QA_SSH_BIND=192.0.2.10       # 可选：ssh -b 源地址（管理机地址）
export QA_SSH_USER=root             # SSH 登录用户
export QA_MGMT_IF=eno1              # 管理机有线管理接口（默认 eno1）
```

要求 Python 3.10+、OpenSSH、ping、iw、wpa_supplicant、cc（离线测试用）。
脚本要求以非 root 用户运行；`radio.sh` 通过 `sudo bash radio.sh <专用STA>` 启动，
取消前必须先结束终端 B，再在终端 A 按 Ctrl+C。

## 用例

| 项目 | 内容 | 通过条件 |
| --- | --- | --- |
| T00 离线白盒 | 编译固定哈希的 B1 函数，模拟时钟/锁/槽位 | 7 行 PASS；任意编译错误/断言失败均失败 |
| T01 pre | 身份、版本、模块/firmware 哈希、日志级别、有线 ping | 全匹配且无严重内核记录 |
| T02 series | 纯 WPA3，20 轮主动断开/清缓存/重连 | 全部指定 BSSID、PMF、COMPLETED，无异常 |
| T03 cache | 同 STA 保留 PMKSA 缓存重连 5 轮 | 每轮成功且观测到缓存使用、无重复 SAE 迹象 |
| T04 expiry | 初次关联后断开等待 315s，清客户端缓存重连 | SAE+PMF 恢复成功 |
| T05 mixed | mixed BSS 分别锁定 PSK 与 SAE 各 3 轮 | 各自只接受对应 AKM，稳定完成 |
| T06 hold | 专用 STA 连续在线 600s | 每秒 COMPLETED，无断开事件 |
| T07 reload | 显式确认后维护窗口 `wifi reload` | 观察到断开且 boot ID 不变、240s 内恢复稳定 |
| T08 reboot | 显式确认后维护窗口 `reboot` | boot ID 变化，身份复核一致，240s 内恢复稳定 |
| T09 soak | 恢复业务后只读 48h 稳态采样 | 周期采样无自动失败条件；24/48h 节点人工复核 |
| T10 对照 | RC2/RC3 同条件三对 series | 需另行批准回刷 RC2 后，三对成对比较 |
| T11 Kismet | 测试前/借卡恢复后/最终检查 | 主进程数、采集源与 HTTP 200；另核对计数增长 |

真机命令示例（在 `test/rc3` 目录执行）：

```sh
python3 -m unittest -v
python3 offline.py <sae.c> <sae_cmm.h> | tee results/offline.txt
python3 qa.py pre --ap a
python3 qa.py pre --ap d
python3 qa.py series --ap a --iface "$STA" --rounds 20
python3 qa.py cache  --ap a --iface "$STA" --rounds 5
python3 qa.py expiry --ap a --iface "$STA"
python3 qa.py mixed  --ap a --iface "$STA" --mode psk --rounds 3
python3 qa.py mixed  --ap a --iface "$STA" --mode sae --rounds 3
python3 qa.py hold   --ap a --iface "$STA" --hold 600
python3 qa.py reload --ap a --iface "$STA" --confirm reload-a
python3 qa.py reboot --ap a --iface "$STA" --confirm reboot-a
python3 qa.py soak   --ap a --hours 48 --interval 60
```

## 判定约定

- 退出码：`0` PASS、`2` REVIEW/参数错误、`1` FAIL；无 `result` 的中断运行按未完成处理。
- 每轮运行写入 `runs/<utc时间>-<AP>-<case>-<pid>/events.jsonl` 与 `summary.json`；
  不保存 SSID、BSSID、密钥或原始驱动调试输出。
- `REVIEW` 只表示证据不足或需要人工复核，不自动算 PASS。
- T00 断言覆盖空闲快速返回、过期/强制扫描、重复 mark、低槽位解锁期间 mark、
  budget=2、满表清理、仅清 removable、anti-clogging、两种 same_mac 顺序回退与
  唯一有效 ACCEPTED 缓存读取。

## 脱敏说明

- 设备统一以 `AP-A` / `AP-D` 表示；测试脚本默认地址为 RFC 5737
  `192.0.2.0/24` 示例地址，不包含真实内网地址。
- `radio` 字段（随机标签）不写入公开结果；`ap` 已映射为 `AP-A` / `AP-D`。
- 原始 `events.jsonl`、真实 SSID/BSSID/MAC/密钥和现场主机信息不随仓库发布；
  仅保存脱敏后的 `summary.json`、统计与用例说明。
