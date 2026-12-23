# 镜序 Jingxu Studio

**面向多镜头短剧的本地制作与审片工作台** · React 19 / FastAPI / SQLite / FFmpeg

## 从一个镜头开始

**剧本拆解 → 分镜画面 → 角色配音 → 动作视频 → 剪辑合成**。网页新建项目默认竖屏 9:16。旧工程可直接打开，建议先从片名菜单复制一份再试做。

- **只用本机**　[安装并启动](#本地运行)后可以直接导入图片、视频和配音，Windows 系统声音可试读。导出不会让静态画面自动产生动作。
- **试做一镜**　安装后用下方命令启动，按终端提示输入阿里云百炼北京 API Key，或预先设置环境变量 `JX_DASHSCOPE_API_KEY`。网页打开 [本地工作台](http://127.0.0.1:18765/)，在「模型设置」选择千问 3.1 和 Wan 2.6 Flash，保存。云端请求需确认，可能计费。无需自行部署推理服务器。

~~~powershell
# Windows PowerShell
.\.venv\Scripts\python.exe server.py --cloud
~~~

~~~bash
# macOS / Linux
.venv/bin/python server.py --cloud
~~~

在「分镜画面」上传首帧，在「角色配音」选音色、语气，试听后采用。进入「动作视频」描述一个完整动作，按需勾选配音驱动。点「用 Wan 生成视频」，从「任务」预览并采用，再导出 MP4。相邻动作可用上一镜实际末帧接续。详见[逐镜示范和声音处理](docs/guide.md)及[发送内容和限制](docs/api.md)。

## 《踏星》第一集 · 陆隐

**[下载完整 MP4](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01.mp4) · [逐镜审片手册](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01-review.html) · [可编辑工程](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01-project.zip) · [原画、分镜视频和声音](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01-production.zip)**

[![《陆隐》成片截图，点击下载成片](examples/taxing-01/preview/filmstrip.jpg)](https://github.com/yinlu6/jingxu-studio/releases/download/v0.2.0/taxing-01.mp4)

87.42 秒，36 个镜头，竖屏 720 × 1280，24 fps。点击[制作档案](examples/taxing-01/)查看剧本、分镜、同一角色的两版设计和按镜头对齐的配音与字幕。要修改这一集，按[导入说明](examples/taxing-01/快速导入.md)恢复工程。

上面的下载文件保留原版画面和配音，本次代码升级不会改写已发布的影片。本集根据随散飘风小说《踏星》第一章改编。剧本和原画在工作台外用生成模型制作，动态漫采用分格动作、OpenGL 特效和 Windows 中文配音。镜序负责素材管理、改稿、审片与最终合成。仓库没有捆绑生成模型或小说原文。

[上手指南](docs/guide.md) · [技术设计](docs/design.md) · [接口协议](docs/api.md) · [测试用例](tests/) · [样例来源](sample/CREDITS.md)

## 可以直接试什么

- **长文本导入**　在浏览器中分块读取 TXT 或 Markdown，按章节编号或标题检索。支持 UTF-8、GB18030 和两种字节序的 UTF-16。只把选中的章节或片段载入项目。
- **编辑与连续性审核**　按句或按行拆剧本，关联角色、场景、首尾帧、台词与参考图。按镜头顺序读取已核准的状态，提示相隔多镜的道具和人物状态冲突。
- **[角色改稿](docs/characters.md)**　给原始角色图建立多个候选，记录底图、提示词、修改要求及补充参考。可以离线打包改稿单，导入新图后对照、采用或恢复。采用时会把关联镜头标为待复核。
- **保留候选与版本**　新视频作为任务结果返回，手动采用后保留旧版。用项目版本号检测过期写入，历史恢复会生成一条新记录。
- **配音、字幕与放映**　可导入配音、使用 Windows 试音或用千问逐句调语气。可选响度均衡和配乐自动避让。FFmpeg 输出 MP4、署名文件及有对白时的 SRT。动态漫对白可以直接写入画面。合成完成后点击「播放全片」，按镜头跳转并返回编辑。
- **数据整理**　按授权和审核记录选择样本，导出 JSONL、引用媒体、训练配方和 SHA-256 清单。演示包与训练包分开。
- **接入自部署服务**　除百炼直连外，8 类任务可共用一个 HTTP 协议。仓库包含离线模拟接口测试。默认不开启任何云端服务，模型训练仅预留配置。

首轮体验无需 GPU 和模型服务。内置视频是开放电影的实际剪辑，中文观察描述由 AI 根据原片补写，尚未人工复核。自动检查只比较结构化字段和素材信息，具体画面由人工审片。

## 本地运行

已在 Windows x64、Python 3.12、Node.js 24 上验证。以下命令从源码构建前端并启动后端。FFmpeg 由 imageio-ffmpeg 提供。依赖安装完成后，基础编辑和导出均可在本机运行。

~~~powershell
git clone https://github.com/yinlu6/jingxu-studio.git
cd jingxu-studio
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix src ci
npm.cmd --prefix src run build
.\.venv\Scripts\python.exe server.py
~~~

在 macOS 或 Linux 上，进入克隆后的项目目录再执行以下命令。需要可用的 FFmpeg 和 H.264 编码器，写入中文字幕还需 libass 与中文字体。

~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix src ci
npm --prefix src run build
.venv/bin/python server.py
~~~

浏览器打开 [127.0.0.1:18765](http://127.0.0.1:18765/)。如果桌面版正在运行，先关闭它，或在当前终端设置环境变量 `JX_PORT` 指定另一个端口。修改 JSX 时可在另一终端运行 `npm --prefix src run watch`。

Windows 本机重配依赖 Windows PowerShell、系统中文语音和本地脚本运行权限。没有相应语音包时，可在「剪辑合成」直接导入音频。需要将对白写入视频时，在该页将「字幕模式」选为「动态漫对白」，再打开「导出」确认字幕选项。

## 用一个镜头验证设计

第 5 镜，苹果还挂在树上。第 6、7 镜，画面转向别处。第 8 镜，苹果落下，角色捡起它。镜序把这个过程拆成可以单独编辑、复核和回滚的镜头，跟踪道具最后一次被确认的位置。

| 05 · 树上俯看 | 06 · 从花间抬头 | 07 · 蝴蝶飞过 | 08 · 落下的苹果 |
|---|---|---|---|
| ![树上俯看](sample/05.jpg) | ![从花间抬头](sample/06.jpg) | ![蝴蝶飞过](sample/07.jpg) | ![落下的苹果](sample/08.jpg) |

以上画面截自 [Big Buck Bunny](sample/CREDITS.md)，(c) copyright 2008, Blender Foundation / www.bigbuckbunny.org · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

1. 在顶部项目菜单复制《Big Buck Bunny》，打开第 5 镜。在「审片检查」复看并逐项审核，将核准的离镜状态填为 `苹果.位置=树上`，通过后保存。
2. 在第 8 镜的「连续性」中把入镜要求暂时改成 `苹果.位置=地面`，查看规则冲突。即使中间两镜没有苹果，仍会保留第 5 镜的确认值。
3. 把入镜要求还原为 `苹果.位置=树上`，把离镜目标写成 `苹果.位置=大兔子手中`。人工复看下落和捡取的全过程，再决定是否核准。
4. 选择「导出 → 合成预览 MP4」，在「任务」查看约 33.67 秒、808 帧的有声片段。点「播放全片」，选择第 8 镜并跳回分镜画面。审定版会另行要求所有镜头通过审核且视频足长。

## 验证与边界

在项目根目录激活虚拟环境后执行以下命令。测试使用临时数据库和模拟 HTTP 传输，不会发送真实模型请求。在 PowerShell 中也可以直接将下方的 `python` 换成 `.\.venv\Scripts\python.exe`。

~~~bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest -q
node --test tests/chapters.test.mjs
~~~

Windows 本机语音和微软雅黑字幕测试需要对应系统环境。百炼测试采用模拟响应，实际听感、人物动作和口型需要用已授权的素材试生成后判断。

| 关注点 | 可复查的证据 |
|---|---|
| 音色与情绪、试听隐私 | [配音协议测试](tests/test_speech.py)覆盖模型、音色匹配和流式数据处理 |
| 视频动作和音画接续 | [Wan 测试](tests/test_wan.py)覆盖任务和文件传输，[本地 API 测试](tests/test_native.py)覆盖授权、提取原声和剪辑末帧 |
| 混音和截断 | [FFmpeg 混音测试](tests/test_mix.py)测量响度、配乐避让和实际视频帧数 |
| 小说章节跨分块边界、编码异常 | [文本导入测试](tests/chapters.test.mjs)覆盖章节搜索、中文编码、取消读取及超长文本 |
| 角色改稿后沿用旧审核结论 | [角色版本测试](tests/test_character_versions.py)验证候选、采用、回退及关联镜头状态 |
| 调整台词后字幕错位 | [字幕测试](tests/test_subtitle_burn.py)检验未改台词的时间码、中文字体、文字大小和安全边距 |
| 两个编辑器同时保存旧版本 | [并发保存与恢复](tests/test_workflow.py)验证一次成功、一次 HTTP 409，历史记录可读 |
| 模型地址被改或联合输出缺镜 | [协议与异常测试](tests/test_adapters.py)检查目标地址、8 种请求和失败清理 |
| 导出视频时长漂移、残缺数据包 | [真实 FFmpeg 合成及归档测试](tests/test_exports.py)检查帧数、音轨、32 份媒体校验值与失败回滚 |

本地单人版仅监听回环地址。项目、上传文件、导出结果和连接配置位于 `data/`，已排除在 Git 之外。请勿直接将服务暴露到公网。线程池中的作业在服务中断后需要重新提交。

## 研究记录

[制作流程与问题拆解](docs/research.md) · [竞赛方案核查](docs/competitions.md) · [论文和商业平台证据](docs/review.md)

这些资料记录设计依据。论文中的画质、身份一致性和成本数据属于各自实验，项目没有复现论文训练过程或宣称同等生成质量。样例影片、第三方依赖与本项目代码的授权范围相互独立。
