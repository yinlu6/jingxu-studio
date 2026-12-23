# 踏星 · 第 01 集《陆隐》

[下载完整 MP4](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01.mp4) · [逐镜审片手册](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01-review.html) · [可编辑工程](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01-project.zip) · [原画、分镜视频和声音](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01-production.zip)

队伍以为尸群冲他们而来。镜头压低到地面，才看清尸群也在逃命。第 1 镜留下疑问，第 2 镜退回前一日，第 19 至 22 镜揭开原因。

![全片 36 镜，按行从左至右排列](preview/storyboard.jpg)

## 先看哪份文件

| 制作阶段 | GitHub 可直接查看 | 配套文件所在位置 |
|---|---|---|
| 剧本和调度 | [改编稿](剧本与分镜.txt) · [36 行分镜表](分镜表.csv) · [逐镜参数](episode.json) | 制作包中的 `pipeline/cuts.tsv` 按镜号记录动作顺序与帧数 |
| 角色与场景 | [改稿意见](cast/prompts.json) · [原画提示词与参考图关系](image-prompts.json) | 制作包中的 `cast/` 为 5 张角色图，`images/` 为 22 张分格原画 |
| 画面和声音 | [渲染与混音代码](pipeline/) · [配音清单](voice/index.json) · [39 条字幕](timed.srt) | 制作包中的 `shots/01.mp4` 至 `36.mp4` 均有声，`voice/` 有 26 段 WAV，`mix/` 保留拟音和总混 |
| 工程还原 | [工程快照](project/project.json) · [每镜媒体记录](project/captions.jsonl) · [文件映射](project/media-map.json) | 工程包中的 `media/` 有视频、首尾帧、代表帧和角色图 |
| 合成与校验 | [导入脚本](import_episode.py) · [下载校验值](SHA256SUMS.txt) · [验证脚本](verify.py) | MP4 已写入中文字幕，另有[独立 SRT](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01.srt) |

## 改一次角色，再看哪些镜头受影响

| 陆隐 · 初稿 | 陆隐 · 采用稿 | 张桐 | 神秘女子 | 小女孩 |
|---|---|---|---|---|
| ![初稿](cast/lu-v1.png) | ![采用稿](cast/lu.png) | ![张桐](cast/zhang.png) | ![女子](cast/woman.png) | ![女孩](cast/girl.png) |

本次给陆隐的修改意见是保留五官、黑发和暗红围巾，眼神更冷，带一点熬夜后的疲态，左前臂旧绷带更明显。打开「资产与状态 → 陆隐 → 角色改稿」可以切换版本。没有图像 API 时可打包意见和补充参考图，在外部生成后导入候选。采用新图会提示复核关联镜头，旧视频仍保留。重画后替换对应分镜，再合成全片。

## 从下载到重新合成

