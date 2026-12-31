# Leica M9 Pro Max RC40

**只推荐 RC40，新装/升级只下 RC40。** RC24 为上一正式版，RC36.5 已于 2026-12-29 因真机反馈撤下，已刷 RC36.5 的用户建议升级 RC40 或回退 RC24。

> **新手注意：不要只下载仓库根目录的固件文件。** 请到 Releases 下载 RC40 的 zip，解压后把固件放 SD 卡根目录，并把 FILM 文件夹整个拷到 SD 卡根目录；只刷固件不拷 FILM，机内没有胶片可选。

给徕卡 M9 的非官方社区固件：在 LiJianle 的 Pro Max 地基上，加入机内「除碳 5219」电影胶片模拟与自适应红晕、三档 HDF 高光柔焦、SD 卡外置 .M9F 胶片生态，以及多轮无损系统加速。

零内置胶片，全部走 SD 卡 FILM/ 外置胶片，共 8 款。

![RC40 核心升级](promo/01_RC40本体_简版主图_核心升级.jpg)

![v1.4 地基与安装须知](promo/02_RC40本体_v14地基与安装须知.jpg)

## RC40 更新（相对 RC24）

- **5219 红条修复**：5219 两款配宽容度优化时 JPG 顶部红色横条已修复（提亮表与红晕场不再共用缓冲）。
- **C 档、自拍档胶片预设修复**：预设按胶片身份+HDF 保存，切换档位胶片滤镜跟随；旧预设记录需重新保存一次，缺片时关闭滤镜。
- **一键判焦**：全图回放按方向下键直达最高放大档，松开 PLAY 返回，放大后可平移、比相邻照片，半按退出。
- **胶片快拨更稳**：DELETE 面板拨回已生效胶片不再重传，抢拍参数不串。
- 含上游 Pro Max 第 143 步、读图/像素处理加速、DELETE 面板逐行清屏、坏点检测完整保留。

> 状态：已通过 85 项离线回归用例（verify.py 分批全过，离线/模拟器口径），**尚未经实机验证**。

## 怎么用

1. 下载 Release 里的 zip，解压。
2. 把 `M9-2_014.UPD`（9,622,596 字节） 放 SD 卡根目录，在相机里升级固件。刷机前备份照片、充满电池，刷写过程中不要断电或取卡。
3. 把 `FILM` 文件夹整个拷到 SD 卡根目录，滤镜必须在 `FILM/` 里才生效。
4. 开机后在菜单里选滤镜；加载完成后自动展开列表。C 档/自拍档预设请重新保存一次。

固件 SHA-256：`36d6bbeedf1ddc82cd6aa0fed11e64e17b094600075ff0171b6afc74b26aad5b`

## 外置胶片

- `01GR3NEG.M9F` GR3 Neg
- `02K5207.M9F` Kodak 5207
- `03GRP050.M9F` GR2 Pos 50
- `04GR2BWH.M9F` GR2 BW HC（高对比黑白）
- `05K5219C.M9F` 5219C（光晕色染更强，适合夜景）
- `06K5219N.M9F` 5219N（更加泛用）
- `07KTX400.M9F` Kodak TX400
- `08KUM400.M9F` Kodak UM400

## 回退

如需回退，到 Releases 下载 RC24 的 zip（`M9-ProMax-v1.3-RC24.zip`，内含 `M9-2_013.UPD`）按同样步骤刷回，FILM 文件夹可保留。

## 致谢

本固件站在前人的肩膀上：

- 地基来自 LiJianle 的开源 M9 Pro Max 固件（github.com/LiJianle/leica-m9），菜单、白平衡、JPEG 与 Profile 联动都源于此，感谢作者把成品开放出来。
- 正片色彩参照理光 GR II 的正片模式，负片参照 GR III / IIIx 的负片路径。
- 镜头矫正参数来自 Adobe 的镜头配置文件（福伦达 NOKTON 50/1.5 II MC）。

## 源码与许可

源码已整理开源（MIT）：`src/film-sd/` 为 SD 滤镜实现与离线测试，`tools/` 为早期色彩工具，`promo/` 为宣发图，构建说明见 `BUILDING.md`，文件清单见 `MANIFEST.md`。上游 Pro Max 许可证保留在 `third-party/LICENSE-upstream-ProMax`，Release 包内另附 `LICENSE-UPSTREAM.txt` 与 `LICENSE-PROFILES.txt`。界面字体为 SIL OFL 开源字体（Noto Sans CJK + Inter），许可证随包附带。

Kodak、Ricoh、Leica、GR 为其各自所有者的商标；滤镜名称不代表官方背书。本固件为非官方社区研发，与徕卡官方无关。

刷机有风险，后果自负。
