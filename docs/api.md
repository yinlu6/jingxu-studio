# 镜序模型与本地媒体接口

默认在本机编辑和导出。云端和自部署服务均需主动配置。写请求须从本地工作台发出并带有 `X-Jingxu: 1`。

## 百炼北京直连

在「更多 → 云端设置」启用服务，或在「模型设置」单独选择首帧、配音或视频服务。密钥通过 `python start.py --cloud` 在终端输入，或由启动进程读取 `JX_DASHSCOPE_API_KEY`。服务端只返回是否已读取的标志，不把密钥写进浏览器、项目、任务或配置文件。选择与密钥同地域的服务。可以填写北京业务空间 ID，留空时使用北京公共域名。

`GET /api/home` 的 `cloud` 给出可选模型和地址，`slots` 是实际配置，`keyPresent` 仅表示进程已读到非空值。`POST /api/models` 保存整套配置。保留原有的 `url`、`model`、`env`，增加 `provider`。旧配置缺省为 `custom`，仍走原来的自部署协议。

| 功能 | 服务与输入 | 输出和采用 |
|---|---|---|
| 生成首帧 | `image.provider=qwen_image`，模型 `qwen-image-2.0`。只发送本镜画面描述、景别、全片画风和画幅，不上传参考图或音视频。 | `POST /api/jobs` 提交 `kind=model`、`slot=image`、`pid`、`rev`、`shot`、`expected`、`confirmed: true`。每次返回一张本地 PNG 候选图，采用后可交给万相生成动作视频。 |
| 角色配音 | `speech.provider=qwen`，支持 `qwen-audio-3.1-tts-plus` 与 `qwen-audio-3.1-tts-flash`。向千问发本句台词、音色 ID、表演提示，不附视频或其他剧本。 | `POST /api/voice-preview` 需要 `text`、`voice`、`instructions`、`expected` 和 `confirmed: true`。合成的 PCM 在内存中封为 24 kHz 单声道 WAV，用户采用后才经本地上传和保存流程写入项目。 |
| 动作视频 | `video.provider=wan`，支持 `wan2.6-i2v-flash`。发送首帧、动作、提示词、站位、运镜、风格、生成时长与可选种子。旧视频、角色版本和尾帧不发送。 | `POST /api/jobs` 提交 `kind=model`、`slot=video`、`pid`、`rev`、`shot`、`expected`、`confirmed: true`。服务端提交单镜任务，轮询后下载、解码并生成封面。结果为本地候选，采用前不改镜头。 |
| 本地取帧 | `POST /api/previous-frame` 接收当前镜头的 `pid`、`rev`、`shot`。 | 读取前一镜的入点和镜长，按合成使用的 24 fps 切点提取最后一帧，返回本地图片。上一镜只有静帧或视频过短时拒绝。 |

每次云端请求都要提供用户确认时 `slots` 中对应项的完整副本作为 `expected`，配置过期会收到 409。生成首帧、试听和生成视频均可能产生费用。停止浏览器等待不保证云端任务取消，出现超时请先到百炼核对。

