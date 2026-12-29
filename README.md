# Leica M9 Pro Max RC24 正式版

**只推荐 RC24，新装/升级只下 RC24。** RC36.5 因真机反馈问题（回放顶部红色横条、C 档/自拍档不生效）已于 2026-12-29 撤下，已刷 RC36.5 的用户建议回退 RC24。

> **新手注意：不要只下载仓库根目录的固件文件。** 请到 Releases 下载 RC24 的 zip，解压后把固件放 SD 卡根目录，并把 FILM 文件夹整个拷到 SD 卡根目录；只刷固件不拷 FILM，机内没有胶片可选。

给徕卡 M9 的非官方社区固件：在 LiJianle 的 Pro Max v1.3 地基上，加入机内「除碳 5219」电影胶片模拟与自适应红晕、三档 HDF 高光柔焦、SD 卡外置 .M9F 胶片生态，以及六轮无损系统加速。

零内置胶片，全部走 SD 卡 FILM/ 外置胶片，共 8 款。

![封面](promo/01-cover.jpg)

![除碳5219 与电影红晕](promo/02-5219-halation.jpg)

![HDF 高光柔焦](promo/03-hdf.jpg)

![实拍画廊](promo/04-gallery.jpg)

![六轮无损系统加速](promo/05-speed.jpg)

![全功能一览](promo/06-features.jpg)

## RC36.5（已撤下）

- **坏点检测修复**：完整归还坏点检测所需的 148 字节并重新安置冲突代码，保留胶片快切优化；离线回归覆盖自动拍摄、坏点检测/更新、写卡失败保留旧表、检测后继续拍摄回放等。
- **DELETE 面板逐行清屏 + 胶片快拨不丢档**：27 个画面逐字节一致，31 次重绘绘制主体指令减少 84.79%（模拟器指令数，不是真机秒数）。
- 含上游 Pro Max 第 143 步与读图/像素处理加速。

## RC24 更新

- **除碳 5219**：81 波段物理光谱 Kodak Vision3 500T 色彩建模，暗调自适应电影红晕（RC23-C2 调整了红晕的局部高反差门控与增益）。
- **HDF 高光柔焦**：机内弱 / 中 / 强三档空间柔光漫散，可叠加所有外置胶片，不必外挂柔光镜。
- **外置胶片生态**：.M9F 胶片文件放 SD 卡 `FILM/` 文件夹，开机自动扫描，免重启切换；含高对比黑白 `04GR2BWH.M9F`（GR2 BW HC），共 8 款。新增 5219C 与 5219N：5219C 的光晕色染更强，适合夜景；5219N 更加泛用。
- **六轮无损提速**：编码与特效热路径连续优化，每轮以输出逐字节一致为验收标准；百分比为指令级模拟对照，实机耗时以具体卡速与场景为准。
- **细节修复**：波轮放大回放色彩修复、菜单分组收纳（拍摄 / 滤镜 / 系统）、福伦达 NOKTON 50/1.5 II MC 大光圈暗角矫正。
- **界面字体更新**：中文 Noto Sans CJK SC/TC Regular、拉丁与数字 Inter v4.1 Regular，均为 SIL OFL 1.1 开源字体，许可证随 Release 包附带（`LICENSE-FONT.txt`）。
- 不动 14-bit 无压缩 DNG 原始采样；关闭特效即回归原厂直出。

## 怎么用

1. 下载 Release 里的 zip，解压。
2. 把 `M9-2_014.UPD` 放 SD 卡根目录，在相机里升级固件。刷机前备份照片、充满电池，刷写过程中不要断电或取卡。
3. 把 `FILM` 文件夹整个拷到 SD 卡根目录，滤镜必须在 `FILM/` 里才生效。
4. 开机后在菜单里选滤镜；加载完成后自动展开列表。

固件 SHA-256：`0e30a96abb03fb726d0e1d11f4be0715c4f81e32ffdf9f850c0aeead5f58d678`

## 外置胶片

- `01GR3NEG.M9F` GR3 Neg
- `02K5207.M9F` Kodak 5207
- `03GRP050.M9F` GR2 Pos 50
- `04GR2BWH.M9F` GR2 BW HC（高对比黑白）
- `05K5219C.M9F` 5219C（光晕色染更强，适合夜景）
- `06K5219N.M9F` 5219N（更加泛用）
- `07KTX400.M9F` Kodak TX400
- `08KUM400.M9F` Kodak UM400

## 致谢

本固件站在前人的肩膀上：

- 地基来自 LiJianle 的开源 M9 Pro Max 固件（github.com/LiJianle/leica-m9），菜单、白平衡、JPEG 与 Profile 联动都源于此，感谢作者把成品开放出来。
- 正片色彩参照理光 GR II 的正片模式，负片参照 GR III / IIIx 的负片路径。
- 镜头矫正参数来自 Adobe 的镜头配置文件（福伦达 NOKTON 50/1.5 II MC）。

## 源码与许可

源码已整理开源（MIT）：`src/film-sd/` 为 SD 滤镜实现与离线测试，`tools/` 为早期色彩工具，`promo/` 为宣发图，构建说明见 `BUILDING.md`，文件清单见 `MANIFEST.md`。上游 Pro Max 许可证保留在 `third-party/LICENSE-upstream-ProMax`，Release 包内另附 `LICENSE-UPSTREAM.txt` 与 `LICENSE-PROFILES.txt`。

Kodak、Ricoh、Leica、GR 为其各自所有者的商标；滤镜名称不代表官方背书。本固件为非官方社区研发，与徕卡官方无关。

刷机有风险，后果自负。
