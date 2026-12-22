# 镜序 Jingxu Studio

**面向多镜头短剧的本地制作与审片工作台** · React 19 / FastAPI / SQLite / FFmpeg

第 5 镜，苹果还挂在树上。第 6、7 镜，画面转向别处。第 8 镜，苹果落下，角色捡起它。镜序把这个过程拆成可以单独编辑、复核和回滚的镜头，跟踪道具最后一次被确认的位置。

| 05 · 树上俯看 | 06 · 从花间抬头 | 07 · 蝴蝶飞过 | 08 · 落下的苹果 |
|---|---|---|---|
| ![树上俯看](sample/05.jpg) | ![从花间抬头](sample/06.jpg) | ![蝴蝶飞过](sample/07.jpg) | ![落下的苹果](sample/08.jpg) |

以上画面截自 [Big Buck Bunny](sample/CREDITS.md)，(c) copyright 2008, Blender Foundation / www.bigbuckbunny.org · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

[上手指南](docs/guide.md) · [技术设计](docs/design.md) · [接口协议](docs/api.md) · [测试用例](tests/) · [样例来源](sample/CREDITS.md)

## 可以直接试什么

- **编辑与连续性审核**　按句或按行拆剧本，关联角色、场景、首尾帧、台词与参考图。按镜头顺序读取已核准的状态，提示相隔多镜的道具和人物状态冲突。
- **保留候选与版本**　新视频作为任务结果返回，手动采用后保留旧版。用项目版本号检测过期写入，历史恢复会生成一条新记录。
- **剪辑与交付**　编辑入点、镜长、配音和背景乐。FFmpeg 统一本地素材的画幅、帧率与声轨，输出 MP4、署名文件及有对白时的 SRT。
- **数据整理**　按授权和审核记录选择样本，导出 JSONL、引用媒体、训练配方和 SHA-256 清单。演示包与训练包分开。
- **接入自部署服务**　8 类任务共用一个 HTTP 协议。仓库包含离线模拟接口测试。模型地址、密钥及权重全部留空，模型训练仅预留配置。

首轮体验无需 GPU 和模型服务。内置视频是开放电影的实际剪辑，中文观察描述由 AI 根据原片补写，尚未人工复核。自动检查只比较结构化字段和素材信息，具体画面由人工审片。

## 本地运行

已在 Windows x64、Python 3.12、Node.js 24 上验证。推荐在虚拟环境安装依赖。FFmpeg 由 imageio-ffmpeg 提供。

~~~powershell
git clone https://github.com/yinlu6/jingxu-studio.git
cd jingxu-studio
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix src ci
npm.cmd --prefix src run build
.\.venv\Scripts\python.exe server.py
~~~

macOS 或 Linux 可用下列等价命令。需要平台支持的 FFmpeg 和 H.264 编码器。

~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix src ci
npm --prefix src run build
.venv/bin/python server.py
~~~

浏览器打开 [127.0.0.1:18765](http://127.0.0.1:18765/)。如果桌面版正在运行，先关闭它，或在当前终端设置环境变量 `JX_PORT` 指定另一个端口。修改 JSX 时可在另一终端运行 `npm --prefix src run watch`。

## 用一个镜头验证设计

1. 在顶部项目菜单复制《Big Buck Bunny》，打开第 5 镜。在「审片与修订」复看并逐项审核，将核准的离镜状态填为 `苹果.位置=树上`，通过后保存。
2. 在第 8 镜的「连续性」中把入镜要求暂时改成 `苹果.位置=地面`，查看规则冲突。即使中间两镜没有苹果，仍会保留第 5 镜的确认值。
3. 把入镜要求还原为 `苹果.位置=树上`，把离镜目标写成 `苹果.位置=大兔子手中`。人工复看下落和捡取的全过程，再决定是否核准。
4. 选择「导出 → 合成预览 MP4」，在「任务」查看约 33.67 秒、808 帧的有声片段。审定版会另行要求所有镜头通过审核且视频足长。

## 验证与边界

在虚拟环境中执行以下命令。测试使用临时数据库和模拟 HTTP 传输，不会发送真实模型请求。

~~~bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest -q
~~~

| 关注点 | 可复查的证据 |
|---|---|
| 两个编辑器同时保存旧版本 | [并发保存与恢复](tests/test_workflow.py)验证一次成功、一次 HTTP 409，历史记录可读 |
| 模型地址被改或联合输出缺镜 | [协议与异常测试](tests/test_adapters.py)检查目标地址、8 种请求和失败清理 |
| 导出视频时长漂移、残缺数据包 | [真实 FFmpeg 合成及归档测试](tests/test_exports.py)检查帧数、音轨、32 份媒体校验值与失败回滚 |

本地单人版仅监听回环地址。项目、上传文件、导出结果和连接配置位于 `data/`，已排除在 Git 之外。请勿直接将服务暴露到公网。线程池中的作业在服务中断后需要重新提交。

## 研究记录

[制作流程与问题拆解](docs/research.md) · [竞赛方案核查](docs/competitions.md) · [论文和商业平台证据](docs/review.md)

这些资料记录设计依据。论文中的画质、身份一致性和成本数据属于各自实验，项目没有复现论文训练过程或宣称同等生成质量。样例影片、第三方依赖与本项目代码的授权范围相互独立。
