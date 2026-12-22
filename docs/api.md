# 镜序自部署接口约定 v1

**目前配置为空。** 这里定义工作台和你将来部署的服务之间的协议。连接地址必须指向能处理下面 JSON 的 POST 路由。供应商原生接口、OpenAI 风格接口、ComfyUI 工作流或 DiffSynth 脚本通常需要一个薄适配层。可让多个任务共用同一 URL，由 operation 分发。

## 调用与信任范围

1. 在模型接口页填入完整的 HTTP(S) 路由与模型 ID，令牌非必填。若使用令牌，先在启动工作台的进程环境设置 JX_ 开头的变量，再在页面填变量名并重启。后端发送 Authorization Bearer 头。不要在模型 ID、地址或变量名里粘贴密钥。
2. 使用本机或自己信任的服务。跨设备建议使用 HTTPS。程序只在手动触发并确认后提交模型任务，无默认外部服务。分镜规划会发送剧本文字。单镜请求含该镜的场景、文字、备注、审核、历史状态与引用信息，其他授权范围请自行核对。
3. 接口返回一次完整 JSON。单次 I/O 超时设置为 900 秒，工作台后台最多并行执行 2 个任务。没有自动重试、异步轮询第三方服务、流式协议或自动下载返回 URL。如 GPU 作业本身异步，请由你的服务端接收并等待结果。关闭网页不取消本机任务。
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
