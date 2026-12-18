# Leica M9 Film Firmware

给徕卡 M9 加上胶片滤镜：GR 正片 40% / 50% / 100%、GR 负片、Kodak 5207、Kodak TX400、Kodak UM400。滤镜文件放在 SD 卡的 FILM 文件夹里，开机自动扫描，菜单里选。


![M9 Film](promo/01-hero.jpg)

![色彩对照](promo/02-color.jpg)

![滤镜菜单](promo/03-menu.jpg)

![管线](promo/04-pipeline.jpg)

## 致谢

本固件站在前人的肩膀上：

- 地基来自 LiJianle 的开源 M9 Pro Max 固件（github.com/LiJianle/leica-m9），菜单、白平衡、JPEG 与 Profile 联动都源于此，感谢作者把成品开放出来。
- 正片色彩参照理光 GR II 的正片模式，负片参照 GR III / IIIx 的负片路径。
- 镜头矫正参数来自 Adobe 的镜头配置文件（福伦达 NOKTON 50/1.5 II MC）。


## 设计路线

1. 不动地基：Pro Max 已经是成品，我们只往里夹滤镜，不重写菜单和图像管线。
2. 滤镜外置：色彩参数做成 .M9F 文件放 SD 卡 FILM 文件夹，固件开机扫描加载。换滤镜不用刷机，增删文件即可，也避开固件代码空间极紧的问题。
3. 同场对照拟合：用 GR 实机同场拍的照片做基准，逐通道拟合曲线与色相，追求与真机一致而不是看起来更好。目前正片约七成像，高光与暖偏还在打磨。
4. 保命优先：串行编码、异常自动回退；刷机前备份照片、充满电池。

## 怎么用

1. 把 M9-2_012.UPD 放 SD 卡根目录，相机里升级固件。
2. 把 FILM 文件夹整个拷到 SD 卡根目录，滤镜必须在 FILM 里才生效。
3. 开机后菜单里选滤镜；加载中显示读取中，加载完自动展开列表。

## 滤镜

- 01GRP040.M9F GR2 Pos 40
- 02GRP050.M9F GR2 Pos 50
- 03GRP100.M9F GR2 Pos 100
- 04GR3NEG.M9F GR3 Neg
- 05K5207.M9F Kodak 5207
- 06KTX400.M9F Kodak TX400
- 07KUM400.M9F Kodak UM400

刷机有风险，后果自负。

## 源码

源码已整理开源（MIT）：`src/film-sd/` 为 SD 滤镜实现与离线测试，`tools/` 为早期色彩工具，`promo/` 为宣发图，构建说明见 `BUILDING.md`，文件清单见 `MANIFEST.md`。上游 Pro Max 许可证保留在 `third-party/LICENSE-upstream-ProMax`。

# Leica M9 Film — source

SD-card film filter support for the Leica M9, built on the Pro Max foundation by LiJianle / ROIKIMI. Filters live in a `FILM/` folder on the SD card; the firmware scans them at boot.

- `src/film-sd/` — SD film implementation and offline tests (v1.0 line)
- `tools/` — early colour reference / fitting tools
- `promo/` — current promo images (7-filter set)
- `third-party/` — upstream licence and credits

## Status and risk

v1.0 firmware is published in the main repository releases. Real-camera verification of v1.0 has not been reported yet; do not treat simulator results as proof. Flashing firmware can brick a camera — full battery, back up photos and the stock firmware first, and proceed at your own risk.

## Credits

- Pro Max foundation: LiJianle (ROIKIMI), MIT — see `third-party/LICENSE-upstream-ProMax`
- GR positive/negative colour reference: Ricoh GR series (reference only)
- Lens parameters: Adobe lens profiles (reference only)

Kodak, Ricoh, Leica and GR are trademarks of their owners; filter names do not imply official endorsement.

## Licence

MIT for the code in this directory. Upstream code remains under its own MIT licence.
