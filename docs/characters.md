# 角色改稿

Wan 直接使用当前首帧。在「角色素材」点击「用作首帧」可以选取一张已经定稿的构图。锁定参考图不会自动把角色合成到首帧中。

在「角色素材」点角色照片或「角色改稿」。页面左侧列出各版及当前采用图，点缩略图对比，点大图查看原尺寸。右侧改稿单可以编辑角色提示词、修改意见、新图来源，并上传一张补充参考。草稿保存在本项目的本机历史记录里。

## 没有图像接口时

1. 在版本列表中挑选旧稿，点「用此版改稿」。检查右侧底图编号及提示词，写明哪些部位必须保留、哪些需要修改。
2. 点「打包改稿单」，等任务结束，再点「下载 ZIP」。下载链接标明本次项目修订号。修改后请重新打包。
3. 解压后把 base 底图、可选的 reference 补充图和 prompt.txt 交给绘图工具。character.json 记录角色、版本、来源和图片对应关系。original 是初稿，active 是已采用的造型，相同图像只打包一次。打包操作全在本机完成，不会自动发往聊天或其他服务。
4. 将返回的 PNG、JPG 或 WebP 通过「导入候选图」加入列表。导入前核对改稿单内容，系统按当时的底图、提示词、反馈及来源记录候选。候选还不会替换在用图。
5. 对照两张图后，在候选下点「采用」。选择较早的版本可点「恢复」。两种操作都需确认，采用后清空本次改稿单，版本记录保留。
6. 对关联镜头逐个复核。引用该资产或角色列表包含同名角色的镜头会转为待审，清除身份、服装检查与已核准离镜状态，取消训练勾选。可点击镜号进入审片。已有视频、首尾帧、历史候选均不改写。若需在视频中使用新造型，请重新制作并替换相应镜头。

## 接入自部署图像服务

在「模型设置 → 高级设置」配置关键帧接口。改稿页点击「生成候选图」，确认实际目标地址、模型名和发送内容后才会发出请求。已排队的请求绑定提交时的项目修订和服务配置。任务完成后，在改稿页点「加入版本对比」，及时存入项目。任务列表只显示当前项目的最近 80 项。

沿用 [图像协议](api.md) 的 image 操作。每次发送一个临时镜头，id 为角色资产 ID，image 指向底图，assets 至多含一张补充图，files 包含对应的本地图片编码。prompt 含角色名、提示词和修改意见。项目只附带风格和画幅，不会附带完整剧本、旧视频和其他候选图。服务应按同一个 ID 返回一张图像。结果需要人工选择，旧项目不会自动采用。

## 两版导入示例

本地样片可以在素材上传时按真实来源提供两幅已生成的图片。下面的 v1 和 v2 分别对应旧稿和当前采用图。路径用 /api/upload 返回的 url。版本数组、active 和 base 按零起始编号存储，界面从 v1 开始计数。

~~~python
from core import uid

def imported_character(name, first_url, current_url, first_prompt, current_prompt, feedback, credit):
    original = dict(image=first_url, prompt=first_prompt, source="初稿", credit=credit)
    final = dict(
        image=current_url, prompt=current_prompt, source="导入改稿", base=0,
        feedback=feedback, credit=credit,
    )
    return dict(
        id=uid(), type="角色", name=name, tags=name, credit=credit, origin="",
        image=current_url, prompt=current_prompt, active=1, versions=[original, final],
    )
~~~

将返回的对象追加到项目的 assets，关联镜头的 refs 中保存角色的 id。使用原有 /api/save 连同当前 rev 提交。只有一张图的旧项目继续兼容，没有历史版本时系统从原图开始记为 v1。
