# 在本机生成连续镜头

先在同一台电脑上用 ComfyUI 跑通一镜 Wan 图生视频，确认人物动作、显存和生成时间可接受。镜序提供本地接口，模型、权重与工作流由你在 ComfyUI 中准备。纯导入、剪辑与配音可以跳过本页。

## 首次连接

1. 在 ComfyUI 中导出 **API 格式** 的工作流为 `wan-api.json`。使用本机 8188 端口，输出选 24 fps、MP4，建议 H.264。工作流宽高均须能被 16 整除，例如 832 × 480。横竖屏按项目画幅切换，方形取短边。
2. 在镜序目录打开另一终端，使用安装过项目依赖的 Python。先核对节点，再启动适配器，保持窗口开启。

   ```bash
   python comfy_motion.py --workflow wan-api.json --check
   python comfy_motion.py --workflow wan-api.json
   ```

3. 在「模型设置」的单镜视频选择自部署，地址填 `http://127.0.0.1:18766/video`，模型 ID 填 `wan-local`，令牌留空。只在本机使用，适配器拒绝浏览器跨站调用。
4. 为镜头指定首帧，填入动作和时长，关闭配音驱动，生成后先预览再采用。连拍时把上一镜**剪辑出点前最后一帧**用作下一镜首帧，延续动作方向。转到新场景时换一张首帧。台词在合成时加入。

`--check` 只检查 JSON，无法验证模型或显存。直连的 `LoadImage`、正向 `CLIPTextEncode`、单个 `WanImageToVideo` 或 `WanFirstLastFrameToVideo`，以及 `CreateVideo` 接 `SaveVideo` 可自动识别。启用首尾帧需使用连好两张输入图的工作流，在镜头选择「首尾帧」并提供尾图。

[本机连拍](sequence.md)若同时有单首帧和首尾帧镜头，在启动命令后加 `--tail-workflow wan-both-api.json`，单独指定双帧工作流。复杂双帧工作流可另加 `--tail-map wan-both-map.json`。

## 自动识别失败时

按导出的 JSON 节点编号修改以下示例，保存为 `wan-map.json`。除 `output` 填保存节点编号外，均填“节点编号.输入名”，指向常量输入，保留节点间连线。单首帧删除 `last`。不希望覆盖工作流种子时删除 `seed`，并在镜序留空种子。

```json
{
  "prompt": "6.text",
  "first": "9.image",
  "last": "10.image",
  "frames": "12.length",
  "width": "12.width",
  "height": "12.height",
  "seed": "14.noise_seed",
  "fps": "18.fps",
  "output": "19"
}
```

```bash
python comfy_motion.py --workflow wan-api.json --map wan-map.json --check
python comfy_motion.py --workflow wan-api.json --map wan-map.json
```

## 生成与检查

- 单镜支持 0.25～15 秒。按 24 fps 计算所需帧数，向上补足到 `4n+1` 交给模型。例如 4 秒提交 97 帧，剪辑使用其中 96 帧。避免在同一镜头中安排多场戏。
- 适配器把首帧、可选尾帧与动作提示交给本机 ComfyUI，图片每张上限 20 MiB，支持 JPEG、PNG、WebP。模型不会自动使用角色参考库或做口型同步。只运行本机可信工作流，注意 ComfyUI 会保留输入、输出与历史。
- 生成结果上限 96 MiB。检查实际帧数、尺寸、帧率、时间戳和相邻帧亮度差。严重冻结、近乎静止的片段会退回。亮度变化可能来自灯光或镜头移动，细微表演也可能被误判。请复看人物动作、眼神与接镜，确认后再采用。
- 默认等待 720 秒，可用 `--timeout` 调整至 1～750 秒。超时后先到 ComfyUI 核对任务，适配器不会取消或自动重提。改端口时，`--comfy-port` 指向本机 ComfyUI，`--port` 对应镜序填写的地址。
- `python -m pytest tests/test_comfy_motion.py` 使用模拟队列、内置样片和实际 FFmpeg 验证接口。验证生成质量仍需在接好模型后实拍一镜。

参见[镜序接口](api.md)和 [ComfyUI 本地服务路由](https://docs.comfy.org/development/comfyui-server/comms_routes)。