1. 按[仓库首页](../../README.md#本地运行)启动工作台。在另一个终端进入仓库根目录。下载工程包即可编辑，若还要重新渲染原画则改用制作包。两包任选其一，单独解压到 `examples/taxing-01/materials/`，确认里面直接有 `episode.json`。
2. 运行下列命令，按终端返回的项目链接进入工作台。默认源码端口是 18765，运行其他端口时请同步调整。

~~~powershell
.\.venv\Scripts\python.exe -X utf8 examples/taxing-01/import_episode.py --root examples/taxing-01/materials --port 18765
~~~

3. 查看[单镜重制和导出说明](快速导入.md)。验证镜头、时间轴和字幕可运行 `python examples/taxing-01/verify.py`。追加 `--zip 制作包路径` 可比对 91 份媒体及 8 份文本。完整的离线审片手册需下载后用浏览器打开。

## 按镜查素材

下表时间为分秒和毫秒。原画格按每张图从左到右、从上到下编号。声音栏的数字对应制作包 `voice/` 下的 WAV。单独的镜头在 `shots/` 文件夹，保留字卡和音效，最终对白字幕在合成时写入。

| 镜号 | 入点 | 镜名 | 原画及格号 | 配音 | 有声片段 |
|---|---|---|---|---|---|
| 01 | 00:00.000 | [余光](preview/01.jpg) | monsters#1、monsters#2、vine#2 | 01.wav | 01.mp4 |
| 02 | 00:03.917 | 南下的人 | wilderness#1 | 02.wav | 02.mp4 |
| 03 | 00:07.500 | 火后有眼 | charge#1、wilderness#2 | — | 03.mp4 |
| 04 | 00:08.500 | [扑击](preview/04.jpg) | charge#2、charge#3、charge#4、charge#5、charge#6 | 03.wav | 04.mp4 |
| 05 | 00:09.792 | 起跳 | cut#1、cut#2、cut#3、cut#4、cut#5 | — | 05.mp4 |
| 06 | 00:10.750 | 一棍 | clash#1、clash#2、clash#3、clash#4、cut#6、clash#5、clash#6 | — | 06.mp4 |
| 07 | 00:12.250 | 斜刃上的裂纹 | rest#1 | 04.wav | 07.mp4 |
| 08 | 00:14.792 | [尾号三](preview/08.jpg) | wilderness#3、rest#2 | 05.wav | 08.mp4 |
| 09 | 00:18.875 | 一〇三 | lu#1 | 06.wav | 09.mp4 |
| 10 | 00:21.917 | 分食 | eve#1 | 07.wav | 10.mp4 |
| 11 | 00:23.333 | 火圈以外 | eve#2 | — | 11.mp4 |
| 12 | 00:24.542 | [旧报纸](preview/12.jpg) | eve#3、wilderness#4 | 08.wav | 12.mp4 |
| 13 | 00:28.208 | 变异 | wilderness#3 | 09.wav | 13.mp4 |
| 14 | 00:30.833 | 一只烤腿 | camp#1、camp#2、camp#3、rest#3 | 10.wav | 14.mp4 |
| 15 | 00:32.583 | [谢谢](preview/15.jpg) | camp#4、rest#4、camp#5、camp#6 | 11.wav | 15.mp4 |
| 16 | 00:34.167 | 两小时 | eve#4、watch#2、watch#1 | 12.wav | 16.mp4 |
| 17 | 00:37.208 | 金陵方向 | day#1、stride#1、stride#2、stride#3、stride#4、stride#5、stride#6、stride#1、stride#2、stride#3、stride#4、stride#5、stride#6 | 13.wav | 17.mp4 |
| 18 | 00:40.500 | 迎战 | day#2、monsters#1 | 14.wav | 18.mp4 |
| 19 | 00:42.208 | [反常](preview/19.jpg) | day#3、monsters#2 | 15.wav | 19.mp4 |
| 20 | 00:44.333 | 破土 | vine#1、vine#2、vine#3、vine#4、vine#5、vine#6 | — | 20.mp4 |
| 21 | 00:45.875 | 快散开 | day#4、panic#1、panic#2、panic#3、panic#4、panic#5、panic#6 | 16.wav | 21.mp4 |
| 22 | 00:48.208 | 留下的背包 | monsters#4 | — | 22.mp4 |
| 23 | 00:49.833 | 刑圣将至 | rest#2、watch#3 | 17.wav | 23.mp4 |
| 24 | 00:53.750 | [旧伤](preview/24.jpg) | lu2#1、lu2#2 | 18.wav | 24.mp4 |
| 25 | 00:55.583 | 金光 | saint#2、saint#3 | 19.wav | 25.mp4 |
| 26 | 00:59.125 | 十倍 | saint#4、lu2#1 | 20.wav | 26.mp4 |
| 27 | 01:01.875 | 帐篷外 | conflict#1、side#1、conflict#2 | 21.wav | 27.mp4 |
| 28 | 01:05.917 | 睁眼 | blink#1、blink#2、blink#3、blink#4 | — | 28.mp4 |
| 29 | 01:06.917 | [一道风](preview/29.jpg) | rush#1、rush#2、rush#3、rush#4、rush#5、rush#6 | — | 29.mp4 |
| 30 | 01:08.000 | 滚 | conflict#3、blink#5、blink#6 | 22.wav | 30.mp4 |
| 31 | 01:09.250 | 跟你无关 | rush#6、conflict#4 | 23.wav | 31.mp4 |
| 32 | 01:11.958 | 你吵到我了 | blink#4、blink#5、blink#6、conflict#3 | 24.wav | 32.mp4 |
| 33 | 01:13.958 | [脚步声](preview/33.jpg) | finish#1、finish#2 | — | 33.mp4 |
| 34 | 01:16.167 | 十几个对一个 | finish#3、warn#2、warn#3、warn#1、watch#4、warn#5、warn#2、warn#4、warn#3、warn#6、side#2 | 25.wav | 34.mp4 |
| 35 | 01:22.792 | 回答 | blink#3、finish#4 | 26.wav | 35.mp4 |
| 36 | 01:25.042 | [未完](preview/36.jpg) | wilderness#3 | — | 36.mp4 |

## 署名与边界

根据随散飘风小说《踏星》第一章改编。本集开场采用预叙，压缩了进化者分级和野外觅食段落。角色外形和部分对白为本次改编设定。AI 原画按关键姿势切换，运动和光效由 OpenGL 合成，使用 Windows 合成语音和本地拟音，无配乐，口型未逐字同步。

这是制作流程演示。历史快照保留「供本地审片」和「待审」标记，未用本集训练模型。原作权利归相关权利人，本仓库不提供原作转载、改编、商业使用或模型训练授权。
