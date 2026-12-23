# Leica M9 Pro Max v1.3 RC23-C2

给徕卡 M9 的非官方社区固件：在 LiJianle 的 Pro Max v1.3 地基上，加入机内「除碳 5219」电影胶片模拟与自适应红晕、三档 HDF 高光柔焦、SD 卡外置 .M9F 胶片生态，以及六轮无损系统加速。

本版已于 2026-12-23 经作者实机刷机验证，按正式版发布。

![封面](promo/01-cover.jpg)

![除碳5219 与电影红晕](promo/02-5219-halation.jpg)

![HDF 高光柔焦](promo/03-hdf.jpg)

![实拍画廊](promo/04-gallery.jpg)

![六轮无损系统加速](promo/05-speed.jpg)

![全功能一览](promo/06-features.jpg)

## 本版更新

- **除碳 5219**：81 波段物理光谱 Kodak Vision3 500T 色彩建模，暗调自适应电影红晕（RC23-C2 调整了红晕的局部高反差门控与增益）。
- **HDF 高光柔焦**：机内弱 / 中 / 强三档空间柔光漫散，可叠加所有外置胶片，不必外挂柔光镜。
- **外置胶片生态**：.M9F 胶片文件放 SD 卡 `FILM/` 文件夹，开机自动扫描，免重启切换；本版新增高对比黑白 `08GR2BWH.M9F`（GR2 BW HC）。
- **六轮无损提速**：编码与特效热路径连续优化，每轮以输出逐字节一致为验收标准；百分比为指令级模拟对照，实机耗时以具体卡速与场景为准。
- **细节修复**：波轮放大回放色彩修复、菜单分组收纳（拍摄 / 滤镜 / 系统）、福伦达 NOKTON 50/1.5 II MC 大光圈暗角矫正。
- 不动 14-bit 无压缩 DNG 原始采样；关闭特效即回归原厂直出。

## 怎么用

1. 下载 Release 里的 zip，解压。
2. 把 `M9-2_013.UPD` 放 SD 卡根目录，在相机里升级固件。刷机前备份照片、充满电池，刷写过程中不要断电或取卡。
3. 把 `FILM` 文件夹整个拷到 SD 卡根目录，滤镜必须在 `FILM/` 里才生效。
4. 开机后在菜单里选滤镜；加载完成后自动展开列表。

固件 SHA-256：`2656fc507e997886a7ed8465af5c78ffa16cee9a7d950c231c116ca9833037fa`

## 外置胶片

- `01GRP040.M9F` GR2 Pos 40
- `02GRP050.M9F` GR2 Pos 50
- `03GRP100.M9F` GR2 Pos 100
- `04GR3NEG.M9F` GR3 Neg
- `05K5207.M9F` Kodak 5207
- `06KTX400.M9F` Kodak TX400
- `07KUM400.M9F` Kodak UM400
- `08GR2BWH.M9F` GR2 BW HC（高对比黑白，本版新增）

## 致谢

本固件站在前人的肩膀上：

- 地基来自 LiJianle 的开源 M9 Pro Max 固件（github.com/LiJianle/leica-m9），菜单、白平衡、JPEG 与 Profile 联动都源于此，感谢作者把成品开放出来。
- 正片色彩参照理光 GR II 的正片模式，负片参照 GR III / IIIx 的负片路径。
- 镜头矫正参数来自 Adobe 的镜头配置文件（福伦达 NOKTON 50/1.5 II MC）。

## 源码与许可

源码已整理开源（MIT）：`src/film-sd/` 为 SD 滤镜实现与离线测试，`tools/` 为早期色彩工具，`promo/` 为宣发图，构建说明见 `BUILDING.md`，文件清单见 `MANIFEST.md`。上游 Pro Max 许可证保留在 `third-party/LICENSE-upstream-ProMax`，Release 包内另附 `LICENSE-UPSTREAM.txt` 与 `LICENSE-PROFILES.txt`。

Kodak、Ricoh、Leica、GR 为其各自所有者的商标；滤镜名称不代表官方背书。本固件为非官方社区研发，与徕卡官方无关。

刷机有风险，后果自负。