- [千问文生图](https://help.aliyun.com/zh/model-studio/qwen-image-api) 使用同步接口，竖屏、横屏、方形分别请求 720×1280、1280×720、1024×1024，下载上限 20 MB。工作台将含模板的提示词限制在 1300 字以内，云端按 1300 个 token 截断。画面描述里若含台词也会发送，请先检查。此接口仅用于单镜首帧，暂不支持角色改稿或训练。
- 千问单次试听限制为 200 个字符，表演提示最多 100 个字符。项目的 `meta.voiceCast` 按说话人保存音色，`voiceDirection` 为单镜提示。换音色不会重新生成已录声音。
- Wan 使用单镜 720P，按首帧画幅生成。支持 JPG、无透明通道的 PNG 或 WebP，宽高各 240～8000 像素，大小不超过 20 MB。生成秒数取整向上，最短 2 秒，最长 15 秒。采用后保留剪辑镜长。默认无声，有旧视频且没有独立音轨时，服务端会尝试在本机提取原声，供采用时选用。
- 仅当镜头 `wanAudio=true` 且请求含 `confirmAudio: true`，才会把本镜独立音轨转为 WAV 并上传至百炼临时存储，交给 Wan 生成有声视频。这个模式最短生成 3 秒。独立音轨过长需先调整镜长，过短会补静音。临时存储用于单镜试作，不适合大批量生产。采用后，合成使用已选独立音轨，不叠加两遍声音。

参考 [千问语音接口](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-http-api)、[系统音色](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-voice-list)、[万相首帧图生视频](https://help.aliyun.com/zh/model-studio/legacy-image-to-video-api-reference/) 与[临时存储限制](https://help.aliyun.com/zh/model-studio/get-temporary-file-url)。

## 单镜表演与配音时间

`shot.voiceLead` 与 `shot.voiceTail` 分别设置独立配音开口前、说完后的最短留白，单位秒。二者均为可选的有限非负数，缺省为 0，镜长减去两项须至少剩 1 毫秒。使用已带停顿的整镜音频时请保留默认值。合成时以 24 fps 实际剪辑帧数核对可用采样数，非静音配音超长会中止预览和审定。开启云端 Wan 配音驱动时，上传的 WAV 也按前留白延迟。

字幕使用扣除留白后的时间窗，未调整的镜头保留已有分句时间码。`shot.motionPlan` 为可选对象，保存 `kind`、`lead`、`body`、`tail` 与 `join`。动作与节奏由前端写入 `shot.prompt`，后端直接传给生成服务。

## 自部署接口约定 v1

本机已有 Wan 和 ComfyUI 时，可按[本地视频接入说明](comfy-motion.md)启动内置适配器。单镜视频填 `http://127.0.0.1:18766/video` 与 `wan-local`。

下文只适用于 `provider=custom`。连接地址需指向能处理 jingxu/1 JSON 的 POST 路由。可让多个任务共用同一 URL，由 operation 分发。

## 调用与信任范围

1. 在模型设置页填入完整的 HTTP(S) 路由与模型 ID，令牌非必填。若使用令牌，先在启动工作台的进程环境设置 JX_ 开头的变量，再在页面填变量名并重启。后端发送 Authorization Bearer 头。不要在模型 ID、地址或变量名里粘贴密钥。
2. 使用本机或自己信任的服务。跨设备建议使用 HTTPS。程序只在手动触发并确认后提交模型任务，无默认外部服务。分镜规划会发送剧本文字。单镜请求含该镜的场景、文字、备注、审核、历史状态与引用信息，其他授权范围请自行核对。
3. 接口返回一次完整 JSON。单次 I/O 超时设置为 900 秒，工作台后台最多并行执行 2 个任务。自部署接口不自动重试、轮询、接收流式输出或下载返回 URL。如 GPU 作业本身异步，请由你的服务端接收并等待结果。关闭网页不取消本机任务。
4. 每次任务绑定请求时保存的项目版本。在「任务」里检查输出再采用。多镜联合要求组内每镜各有一个输出，整组一起采用。修改生成条件不会自动重算，便于控制费用。

## 请求体

示意结构中尖括号代表待填的值。实际字段会随镜头及任务扩展，适配层请忽略不认识的键。

~~~json
{
  "schema": "jingxu/1",
  "operation": "video",
  "model": "<自部署模型 ID>",
  "ratio": "16:9",
  "style": "<全片风格>",
  "shots": [
    {
      "id": "<保留原镜头 id>",
      "description": "<镜头事件>",
      "prompt": "<生成提示词>",
      "strategy": "图生视频",
      "duration": 4.0,
      "image": "/media/<文件名>.jpg",
      "endImage": "",
      "scene": "<场景>",
      "characters": [],
      "props": [],
      "assets": [],
      "prior": {},
      "before": "",
      "after": "",
      "camera": "",
      "blocking": "",
      "group": "",
      "speaker": "",
      "dialogue": "",
      "seed": ""
    }
  ],
  "files": {"/media/<文件名>.jpg": "<文件原始内容的标准 Base64>"}
}
~~~

files 的键与镜头和锁定资产里的媒体路径一致，路径只是查找键。请在服务端解码对应值，不能假设服务器能访问笔记本目录。Base64 不含 data URL 前缀。请求转码后媒体总量限制约 128 MiB，原媒体宜少于 95 MiB。image 是首帧，endImage 是尾帧，poster 是浏览用的代表帧。部分任务只传路径，不附对应文件。只有 files 出现的媒体才可用。

| operation | 发送范围 | 预期结果 |
|---|---|---|
| plan | 额外的 story 为原文，shots 与 files 为空 | 返回 shots 数组，1 到 1000 项 |
| image | 当前镜头、已锁定参考图、已有首尾帧 | 关键帧 jpg / png / webp |
| video | 当前镜头和图像条件。根据 strategy 决定是否用尾帧 | mp4 / webm |
| motion | 当前镜头，姿态、掩码等按资产 type 和 tags 对应 | mp4 / webm。后端需自己实现条件绑定 |
| joint | group 字符串相同的所有镜头，按当前镜序排列，至少两镜 | 每镜一个 mp4 / webm，若模型输出整段，需要服务端先切分 |
| speech | 单镜记录和说话人、台词，无媒体字节 | wav / mp3 / m4a |
| inspect、repair | 镜头记录、参考和首尾帧、当前视频、外部配音 | 仅返回 suggestion 文本。不会改写审核结论 |
| train | 仅存配置，禁止提交 | 后续另接训练器 |

## 响应体

分镜规划须返回一个含 shots 的对象。每项必填 description。可选 title、camera、blocking、scene、prompt、speaker、dialogue、sourceText、duration、characters、props、before、after、strategy、group。角色和道具用数组，duration 用秒。工作台分配新镜头 ID。应优先引用原文片段填写 sourceText。

~~~json
{"shots":[{"description":"<从原文提取的事件>","sourceText":"<原文片段>","characters":[],"duration":4}]}
~~~

媒体结果保留调用方传来的镜头 ID。每镜只返回一个文件，ext 小写不带点。需要第二个候选时再提交一次。错误返回非 2xx 状态，客户端显示任务失败，不采用部分输出。

~~~json
{"outputs":[{"id":"<传入的镜头 id>","ext":"mp4","base64":"<文件原始内容的标准 Base64>"}]}
~~~

审核与修订可返回带时间码、证据与建议的可读文字。

~~~json
{"suggestion":"<时间码、可见问题、需要保留的内容、建议改动>"}
~~~

## 训练数据与开发

训练 ZIP 中 captions.jsonl 每行一个镜头。image、endImage、poster、video、audio、reference_images 是包内相对路径，缺失为 null 或空列表。references 保留已锁定资产的文字和来源。source_range 是原片时间段，trim 从包内视频开头计秒。recipe.json 存训练意图与分组，sha256.json 用于检查媒体。分镜 SFT 需另行整理原文与人工分镜的输入输出对，偏好训练还需同一条件下明确选择过的正负候选。当前无训练代码、模型文件或对成效的实测。

后端入口为 server.py，镜头结构及规则为 core.py，FFmpeg 和打包为 render.py。前端 JSX 与依赖锁位于 src。运行 npm --prefix src ci 及 npm --prefix src run build 构建浏览器资源。开发时可使用 npm --prefix src run watch 自动重建。模型服务地址在任务入队时确定，配置变化只影响新任务。

## 朗读与原字幕

简洁编辑器调用本机试音和千问试听时，传入的是校对后的朗读文本。自部署语音采用同一处理，在提交单镜任务时附带 `spokenLine`，模型收到的 `shots[0].dialogue` 为读法，`subtitle` 为原台词。未提供读法的旧请求保持原样。项目内的字幕、台词和已有音轨不会被替换。
