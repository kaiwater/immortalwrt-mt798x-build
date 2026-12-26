# 文档索引

- [BUILDING.md](../BUILDING.md)：构建总览、设备矩阵、校验与常见错误
- [releases.md](releases.md)：Release 命名（k616 = kernel 6.12.116）、资产与容量
- [geodata-apk.md](geodata-apk.md)：OpenClash / PassWall geodata apk
- [lima-local-build.md](lima-local-build.md)：Lima/QNAP 本地构建环境（历史文档，rax-builder 已删除）
- [rmac.md](rmac.md)：mtwifi MAC 随机化方法与验收结果
- [mt76-mtwifi-switch.md](mt76-mtwifi-switch.md)：mainline（mt76）与 chasey（mt_wifi）切换：无线配置、GMAC 命名保护、rmac/LuCI 命令与检查清单
- [release-process.md](release-process.md)：发布门禁（真机刷机成功后才 push/release）
- [../changelogs/](../changelogs/)：每次变更的留档
- [issues-public/](issues-public/README.md)：mt_wifi 7.6.7.3 安全加固与日志限速案例公开文档与 issue（含 RC2/性能/验收记录）

## 迁移记录

- 2026-11-18：完整 fork 重命名为 `immortalwrt-mt798x-25.12-legacy`；
  新建 `immortalwrt-mt798x-build` 作为默认构建仓库，只保留 defconfig/workflow/scripts/docs。
- 2026-11-18：WR30U 改为 256MB RAM 的基础镜像，不带任何代理。
- [../uboot/](../uboot/README.md)：RAX3000M/Me U-Boot 导出（BL2/FIP/bootenv）
- [../test/](../test/README.md)：脱敏后的验收用例与结果（RC3 等）
