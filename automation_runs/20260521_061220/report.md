# 2026-05-21

## 运行概览

本次分析覆盖了6篇论文，主要围绕视觉-语言-动作模型（VLA）在机器人操作与自动驾驶中的基准测试、多尺度交互、模型构建及鲁棒性等研究方向，输出内容由AI自动生成。

## 论文清单

- [VLA-REPLICA: A Low-Cost, Reproducible Benchmark for Real-World Evaluation of Vision-Language-Action Models](https://arxiv.org/abs/2605.20774v1)
- [PointACT: Vision-Language-Action Models with Multi-Scale Point-Action Interaction](https://arxiv.org/abs/2605.21414v1)
- [VLANeXt: Recipes for Building Strong VLA Models](https://arxiv.org/abs/2602.18532v2)
- [Grounding Driving VLA via Inverse Kinematics](https://arxiv.org/abs/2605.21061v1)
- [GaussianDream: A Feed-Forward 3D Gaussian World Model for Robotic Manipulation](https://arxiv.org/abs/2605.20752v1)
- [Lost in Fog: Sensor Perturbations Expose Reasoning Fragility in Driving VLAs](https://arxiv.org/abs/2605.21446v1)

## 逐篇分析

### 2026-05-21

#### 1. VLA-REPLICA: A Low-Cost, Reproducible Benchmark for Real-World Evaluation of Vision-Language-Action Models

arXiv:2605.20774v1 Announce Type: new Abstract: Vision-Language-Action (VLA) models have shown strong promise for general-purpose robotic manipulation, but their real-world evaluation remains limited by a lack of accessible, reproducible, and consistent benchmarks. Simulation benchmarks fail to capture real-world complexity, while existing real-world benchmarks often require expensive hardware, centralized evaluation, or are limited in task diversity. We introduce VLA-REPLICA, a low-cost, easily reproducible real-world benchmark for evaluating VLA models. Built from off-the-shelf components, our system can be quickly assembled and replicated across laboratories, providing a consistent environment for policy evaluation anywhere in the world. VLA-REPLICA includes a diverse suite of manipulation tasks and a small-scale demonstration dataset for target-domain adaptation, with real-world evaluation protocols for both in-distribution and out-of-distribution settings. Experiments with imitation learning and state-of-the-art VLA models reveal model strengths and limitations, while consistent results across independently constructed setups demonstrate the reproducibility of our benchmark.


#### 2. PointACT: Vision-Language-Action Models with Multi-Scale Point-Action Interaction

arXiv:2605.21414v1 Announce Type: new Abstract: Vision-Language-Action (VLA) models have shown strong potential for general-purpose robotic manipulation by leveraging large pretrained vision-language backbones. However, most existing VLAs rely primarily on 2D visual representations, which limit their ability to reason about fine-grained geometry and spatial grounding - capabilities that are essential for precise and robust manipulation in 3D environments. In this paper, we propose PointACT, a dual-system 3D-aware VLA policy that integrates hierarchical 3D point cloud representations directly into the action decoding process. PointACT employs a multi-scale point-action interaction mechanism with efficient bottleneck window self-attention, enabling evolving action tokens to densely attend to both local geometric detail and global scene structure. We evaluate PointACT on the LIBERO and RLBench benchmarks and systematically compare it against monolithic and dual-system VLA baselines, including variants augmented with point cloud inputs. PointACT achieves consistent improvements across both benchmarks, increasing success rates by 10% on the challenging RLBench-10Tasks suite over state-of-the-art pretrained VLAs, with even larger gains when the vision-language backbone is frozen and the action expert is trained from scratch. Extensive ablation studies demonstrate that tightly coupling hierarchical 3D geometry with pretrained 2D semantic representations is critical for robust and spatially grounded robot control. Our results also highlight the promise of pretrained 3D representations for 3D-aware VLA policies.


#### 3. VLANeXt: Recipes for Building Strong VLA Models

本文系统性地重新审视了视觉-语言-动作模型（VLA）的设计空间，旨在解决当前该领域因训练协议和评估设置不一致而导致的碎片化问题。通过在一个统一的框架和评估协议下，从基础组件、感知要素和动作建模三个维度进行超过500次实验，作者提炼出12项关键发现，并据此构建了一个简单而有效的模型VLANeXt。该模型在LIBERO和LIBERO-plus基准测试上取得了领先性能，并在真实世界实验中展现了强大的泛化能力。

##### 研究动机

当前VLA领域的研究虽然活跃，但呈现出碎片化和探索性的状态。不同研究团队提出的模型在训练协议和评估设置上存在不一致，使得难以辨别哪些设计选择真正对性能提升至关重要。为了给这一快速发展的领域带来结构性，本文旨在通过一个统一的框架和评估设置，系统地重新审视VLA的设计空间，从而识别出构建强大VLA模型的关键设计原则。

##### 核心贡献

- 提出了一个统一的VLA设计空间探索框架，并在统一的评估协议下进行了超过500次实验。
- 从基础组件、感知要素和动作建模三个维度，提炼出12项构建强大VLA模型的关键发现（Recipe）。
- 基于这些发现，构建了简单高效的VLANeXt模型，在LIBERO和LIBERO-plus基准上超越了现有方法。
- 发布了统一且易于使用的代码库，以促进VLA研究的可复现性和进一步发展。

##### 方法概述

本文从一个类似于RT-2的简单VLA基线模型出发，沿着三个维度系统地探索设计空间：1）基础组件，包括策略模块设计、动作分块、动作学习目标、VLM骨干网络容量以及VLM-策略连接方式；2）感知要素，包括时间观测历史、相机视角范围以及本体感觉的注入方式；3）动作建模视角，包括世界建模和时序预测视角。通过逐步消融实验，最终形成了VLANeXt模型。

##### 关键发现

- 在VLM与策略模块之间采用软连接（soft connection）策略优于松散或紧密连接。
- 视频输入并未为动作学习带来增益，即使VLM已在视频理解上预训练。
- 将本体感觉信息注入VLM层比直接注入策略模块或完全忽略它效果更好。
- 将动作生成视为时间序列预测问题，并引入频域建模，是提升动作预测性能的有效且高效的方法。

##### 实验说明

所有消融实验主要在LIBERO数据集的spatial套件上进行，并在LIBERO-plus（包含受控和未见过的扰动以评估鲁棒性）上验证泛化能力。实验结果表明，随着有效设计选择的逐步加入，模型性能稳步提升。最终，VLANeXt模型（2.5B参数）在LIBERO和LIBERO-plus上均超越了包括OpenVLA-OFT（7B参数）在内的现有方法，并在真实世界实验中表现出色。

##### 局限与未来工作

本文的研究主要基于LIBERO和LIBERO-plus基准，未来工作可以探索将所提炼的设计准则应用于更广泛、更复杂的机器人操作任务和数据集。此外，文中提到更强的VLM骨干网络能带来更好的性能，但更大规模的模型也带来了计算开销，未来可以研究更高效的模型架构或训练策略。对于世界建模等辅助目标，其引入的额外训练成本（如3倍训练时间）也是一个值得优化的方向。


#### 4. Grounding Driving VLA via Inverse Kinematics

本文针对现有驾驶视觉-语言-动作模型（Driving VLA）在轨迹规划中忽视视觉信息、依赖自我状态和文本指令的“盲规划”问题，提出了一种基于逆运动学原理的架构重设计。通过引入下一视觉状态预测目标和独立的逆运动学网络，该工作以0.5B规模的模型实现了与7B-8B大模型相当的规划性能，并恢复了视觉特征对轨迹决策的因果影响。

##### 研究动机

现有驾驶VLA模型在结构上以相机图像为输入，但实际训练中却倾向于忽略视觉令牌，仅依赖自我状态和文本指令进行轨迹预测，导致“盲规划”现象。作者通过偏置-方差分解证明，这一现象并非训练不足所致，而是任务公式化本身的结构性缺陷：在大多数非视觉关键场景中，模型使用视觉特征会引入额外的方差惩罚，从而鼓励捷径学习。因此，需要从任务定义层面重新设计，迫使模型必须利用视觉信息才能优化损失函数。

##### 核心贡献

- 理论诊断：通过偏置-方差分解证明盲规划是损失最优的捷径，而非训练失败。
- 架构改进：提出下一视觉状态预测目标和逆运动学网络瓶颈，强制模型通过视觉特征处理自我状态。
- 高效性能：0.5B模型在NAVSIM-v2和nuScenes上达到与7B-8B VLA相当的性能，并恢复视觉基础。

##### 方法概述

本文方法包含三个核心机制：首先，视觉编码器提取当前多相机图像特征，LLM预测未来BEV状态（下一视觉状态），提供密集视觉监督并抑制捷径；其次，逆运动学网络（IK Network）是一个基于交叉注意力的条件扩散模型，仅以当前和未来视觉状态为输入，解码轨迹，排除自我状态和文本指令的直接路径；最后，联合训练问答任务以增强场景理解。整体架构通过将轨迹解码与视觉状态预测解耦，纠正了原有任务公式化缺陷。

##### 实验说明

在NAVSIM-v1/v2和nuScenes两个基准上评估。NAVSIM-v1中，0.5B模型PDMS达92.2，比同骨干的OpenDriveVLA基线提升19.0，与7B-8B模型相当。nuScenes上，ADE和碰撞率均优于或持平于更大规模模型。消融实验和GradCAM、反事实障碍物拼接等分析证实，性能提升源于视觉基础能力的恢复，尤其在转弯等动态场景中效果显著。

##### 局限与未来工作

当前方法依赖BEV状态作为视觉表示，未来可探索更丰富的视觉特征（如多尺度或语义特征）。此外，逆运动学网络目前仅用于轨迹解码，其设计可推广至其他需要视觉-动作对齐的任务。模型在极端天气或传感器故障下的鲁棒性尚未充分验证，是后续研究的方向。


#### 5. GaussianDream: A Feed-Forward 3D Gaussian World Model for Robotic Manipulation

GaussianDream 是一种前馈式 3D 高斯世界模型插件，旨在增强语言条件机器人操作策略的空间几何理解与未来状态预测能力。通过将机器人轨迹转化为结构化的时空监督信号，该模型在训练时同时进行当前场景重建与未来高斯状态预测，并在推理时仅保留紧凑的时空前缀以高效生成动作。实验表明，GaussianDream 在 LIBERO、RoboCasa Human-50 及真实机器人任务上均取得了极具竞争力的性能。

##### 研究动机

现有的视觉-语言-动作（VLA）策略在语言条件机器人操作中取得了显著进展，但其训练主要依赖行为克隆，对 3D 几何、密集视觉结构以及短时环境演化的显式监督不足。这导致策略在物理精确操作中容易产生空间与几何上的误差，且缺乏对交互后环境变化的显式预测能力。尽管已有 3D 增强策略和世界模型尝试解决这些问题，但前者多局限于静态场景锚定，后者则因推理时需进行繁重的渲染或自回归展开而难以满足高频闭环控制需求。因此，如何在一个统一框架内同时实现显式 3D 空间锚定、密集监督与未来预测，并保持轻量高效的推理流程，是当前面临的关键挑战。

##### 核心贡献

- 提出了 GaussianDream，一个统一的前馈式 3D 高斯世界模型，将语言条件 VLA 策略与结构化 3D 高斯表示相结合。
- 设计了时空表示与密集监督机制，通过当前高斯重建和未来高斯预测，同时解决 VLA 策略在 3D 空间锚定、密集像素级监督和短时环境预测方面的瓶颈。
- 采用非对称训练-推理架构，训练时利用完整的 3D 重建与未来预测进行监督，推理时丢弃所有辅助解码头，仅保留紧凑前缀用于动作生成，避免了测试时的渲染、视频展开或额外规划。
- 在 LIBERO、RoboCasa Human-50 和真实机器人任务上进行了广泛验证，取得了极具竞争力的性能，并分析了预测性仿真与动作生成之间的时空对齐。

##### 方法概述

GaussianDream 的核心是一个非对称的训练-推理架构。在训练阶段，一个轻量级的时空推理编码器（TGE 模块）从时序观测中提取 3D 感知特征，并与可学习的查询交互，生成紧凑的 GaussianDream 前缀。该前缀被两个辅助解码头分别解码为当前 3D 高斯状态和未来（条件于时间步长）的高斯状态，并通过密集的 RGB 渲染、深度估计和伪 3D 场景流进行端到端优化。在推理阶段，所有辅助解码头被丢弃，策略仅依赖该前缀作为条件生成动作，从而避免了测试时的 3D 高斯解码、渲染或视频展开，实现了高效的闭环控制。

##### 实验说明

实验在 LIBERO 和 RoboCasa Human-50 两个仿真基准以及真实机器人任务上进行。LIBERO 实验遵循标准的 Spatial、Object、Goal 和 Long 协议，使用 50 个人工演示进行训练，并评估 50 次试验。RoboCasa Human-50 采用少样本设置，涵盖 24 个长时厨房任务，每个任务在 5 个场景中进行 50 次试验。真实机器人评估则对比了 GaussianDream 与基础 π0.5 策略在物理机器人上的表现。实验结果表明，GaussianDream 在多个空间要求高的任务上取得了最优结果，包括在 LIBERO 上达到 98.4% 的平均成功率，在 RoboCasa Human-50 上达到 52.6%，在真实世界评估中达到 50.0%。

##### 局限与未来工作

尽管 GaussianDream 在多个基准上表现优异，但其当前设计主要关注短时（5 步）的未来预测，对于更长时域的环境演化建模能力有限。此外，模型对伪深度和伪 3D 场景流目标的依赖可能在某些场景下引入噪声。未来工作可以探索将预测时域扩展至更长时间范围，并研究如何更鲁棒地从原始观测中生成监督信号。同时，将 GaussianDream 应用于更复杂的灵巧操作任务也是一个有价值的方向。


#### 6. Lost in Fog: Sensor Perturbations Expose Reasoning Fragility in Driving VLAs

本文针对自动驾驶视觉-语言-动作模型（VLA）在真实世界传感器退化下的鲁棒性进行了系统性研究。通过向Alpamayo R1模型施加八种传感器扰动（包括高斯噪声、光照极端和雾霾），在约18,000次推理试验中，发现推理一致性是轨迹可靠性的高保真指标：当链式因果解释发生变化时，轨迹偏差平均增大5.3倍。该研究首次将VLA的解释稳定性与规划安全性定量关联，为基于推理的运行时监控提供了依据。

##### 研究动机

可解释的自动驾驶规划器不仅需要生成解释，更需确保这些解释在真实世界的传感器退化（如雾、噪声、光照变化）下依然可靠。现有鲁棒性研究多聚焦于感知组件（如交通标志攻击、LiDAR欺骗）或操作任务，缺乏从视觉退化经推理到轨迹误差的完整因果链分析。本文旨在填补这一空白，系统评估VLA在传感器扰动下的推理与规划鲁棒性。

##### 核心贡献

- 发现链式因果解释一致性可作为轨迹可靠性的高保真信号：解释变化时轨迹偏差增大5.3倍（21.8米 vs 4.1米），跨攻击类型相关系数r=0.99，每样本点双列相关系数r_pb=0.53。
- 建立了传感器噪声强度与轨迹误差的剂量-反应曲线（R²=0.957），每单位σ增加0.0048米ADE，为部署风险评估提供直接公式。
- 通过受控消融实验证明，启用CoC生成与更低的轨迹误差相关（平均降低11.8%，p<0.0001）。
- 发现标准输入预处理防御仅提供边际缓解，需发展VLA专用防御方法。

##### 方法概述

采用Alpamayo R1（10B参数）VLA模型，在1,996个驾驶场景上施加八种传感器扰动：四种强度的高斯噪声（σ=10,30,50,70）、两种光照极端（暗0.4×、亮1.6×）和两种雾霾（轻雾α=0.3、浓雾α=0.7），共约18,000次推理试验。扰动同步应用于所有相机视角。评估指标包括平均位移误差（ADE）、ADE退化量、CoC变化率和L2轨迹偏差。通过固定随机种子的受控消融（启用/禁用CoC生成）分离推理对规划的影响。

##### 实验说明

在清洁条件下，VLA的ADE为2.00米，较恒定速度基线（6.32米）提升68.3%。噪声σ=70是最严重威胁（ADE+0.30米，52.7% CoC翻转），而σ=10影响可忽略。噪声强度与ADE呈线性关系（R²=0.957）。核心发现：当CoC解释不变时，平均轨迹偏差仅4.13米；解释变化时，偏差跃升至21.82米（5.3倍，Cohen's d=1.12）。跨攻击类型，CoC变化率与平均偏差的相关系数r=0.99。消融实验显示，启用CoC生成在所有条件下均与更低的ADE相关（平均降低11.8%）。

##### 局限与未来工作

- 扰动仅限于自然传感器退化（噪声、雾、光照），未涵盖梯度对抗攻击（如FGSM、PGD），后者对VLM同样有效。
- 剂量-反应曲线仅基于四个噪声水平，线性假设需更多数据点（如σ=20,40,60,80）验证。
- CoC消融通过改变token预算实现（512 vs 1 token），并非纯推理开关，需更强因果识别设计（如提示级抑制或token匹配的虚拟生成）。
- 未来工作应扩展至黑盒攻击、多模态扰动（如同时噪声+雾），并探索基于CoC一致性的运行时监控框架。
