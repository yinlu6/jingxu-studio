## 2026 年竞赛与制作案例核查

核查日期为 2026 年 12 月 22 日。名次采用主办方口径，实验数字采用各论文原表。以下研究没有在本机复跑，工程建议也没有计入竞赛成绩。

### 先分镜、画参考图、逐镜生成、最后剪辑，真的有人这样做吗？

有。CVPR 2026 的 CVEU 工作坊论文记录了一部约 4 分半钟的委托短片《The Meeting》。创作者把叙事拆成约 30 个视觉单元，分别制作多视角角色图与空场景，合成关键帧，用可灵逐镜生成约 5 秒的片段，再送入剪映。作者在这个项目里试过多帧过渡，发现不同风格的角色容易混淆，最终采用单帧驱动。这里的视觉单元数量和单次生成时长来自不同制作步骤，不能直接相乘推算成片时长。[原文第 3.3 节、第 4.4 节及结论](https://openaccess.thecvf.com/content/CVPR2026W/CVEU/papers/Hou_Visual_Composition_Generation_of_Multi-Source_Heterogeneous_Concepts--A_Practical_Study_Based_CVPRW_2026_paper.pdf)

最有用的经验是三次返工。分镜生成器把多个独立画面塞进一镜，作者拆开动作并补特写。生成街景时楼房会跟车一起移动，反复改提示词效果有限。剪辑时发现缺少衔接素材，团队又补了街景和光影细节，叠化仍遮不住角色外形的跳变。这是一个真实案例，无法据此估算行业采用比例。

### 同一赛道前三名如何解决连续动作中的人物漂移

[ACM Multimedia 2026 IPVG 主办方榜单、数据与评审说明](https://hidream-ai.github.io/ipvg-challenge-2026.github.io/)显示，两条赛道各有 200 个测试样本。赛道一考查人脸身份保持，MIPL_Video 和 USTC-CMI 同为 2.5，并列第一。赛道二考查给定身份参考和时间段后能否按序完成动作，训练资料为 ReactID-Data，测试输入包含参考图、类别、全局描述，以及带起止秒数的动作描述。最终分综合客观指标与人工判断，**越低越好**。

| 赛道二名次 | 团队与官方分数 | 公开方法 | 对应的制作问题 |
|---|---|---|---|
| 1 | USTC-CMI · 1.25 | [Chronos §3–4](https://arxiv.org/html/2611.05893v1) 提取稳定身份特征，按动作阶段设关键帧，用 Wan 图生视频或首尾帧生成，再按多项指标筛选。关键指标过低，转人工复核。[项目代码](https://github.com/wenc-k/Chronos) | 动作、身份、画质各有得失时，按硬性要求淘汰错误候选，再比较其余版本。 |
| 2 | WislabGDUT · 1.8125 | [KeyID §3–4](https://arxiv.org/html/2608.16154v1) 先生成运动草稿，再选少量关键帧修正身份并插帧。作者在 5 秒、81 帧的草稿中选 5 帧，输出 121 帧。[项目代码](https://github.com/WISLab-GDUT/KeyID) | 动作已经自然、只有人物走样时，可保留原草稿做局部修正实验。动漫人脸上的效果需单测。 |
| 3 | USTC-AC · 2.9375 | [Keyframe-Anchored Identity Preservation §3–4](https://arxiv.org/html/2607.17985v1) 把动作改写为完成时的可见状态，同时参考原始身份图和上一关键帧，再生成中间动作。 | 道具交接应先规定交付后的持有人，再验证中间是否真实接触、松手。 |

**为什么要单独验收动作？** [Chronos 表 3](https://arxiv.org/html/2611.05893v1#S4.T3) 在前 100 条样本上的消融显示，赛道二基线到完整方案的内部总分从 0.5803 升到 0.6530，主体分从 0.4576 升到 0.6085，分段文本对齐却从 0.5504 变为 0.5496。后者只衡量图文匹配，细小差距也没有显著性结论。综合分上升不足以证明每次交接都完成。论文内部总分越高越好，和官方榜分方向相反。

**复用限制。** Chronos 的提示词和关键帧处理使用 GPT 系列服务。其[合并脚本](https://github.com/wenc-k/Chronos/blob/main/inference/wan_flf2v/merge_segments.py#L67-L77)明确保留相邻片段的两个端点，并用 FFmpeg 的 `-an` 去掉音频。短剧移植时要另外检查边界重复帧、语音与音效。赛道二没有验证长篇跨场景的剧情记忆或中文对白质量。

### 多镜头联合生成的适用范围

[AAAI 2026 CVM 工作坊主赛道结果](https://sites.google.com/view/aaai26-cvm/award-results)列出大连理工大学、快手可灵与香港中文大学联合团队获第一，华南理工大学获第二，复旦大学与腾讯获第三。[MultiShotMaster 作者仓库](https://github.com/KlingAIResearch/MultiShotMaster)确认获奖关联。论文预印本首发于 2025 年 12 月，获奖、开放训练实现和 CVPR 发表均在 2026 年。

- **奖项边界。** [官方规则](https://sites.google.com/view/aaai26-cvm/competition)给物理和语义、运镜衔接、跨镜元素一致性各 100 分，另设昇腾平台复现加分 150 分。获奖页没有各队分项明细，无法断言冠军在每个画质子项都排第一，也没有依据认定哪个团队拿到了加分。
- **论文实测。** [CVPR 2026 论文 §4 和表 1](https://openaccess.thecvf.com/content/CVPR2026/papers/Wang_MultiShotMaster_A_Controllable_Multi-Shot_Video_Generation_Framework_CVPR_2026_paper.pdf)使用 100 条多镜头提示做文本生成测试，另构建 90 个参考注入案例。无参考组中，MultiShotMaster、EchoShot、CineTrans 的切镜偏差分别为 1.72、3.54、5.27 帧。指标用 TransNet V2 定位切镜点。作者同时展示了摄影机和人物一起移动、位置匹配但运动错误的失败案例。
- **源码边界。** [推理脚本](https://github.com/KlingAIResearch/MultiShotMaster/blob/main/infer_multishot.py#L43-L78)把全局描述与每镜描述组合，按 `shot_groups` 分配帧数，联合生成后裁掉补帧，默认以 15 fps 写出。这条公开入口走文生视频，不能据此宣称论文的全部多参考控制都已接通。仓库注明训练设定最多 5 镜、308 帧。[1.3B 训练脚本](https://github.com/KlingAIResearch/MultiShotMaster/blob/main/train_1.3B_single_node.sh)与 [14B 示例](https://github.com/KlingAIResearch/MultiShotMaster/blob/main/train_14B_single_node.sh)均存在，后者默认配置 8 个 GPU 进程，作者说明更长序列还需自行实现序列并行。

用于系统设计时，建议按连续性强的相邻镜头分组，保留每镜帧数、镜头组 ID、生成时输入和每次候选。若后端只返回整组视频，单镜修改可能触发整组重算。先向使用者显示影响范围，再决定是否重算。

### Kaggle 前排方案能借用哪一段

2026 年 1 月 31 日的 [2026-shinnnen-prompt](https://www.kaggle.com/competitions/2026-shinnnen-prompt) 是邀请制社区赛。依据[出题人复盘](https://zenn.dev/ryushi496/articles/4df4f2412cfdd9)及其[终榜截图](https://static.zenn.studio/user-upload/10fd7d04efdb-20260202.png)，训练集 30 条、测试集 70 条，要求从 Wan 2.2 视频反推英文提示词，按向量平均余弦相似度计分，越高越好。前三名依次为 kami 0.77830、キノコカレー 0.77742、penguin46 0.77677。

[冠军解法入口](https://www.kaggle.com/competitions/2026-shinnnen-prompt/writeups/1st-place-solution)的正文在本次访问中未能直接读取。出题人记录，kami 只取视频中间一帧，使用 Qwen3-VL 4B 和 8B、五条例子及多种提示模板，将六种设置产生的文本向量平均后归一化。第二名队伍中有成员每秒取一帧。可用来比较静态描述的预标注方式，尤其适合场景、道具和构图。单张中间帧无法核实一段连续动作的先后与结局，向量分数也不能直接换成视频合格率。

截至核查日，在可公开检索的 Kaggle 赛题、终榜和解法中，未找到同时覆盖小说改编、跨镜头视频生成、对白合成与成片验收的 2026 年竞赛。这里给出的是可核查的相邻任务，不能据此排出整套漫剧系统的世界名次。

### 补齐纯视频竞赛没有测的对白问题

[MAVIN 2026 原文 §3、§5 及局限](https://arxiv.org/html/2606.29473v1)给出另一条实测路线。作者把剧本拆成全局故事、逐镜事件和角色三层，给对白标起止时间，将角色外观与声音绑定。在自建 1,000 例、不给角色参考的对比中，切镜准确度 STA 为 0.9897，语音时间对齐 TAMS 为 0.8104。两项指标定义不同，均不能解读为“说话人正确率”。作者报告模型最多生成 15 秒、最多 3 个定制角色，仍需多轮提示与人工后期。

工程上可以独立记录每句的说话人、音频起止、是否画外音、是否跨镜，以及台词内容。验收时分别核对“谁说、说什么、什么时候说、谁的嘴在动”。这样，在反应镜头中听见上一位说话者的声音时，能分清有意保留的跨镜对白和真正的错配。
