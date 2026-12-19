# SIGIR 2025 逐题推导记录 · 第二批

[实验边界与结论](README.md) · [第二批约定](second-plan.md)

A 为问题和关键操作接近，B 为问题或局部思路接近，C 为问题偏离。等级由生成助手自评。所列年份和题名来自 Crossref 引用记录，可能有截断。

A 13/50 · B 29/50 · C 8/50

<a id="case-1"></a>
## 01 · recommendation · A

可见摘要开头。作答时概括为「多准则评分共享欧氏表示」。

- 2019 · Hyperbolic graph convolutional neural networks
- 2019 · Hyperbolic graph neural networks
- 2018 · Hyperbolic neural networks

**首稿**　以双曲空间容纳总体到分项的层级，对准则分别传播后用可学习曲率融合用户偏好。

**对照**　交叉替换空间几何与准则拆分，在稀疏分项上核查。

**揭题**　[Hyperbolic Multi-Criteria Rating Recommendation](https://doi.org/10.1145/3726302.3730000) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=82aa4b0af34c2313a562076992e50aa3)

在双曲流形上学习多准则偏好并减轻噪声。几何与任务接近，未处理评分噪声。

<a id="case-2"></a>
## 02 · recommendation · B

可见摘要开头。作答时概括为「图对比学习可能把曝光当成兴趣」。

- 2021 · Self-supervised graph learning for recommendation
- 2022 · Are graph augmentations necessary? simple graph contrastive learning for recommendation
- 2023 · LightGCL: Simple yet effective graph contrastive learning for recommendation

**首稿**　按曝光倾向把交互图重采样成不同曝光环境，约束同一偏好在两图中预测一致。

**对照**　等删边量比较随机增强，用独立曝光评估长尾。

**揭题**　[Balancing Self-Presentation and Self-Hiding for Exposure-Aware Recommendation Based on Graph Contrastive Learning](https://doi.org/10.1145/3726302.3729900) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=4e732ced3463d06de0ca9a15b6153677)

通过呈现与隐藏的平衡修正图对比推荐曝光。同一偏差，重采样与原建模不同。

<a id="case-3"></a>
## 03 · session-based recommendation · C

可见摘要开头。作答时概括为「短会话本身不足以确定下一步」。

- 2020 · Collaborative Self-Attention Network for Session-based Recommendation
- 2017 · When Recurrent Neural Networks meet the Neighborhood for Session-Based Recommendation
- 2018 · Self-Attentive Sequential Recommendation

**首稿**　按尾部状态检索相似会话，聚合邻居在相同位置之后发生的转移。

**对照**　保持转移频率，置换邻居关系并分前缀长度测收益。

**揭题**　[Linear Item-Item Models with Neural Knowledge for Session-based Recommendation](https://doi.org/10.1145/3726302.3730024) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=3e313b9badf12632cdae5452d20e1af6)

以线性物品关系承载神经会话知识。选择了跨会话近邻，未发现线性模型问题。

<a id="case-4"></a>
## 04 · recommendation · B

可见摘要开头。作答时概括为「大目录同时占用参数和打分时间」。

- 2023 · RSS: Effective and Efficient Training for Sequential Recommendation Using Recency Sampling
- 2023 · Generative Sequential Recommendation with GPTRec
- 2023 · Efficient On-Device Session-Based Recommendation

**首稿**　用共享子码表示物品，按码前缀逐层筛选后仅核分少量完整项。

**对照**　等内存比较仅压缩与两阶段检索，分别报告候选遗漏与延迟。

**揭题**　[Efficient Recommendation with Millions of Items by Dynamic Pruning of Sub-Item Embeddings](https://doi.org/10.1145/3726302.3729963) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=35cf8659cfcb13224cbd47863a34fc58)

利用子物品嵌入动态安全剪枝，保持精确前列。提出子码筛选，缺无损排除条件。

<a id="case-5"></a>
## 05 · sequential recommendation · A

可见摘要开头。作答时概括为「同一序列的不同片段可能服务不同意图」。

- 2022 · Contrastive Learning for Sequential Recommendation
- 2023 · DiffuRec: A Diffusion Model for Sequential Recommendation
- 2018 · Self-Attentive Sequential Recommendation

**首稿**　先推断购买意图，再用条件去噪生成跨序列同意图正对，避免强迫异意图片段靠近。

**对照**　固定正对数量，对照同序列增强与随机意图，测意图切换后命中。

**揭题**　[Intent-aware Diffusion with Contrastive Learning for Sequential Recommendation](https://doi.org/10.1145/3726302.3730010) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=6bc24fc1ab650b25b4114e93a98f1eba)

按意图扩散生成序列作为对比视图。意图条件去噪路线相近，未指定原扩散过程。

<a id="case-6"></a>
## 06 · sequential recommendation · B

可见摘要开头。作答时概括为「行为序列可与商品图文语义互补」。

- 2023 · Blip-2: Bootstrapping language-image pre-training with frozen image encoders and large language models
- 2022 · Blip: Bootstrapping language-image pre-training for unified vision-language understanding and generation
- 2023 · CTRL: Connect Collaborative and Language Model for CTR Prediction

**首稿**　冻结视觉语言编码器，把行为上下文作为查询从商品图文中只抽取符合当前偏好的属性。

**对照**　比较静态图文特征和打乱行为条件，分冷物品测试。

**揭题**　[Pre-train, Align, and Disentangle: Empowering Sequential Recommendation with Large Language Models](https://doi.org/10.1145/3726302.3730059) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=3416a75f4cea9109507cacd8e2f2aefc)

预训练、分布对齐与解耦联合增强序列推荐。捕捉语义与行为对齐，缺解耦。

<a id="case-7"></a>
## 07 · search · C

无摘要开头。作答时概括为「图上查询相关社区」。

- 2010 · Community detection in graphs
- 2015 · Efficient and effective community search
- 2021 · Efficient community search over large directed graphs: An augmented index-based approach

**首稿**　从查询节点双向扩展，用入度和出度的可行上界剪掉不可能满足连通条件的子图。

**对照**　小图穷举核对，再测高度不对称图上的访问节点。

**揭题**　[How Cohesive Are Community Search Results on Online Social Networks?: An Experimental Evaluation](https://doi.org/10.1145/3726302.3729997) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=2cfd4560539f887a5e420412b370b361)

实证检查社区搜索的凝聚性。首稿是加速算法，未质疑凝聚性指标。

<a id="case-8"></a>
## 08 · sequential recommendation · A

可见摘要开头。作答时概括为「时间变化让短期促销压过稳定兴趣」。

- 2019 · Invariant risk minimization
- 2021 · Heterogeneous risk minimization
- 2017 · mixup: Beyond empirical risk minimization

**首稿**　按时间和相似分布划分潜在环境，分离跨环境稳定转移与环境残差并约束最坏环境风险。

**对照**　固定训练时段，对比时间切片与打乱环境，在未来促销季测泛化。

**揭题**　[Mitigating Distribution Shifts in Sequential Recommendation: An Invariance Perspective](https://doi.org/10.1145/3726302.3730036) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=0e095e054ee94774d6a496099eb1cf6a)

以跨环境不变学习处理序列分布漂移。共同使用环境不变表示，环境构造细节待核。

<a id="case-9"></a>
## 09 · sequential recommendation · B

可见摘要开头。作答时概括为「语言表示与协同行为的可靠性随物品热度变化」。

- 2020 · CITIES: Contextual Inference of Tail-item Embeddings for Sequential Recommendation
- 2023 · Recommender systems with generative retrieval
- 2022 · Text and code embeddings by contrastive pre-training

**首稿**　用有充分历史的物品学习语义到协同空间的残差映射，尾部物品从相邻上下文借用残差。

**对照**　按流行度和历史量分层，比较仅语义、仅协同和全量统一对齐。

**揭题**　[AlphaFuse: Learn ID Embeddings for Sequential Recommendation in Null Space of Language Embeddings](https://doi.org/10.1145/3726302.3729894) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=861dc9bd7f4e7dd3cccd534d0ae2a2e9)

在语言表示零空间学习编号嵌入。想到残差，未要求与语言空间正交。

<a id="case-10"></a>
## 10 · recommender systems · B

无摘要开头。作答时概括为「图协同信号与生成推荐的接口」。

- 2017 · Graph attention networks
- 2016 · Semi-supervised classification with graph convolutional networks
- 2023 · Large language models for generative recommendation: A survey and visionary discussions

**首稿**　把协同邻域蒸馏成物品的离散词元，并对齐语言模型的生成分布与图上近邻排序。

**对照**　固定码长，比较文本编码和打乱图邻域，检查新物品表现。

**揭题**　[Comprehending Knowledge Graphs with Large Language Models for Recommender Systems](https://doi.org/10.1145/3726302.3729932) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=430c3626b879b4005d41b8a46172e0c0)

让语言模型理解知识图用于推荐。对象猜成协同邻域，未明确外部知识。

<a id="case-11"></a>
## 11 · recommender systems · A

可见摘要开头。作答时概括为「推荐反馈会改变供给方下一轮创作」。

- 2019 · Recsim: A configurable simulation platform for recommender systems
- 2022 · Neural re-ranking in multi-stage recommender systems: A review
- 2016 · Towards multi-stakeholder utility evaluation of recommender systems

**首稿**　将创作者建模为根据曝光与回报修改作品的决策者，滚动评估重排对供给多样性和用户留存的长期影响。

**对照**　同一起点交叉冻结供给和用户，分解短期点击与长期供给变化。

**揭题**　[LLM-Empowered Creator Simulation for Long-Term Evaluation of Recommender Systems Under Information Asymmetry](https://doi.org/10.1145/3726302.3730026) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=49182f81e6a13cf5eaa496d51fea6406)

模拟创作者在信息不对称下的反馈及长期供给。内生供给决策接近，缺显式信息不对称条件。

<a id="case-12"></a>
## 12 · retrieval · C

无摘要开头。作答时概括为「草图和自然图像之间存在表征差异」。

- 2021 · An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale
- 2012 · How do humans sketch objects? ACM Transactions on graphics (TOG)
- 2021 · Learning transferable visual models from natural language supervision

**首稿**　用视觉语言原型桥接手绘线条与照片局部形状，按笔画增加动态更新候选。

**对照**　固定骨干，对照整图视觉对齐，按笔画量测未见类别召回。

**揭题**　[DePro: Domain Ensemble using Decoupled Prompts for Universal Cross-Domain Retrieval](https://doi.org/10.1145/3726302.3729946) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=f2fc990265c712c49d51a18a32b39f0c)

解耦域和类别提示以支持跨域检索。误将通用问题限于笔画和照片。

<a id="case-13"></a>
## 13 · search · B

可见摘要开头。作答时概括为「商家竞价与商品匹配不一致」。

- 2021 · Preferencenet: Encoding human preferences in auction design with deep learning
- 2020 · Proportionnet: Balancing fairness and revenue for auction design with deep learning
- 2019 · Optimal auctions through deep learning

**首稿**　按商品相关性组合店铺候选，联合学习分配和支付以兼顾收入与曝光约束。

**对照**　对照先选店铺再选商品，测相关性、收入和单方改报收益。

**揭题**　[Hybrid Advertising in the Sponsored Search](https://doi.org/10.1145/3726302.3729999) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=8ce6790cc6a94e65f17f908f462fae85)

广告位可分配给独立店铺或组合，联合优化拍卖机制。想到商家组合，未明确单店与组合同时竞争。

<a id="case-14"></a>
## 14 · cross-domain recommendation · B

可见摘要开头。作答时概括为「异构行为中存在无关迁移」。

- 2020 · Cross Domain Recommendation via Bi-directional Transfer Graph Collaborative Filtering Networks
- 2018 · CoNet: Collaborative Cross Networks for Cross-Domain Recommendation
- 2022 · Contrastive Cross-domain Recommendation in Matching

**首稿**　在跨域交互图上拆分共享和域内消息，用目标验证损失决定保留哪些用户的跨域边。

**对照**　等删边量对照随机过滤与全迁移，测发生负迁移的用户比例。

**揭题**　[Adaptive Graph Integration for Cross-Domain Recommendation via Heterogeneous Graph Coordinators](https://doi.org/10.1145/3726302.3729886) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=6e7b33fdea3adc80ebd648fffb665bb8)

通过异构图协调节点整合多域。干预对象选边而非引入协调节点。

<a id="case-15"></a>
## 15 · recommendation · B

可见摘要开头。作答时概括为「把评论只挂在单条交互边上可能遗漏方面共性」。

- 2010 · Understanding the difficulty of training deep feedforward neural networks
- 2020 · Graph neural networks: A review of methods and applications
- 2021 · Deep rating and review neural network for item recommendation

**首稿**　将评论中的方面显式建成共享节点，分离用户关注什么和物品具有什么属性后传递消息。

**对照**　比较边特征与方面节点并打乱方面身份，评估稀疏交互。

**揭题**　[Rating-Aware Homogeneous Review Graphs and User Likes/Dislikes Differentiation for Effective Recommendations](https://doi.org/10.1145/3726302.3730069) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=748ba69d3e8d1af87f84fee909eef339)

评分感知的同质评论图与喜恶拆分。改图结构但关系选成方面而非同类节点。

<a id="case-16"></a>
## 16 · search · A

可见摘要开头。作答时概括为「视频哈希需同时利用视听流和控制架构成本」。

- 2017 · Neural Architecture Search with Reinforcement Learning
- 2019 · Neural Architecture Search: A Survey
- 2018 · Efficient Neural Architecture Search via Parameter Sharing

**首稿**　用共享超网搜索音频、视觉及跨模态融合位置，按固定码长下的召回与推理成本选结构。

**对照**　同搜索预算比较视觉单流、固定融合与随机结构，单测声音有辨别力的视频。

**揭题**　[AV-NAS: Audio-Visual Multi-Level Semantic Neural Architecture Search for Video Hashing](https://doi.org/10.1145/3726302.3729899) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=8b16ebc056e613024c057be590b542eb)

搜索视听融合架构以生成视频哈希。视听架构搜索相近，缺多层语义细节。

<a id="case-17"></a>
## 17 · generative retrieval · C

可见摘要开头。作答时概括为「视觉表示可为生成式检索提供标识」。

- 2021 · Scaling Up Visual and Vision-Language Representation Learning With Noisy Text Supervision
- 2021 · Learning Transferable Visual Models From Natural Language Supervision
- 2023 · Auto Search Indexer for End-to-End Document Retrieval

**首稿**　在图文共享空间对图像分层量化，训练文本查询直接生成图像码。

**对照**　固定码容量，比较图像单模态码与图文对齐码，测试未见措辞。

**揭题**　[Exploring Training and Inference Scaling Laws in Generative Retrieval](https://doi.org/10.1145/3726302.3729973) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=9dcb88e0137649590b755372b040afad)

研究生成检索在训练与推理计算量上的尺度关系。误用视觉背景，缺评测与规模变量。

<a id="case-18"></a>
## 18 · recommendation · B

可见摘要开头。作答时概括为「短视频观看不总能预测直播赠礼」。

- 2013 · Cross-domain recommendation via cluster-level latent factor model
- 2023 · Triple Sequence Learning for Cross-domain Recommendation
- 2017 · Cross-domain recommendation: An embedding and mapping approach

**首稿**　以主播和时间窗口连接短视频与直播，学习观看到赠礼的转移门控，隔离只反映观看时长的兴趣。

**对照**　置换主播和时间，按赠礼稀疏度测负迁移。

**揭题**　[Bridging Short Videos and Streamers with Multi-Graph Contrastive Learning for Live Streaming Recommendation](https://doi.org/10.1145/3726302.3729914) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=ec5aa0b7846082a2415f0902f0da88f2)

借多图对比连接短视频与主播。任务相同，未推导非重合物品间的信号。

<a id="case-19"></a>
## 19 · recommendation · A

可见摘要开头。作答时概括为「物品分词与下游推荐脱节」。

- 2023 · Learning to Tokenize for Generative Retrieval
- 2023 · Recommender Systems with Generative Retrieval
- 2023 · GPT4Rec: A Generative Framework for Personalized Recommendation and User Interests Interpretation

**首稿**　交替更新软码分配和下一物品生成器，用下游生成损失修正码本并约束碰撞率。

**对照**　同码长比较冻结码本与仅重建训练，按碰撞和排序分别计分。

**揭题**　[Generative Recommender with End-to-End Learnable Item Tokenization](https://doi.org/10.1145/3726302.3729989) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=d14220ee66aeec73c49038385428ec4c)

把物品分词和生成推荐共同训练。核心耦合相近，缺两种专门对齐目标。

<a id="case-20"></a>
## 20 · sequential recommendation · A

可见摘要开头。作答时概括为「短历史在推理时也不完整」。

- 2020 · Learning loss for test-time augmentation
- 2020 · When and why test-time augmentation works
- 2021 · Contrastive self-supervised sequential recommendation with robust augmentation

**首稿**　测试时构造多种保序子历史，按预测一致性筛选后集成下一物品分布。

**对照**　等计算量对照重复原序列和训练时增强，测短历史与意图突变。

**揭题**　[Data Augmentation as Free Lunch: Exploring the Test-Time Augmentation for Sequential Recommendation](https://doi.org/10.1145/3726302.3729943) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=14bfa6bb14875e45bba028a21ed38046)

序列推荐推理时做保序增强。主要操作接近，未复原具体替换和掩码。

<a id="case-21"></a>
## 21 · retrieval · B

可见摘要开头。作答时概括为「新类别与个体笔触同时变化」。

- 2020 · Cross-modal hierarchical modelling for fine-grained sketch based image retrieval
- 2021 · Domain-smoothing network for zero-shot sketch-based image retrieval
- 2021 · StyleMeUp: Towards Style-Agnostic Sketch-Based Image Retrieval

**首稿**　把草图分成轮廓结构和画风残差，用同一实例跨画风正对学习风格不变匹配并保留可调风格分支。

**对照**　独立留出画者及类别，区分适应风格与记住类别。

**揭题**　[Unified Category and Style Generalization for Instance-Level Sketch Retrieval](https://doi.org/10.1145/3726302.3730108) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=5fd0b37cd7dbbb00f97ba6ce92bf5add)

双注意力提示统一类别泛化和风格适应。分开两种偏移，没推导提示机制。

<a id="case-22"></a>
## 22 · generative recommendation · B

可见摘要开头。作答时概括为「单个标识丢失多兴趣，长码拉长上下文」。

- 2018 · Self-attentive sequential recommendation
- 2022 · Re4: Learning to re-contrast, re-attend, re-construct for multi-interest recommendation
- 2023 · Causal Disentangled Recommendation Against User Preference Shifts

**首稿**　历史端按意图把多个语义码聚成单个物品表示，输出端按层生成多个可区分的码，共享两端码本。

**对照**　等上下文预算比较双端单码与双端长码，分解历史截断及输出碰撞。

**揭题**　[Order-agnostic Identifier for Large Language Model-based Generative Recommendation](https://doi.org/10.1145/3726302.3730053) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=7bccfde7714a1ebadf06c5f4cea752c1)

构造顺序无关的物品标识。同样处理码长问题，却保留输出层次顺序。

<a id="case-23"></a>
## 23 · image retrieval · B

无摘要开头。作答时概括为「图文检索中的性别关联」。

- 2019 · Exposing and correcting the gender bias in image captioning datasets and models
- 2022 · Grep-BiasIR: a dataset for investigating gender representation-bias in information retrieval results
- 2022 · Blip: Bootstrapping language-image pre-training for unified vision-language understanding and generation

**首稿**　构造成对职业和性别描述，控制相关性后检验图像结果的性别曝光偏移。

**对照**　固定图片集合，对照中性与互换词语并校正图库构成。

**揭题**　[Measuring Text-Image Retrieval Fairness with Synthetic Data](https://doi.org/10.1145/3726302.3730030) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=28dd2c7955ce926456240b2ff0100bde)

用合成数据测图文检索公平性。提出配对评测，缺合成图库。

<a id="case-24"></a>
## 24 · cross-domain recommendation · C

可见摘要开头。作答时概括为「跨系统迁移的适用程度因用户而异」。

- 2019 · DDTCDR: Deep Dual Transfer Cross Domain Recommendation
- 2021 · Personalized Transfer of User Preferences for Cross-domain Recommendation
- 2021 · A Unified Framework for Cross-Domain and Cross-System Recommendations

**首稿**　用两个域的双向重建误差估计个体可迁移性，按用户加权源域历史。

**对照**　同重叠用户量比较全局迁移与单向门控，测新用户及冲突偏好。

**揭题**　[CD-CDR: Conditional Diffusion-based Item Generation for Cross-Domain Recommendation](https://doi.org/10.1145/3726302.3729918) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=b706835de79a2b4e80506f582af3676a)

条件扩散跨域生成物品。没有发现需要生成物品。

<a id="case-25"></a>
## 25 · retrieval · B

可见摘要开头。作答时概括为「级联重排每一级都决定后续可见集合」。

- 2014 · Adam: A method for stochastic optimization
- 2023 · RD-Suite: a benchmark for ranking distillation
- 2013 · Document vector representations for feature extraction in multi-stage document ranking

**首稿**　从最终排序器蒸馏候选存活价值，联合分配各级截断深度，使总延迟受限时前排损失最小。

**对照**　等延迟比较固定深度和只优化各级分数的级联，记录相关项首次落选位置。

**揭题**　[Optimizing Compound Retrieval Systems](https://doi.org/10.1145/3726302.3730051) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=84117275be999ff55a987b9381e01f96)

学习组合检索中何处应用模型和如何聚合。控制了截断位置，缺比较模型融合。

<a id="case-26"></a>
## 26 · retrieval · B

可见摘要开头。作答时概括为「从神经观测恢复图像时细节不确定」。

- 2015 · U-net: Convolutional networks for biomedical image segmentation
- 2022 · Decoding natural image stimuli from fmri data with a surface-based convolutional network
- 2012 · Imagenet classification with deep convolutional neural networks

**首稿**　把大脑信号映射为视觉检索向量，取相似图像作结构先验，再用信号残差重建。

**对照**　留出全新刺激图，对照直接重建与随机先验，分别评估语义和像素。

**揭题**　[Brain Image Reconstruction with Retrieval-Augmented Diffusion](https://doi.org/10.1145/3726302.3729909) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=2e65f2f2fdaf6c699b223c61b1b5ab89)

用检索增强扩散从脑信号重建图像。想到相似图像先验，未推导扩散恢复。

<a id="case-27"></a>
## 27 · information retrieval · B

可见摘要开头。作答时概括为「单向量检索丢弃大部分已计算词向量」。

- 2022 · Unsupervised Dense Information Retrieval with Contrastive Learning
- 2021 · Approximate Nearest Neighbor Negative Contrastive Learning for Dense Text Retrieval
- 2017 · Attention Is All You Need

**首稿**　训练时对非首词施加局部匹配监督并把结果蒸馏到首词，推理保留单向量。

**对照**　相同索引大小比较仅首词与平均池化，测稀有词消歧。

**揭题**　[TITE: Token-Independent Text Encoder for Information Retrieval](https://doi.org/10.1145/3726302.3730094) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=81e5f81db77c596492e6f1a5a792ed53)

逐层池化缩短隐状态直到只剩单向量。首稿改训练监督，未减少中间计算。

<a id="case-28"></a>
## 28 · search · B

无摘要开头。作答时概括为「可见搜索结果未必被阅读」。

- 2017 · Attention is All you Need
- 2018 · From viewable to viewed: using eye tracking to understand the reality of attention to advertising across media
- 2016 · Webgazer: scalable webcam eye tracking using user interactions

**首稿**　以眼动停留训练结果检查概率模型，用其修正位置相关的点击监督。

**对照**　交换排序位置，独立眼动数据比较仅按位置与真实检查概率。

**揭题**　[AdSight: Scalable and Accurate Quantification of User Attention in Multi-Slot Sponsored Search](https://doi.org/10.1145/3726302.3729891) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=fe8c15fed5f808006ce95eddb7366e35)

以鼠标轨迹估计多广告位的用户注意。检测目标相似，但眼动与低成本代理差异明显。

<a id="case-29"></a>
## 29 · search · B

可见摘要开头。作答时概括为「数据集元信息与内容片段可能提供重复线索」。

- 2020 · KSU Systems at the NTCIR-15 Data Search Task
- 2020 · Overview of the NTCIR-15 data search task
- 2019 · Towards Multi-Facet Snippets for Dataset Search

**首稿**　按查询覆盖选取互补行列片段，按元数据未解释部分追加片段打分。

**对照**　同片段预算比较随机、最相关与互补选择，单测元信息模糊条件。

**揭题**　[μDS: Multi-Objective Data Snippet Extraction for Dataset Search](https://doi.org/10.1145/3726302.3730120) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=08fe2621d8e716b02ec0da35256a998d)

同时优化数据片段的紧凑、相关、代表与连贯属性。仅覆盖相关性和互补性。

<a id="case-30"></a>
## 30 · image retrieval · B

可见摘要开头。作答时概括为「组合图像检索缺标注三元组」。

- 2023 · Zero-shot composed text-image retrieval
- 2023 · Blip-2: Bootstrapping language-image pre-training with frozen image encoders and large language models
- 2022 · Blip: Bootstrapping language-image pre-training for unified vision-language understanding and generation

**首稿**　由视觉语言模型为相近图像对产生差异描述，用反向编辑核对后生成训练三元组。

**对照**　比较无筛选合成与仅推理时改写，分属性修改和主体保持评分。

**揭题**　[Rethinking Pseudo Word Learning in Zero-Shot Composed Image Retrieval: From an Object-Aware Perspective](https://doi.org/10.1145/3726302.3730074) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=4d5b995358e7798bc7e9d9db83c612a5)

用多个对象的伪词支持零样本组合图像检索。选择生成训练三元组，未改变表达单位。

<a id="case-31"></a>
## 31 · retrieval-augmented generation · C

无摘要开头。作答时概括为「检索器的代理目标与生成质量可能不一致」。

- 2018 · Bilevel programming for hyperparameter optimization and meta-learning
- 2023 · Asynchronous Distributed Bilevel Optimization
- 2021 · Stability and generalization of bilevel programming in hyperparameter optimization

**首稿**　内层训练生成器，外层用独立答案损失反向优化检索权重，比较截断超梯度近似。

**对照**　固定检索和训练预算，对照交替训练和单层联合目标。

**揭题**　[PR-Attack: Coordinated Prompt-RAG Attacks on Retrieval-Augmented Generation in Large Language Models via Bilevel Optimization](https://doi.org/10.1145/3726302.3730058) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=ef4e3b775c934dada217712d76f3d51f)

研究检索增强模型的安全风险。首稿解决联合训练，问题不符，排除技术展开。

<a id="case-32"></a>
## 32 · retrieval · B

可见摘要开头。作答时概括为「检索结果可能无关或与事实矛盾」。

- 2020 · Dense passage retrieval for open-domain question answering
- 2020 · RocketQA: An optimized training approach to dense passage retrieval for open-domain question answering
- 2020 · Leveraging passage retrieval with generative models for open domain question answering

**首稿**　把文档依次移除并与无检索回答对照，估计每段对答案的影响，遇到高影响冲突时寻找独立来源复核。

**对照**　交叉控制知识库错误率和检索噪声率，测可靠答案与错误跟随。

**揭题**　[Robust Fine-tuning for Retrieval Augmented Generation against Retrieval Defects](https://doi.org/10.1145/3726302.3730078) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=00ec53c4682d36f5c4359f4ae7bd7ba1)

为不同检索缺陷构造鲁棒微调任务。采取推理时复核，未构造训练监督。

<a id="case-33"></a>
## 33 · recommendation · B

可见摘要开头。作答时概括为「固定练习难度不适合学习速度不同的学生」。

- 2013 · The Diverse Learning Needs of Students
- 2020 · Meeting Diverse Student Needs for Support Services: A Comparison Between Face-to-Face and Distance-Learning Students
- 2022 · Motivation: Personalization of Contents to Reduce Dropout Rates

**首稿**　分别估计知识掌握速度和中途退出风险，在风险约束下按预期学习增益安排下一题。

**对照**　对照固定难度和只最大化答对率，联合记录留存和独立测验。

**揭题**　[NR4DER: Neural Re-ranking for Diversified Exercise Recommendation](https://doi.org/10.1145/3726302.3730046) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=70c639df5e30bdee440e4cdf599fec2b)

以多样化重排生成习题推荐。同一教育场景，未导出列表多样性。

<a id="case-34"></a>
## 34 · retrieval · B

可见摘要开头。作答时概括为「高精度相关性模型不能全库评分」。

- 2003 · Overview of the TREC 2019 deep learning track
- 2022 · Overview of the TREC 2021 deep learning track
- 2023 · Overview of the TREC 2022 deep learning track

**首稿**　用低成本排名估计每份文档越过前列边界的概率，只让昂贵模型核验可能改变结果的候选。

**对照**　同评分次数比较截断与不确定性优先，并核对穷举排序。

**揭题**　[Breaking the Lens of the Telescope: Online Relevance Estimation over Large Retrieval Sets](https://doi.org/10.1145/3726302.3729910) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=2290a7385ed77cc5592dc2153229f082)

在重排过程中在线更新整个集合的相关性估计。首稿只做初次选择，缺在线更新。

<a id="case-35"></a>
## 35 · question answering · A

可见摘要开头。作答时概括为「科学问答需兼顾论文关系和段落定位」。

- 2022 · A survey on retrieval-augmented text generation
- 2023 · Retrieval-augmented generation for large language models: A survey
- 2020 · Approximate nearest neighbor negative contrastive learning for dense text retrieval

**首稿**　以引用边扩展论文集合，再用问题与引文上下文定位支持段，联合给路径和段落打分。

**对照**　同段落预算对照打乱引用边和纯段落检索，核查引用支持。

**揭题**　[CG-RAG: Research Question Answering by Citation Graph Retrieval-Augmented LLMs](https://doi.org/10.1145/3726302.3729920) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=a223c6b3710f85df22e9377d6c4f7553)

用引用图结合局部检索完成科研问答。引用图及段落联动接近，缺稀疏稠密联合编码。

<a id="case-36"></a>
## 36 · information retrieval · A

可见摘要开头。作答时概括为「生成式搜索界面可能改变使用行为」。

- 2010 · Ergonomics of human-system interaction
- 2021 · Webgpt: Browser-assisted question-answering with human feedback
- 2023 · Hagrid: A human-llm collaborative dataset for generative information-seeking with attribution

**首稿**　对照原链接列表和带可查出处的生成回答，记录用户何时停止查证以及能否发现错误。

**对照**　同样证据下交叉改变呈现方式和回答正确性，比较核验行为。

**揭题**　[How Users Interact with Generative Information Retrieval Systems: A Study of User Behavior and Search Experience](https://doi.org/10.1145/3726302.3729998) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=17e23e50bedc63b4095e3d8204ce063b)

用户研究生成式搜索行为和体验。共同设计行为观测，首稿额外干预界面。

<a id="case-37"></a>
## 37 · ranking · A

可见摘要开头。作答时概括为「逐点语言模型打分高效但文档分数不可比」。

- 2022 · Large Language Models are Zero-Shot Reasoners
- 2022 · Finetuned Language Models are Zero-Shot Learners
- 2020 · Overview of the TREC 2019 deep learning track

**首稿**　每次逐点打分共享少量查询相关锚点，输出相对等级，边界附近再做配对比较。

**对照**　等词元对照独立打分和全部配对，检验分数校准和排序。

**揭题**　[Precise Zero-Shot Pointwise Ranking with LLMs through Post-Aggregated Global Context Information](https://doi.org/10.1145/3726302.3730061) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=1d72310edc006dadf2190caad5802983)

共享查询相关锚点进行全局可比较的逐点排序。锚点接近，未用伪相关摘要形成锚点。

<a id="case-38"></a>
## 38 · learning to rank · C

无摘要开头。作答时概括为「拍卖目标随名次离散改变」。

- 2014 · Adam: A Method for Stochastic Optimization.
- 2020 · StochasticRank: Global Optimization, of Scale-Free Discrete Functions
- 2005 · Determinants of Effectiveness, and Success, for EBay Auctions

**首稿**　扰动候选得分以估计名次交换带来的收益梯度，直接优化成交效用。

**对照**　对照点式成交概率和等噪声非排序训练，切换出价分布。

**揭题**　[Learning to Rank with Variable Result Presentation Lengths](https://doi.org/10.1145/3726302.3730020) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=be83ab3ecd0db773eb2dc1b0a17836a1)

联合优化结果顺序与展示长度。误将引用背景中的竞价当成任务。

<a id="case-39"></a>
## 39 · retrieval-augmented generation · B

可见摘要开头。作答时概括为「智能体在陌生任务中缺少可用的动作经验」。

- 2022 · Chain-of-thought prompting elicits reasoning in large language models
- 2022 · Planning with large language models via corrective re-prompting
- 2022 · Self-consistency improves chain of thought reasoning in language models

**首稿**　按当前子目标检索成功轨迹片段，检查前置状态是否满足，观察偏离时重新检索并重规划。

**对照**　同工具预算对照整条示范与静态文档，测非预期状态后的恢复。

**揭题**　[InstructRAG: Leveraging Retrieval-Augmented Generation on Instruction Graphs for LLM-Based Task Planning](https://doi.org/10.1145/3726302.3730009) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=f47d0ad31c4c49061b9e505593e3db98)

在指令图上检索以支持任务规划。有规划检索，无指令图和协作更新。

<a id="case-40"></a>
## 40 · reranking · B

可见摘要开头。作答时概括为「黑箱重排没有说明选择依据」。

- 2020 · Document ranking with a pretrained sequence-to-sequence model
- 2023 · Rankvicuna: Zero-shot listwise document reranking with open-source large language models
- 2023 · RankZephyr: Effective and Robust Zero-Shot Listwise Reranking is a Breeze! arXiv preprint arXiv:2312.02724

**首稿**　先生成每个排序偏好对应的可核对证据，再聚合成列表，删除证据检查名次变化。

**对照**　比较事后生成解释与事前证据排序，同长度随机删除作对照。

**揭题**　[Reason-to-Rank: Distilling Direct and Comparative Reasoning from Large Language Models for Document Reranking](https://doi.org/10.1145/3726302.3730070) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=88ae6372cfdc5df69a976e893f4d554b)

蒸馏单篇和比较推理以解释重排。有证据排序，缺两类推理及蒸馏。

<a id="case-41"></a>
## 41 · image retrieval · A

可见摘要开头。作答时概括为「图文双塔和交叉编码的速度质量取舍」。

- 2013 · Devise: A deep visual-semantic embedding model
- 2020 · Autoregressive Entity Retrieval
- 2017 · Vse: Improving visual-semantic embeddings with hard negatives

**首稿**　把图像编码成层级实体标识，文本直接生成候选码，再在末级用图文交互消歧。

**对照**　比较纯生成与双塔加重排，在等延迟下测召回。

**揭题**　[Revolutionizing Text-to-Image Retrieval as Autoregressive Token-to-Voken Generation](https://doi.org/10.1145/3726302.3730077) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=c8ed21db4f678f3b13b9d5ee16489088)

把图像离散化为视觉词元后自回归生成。输出载体相近，首稿额外做精排。

<a id="case-42"></a>
## 42 · learning to rank · B

可见摘要开头。作答时概括为「去偏排序依赖不确定的曝光模型」。

- 2019 · Distributionally robust language modeling
- 2018 · Does distributionally robust supervised learning give robust classifiers?
- 2019 · Distributionally robust neural networks for group shifts: On the importance of regularization for worst-case generalization

**首稿**　在与日志一致的曝光倾向范围内优化最坏排序风险，限制稀有点击的大权重。

**对照**　对照单点逆倾向与简单裁剪，改变展示策略测泛化。

**揭题**　[Distributionally Robust Optimization for Unbiased Learning to Rank](https://doi.org/10.1145/3726302.3729954) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=3dd48ab31d016ffcbf3314df2b3cb9ce)

分组分布鲁棒优化无偏排序。优化风险集思路相关，倾向范围与群组分布不是同一干预。

<a id="case-43"></a>
## 43 · information retrieval · B

可见摘要开头。作答时概括为「逐词预测目标与最终文档相关性错位」。

- 2017 · Deep Reinforcement Learning from Human Preferences
- 2020 · TRL: Transformer Reinforcement Learning. https://github.com/huggingface/trl.
- 2020 · Exploring the Limits of Transfer Learning with a Unified Text-to-Text Transformer

**首稿**　将完整文档标识作为策略轨迹，按文档相关性给终局奖励并将优势分配至生成词元。

**对照**　比较等训练量的逐词损失与打乱奖励，测完整编号命中。

**揭题**　[Lightweight and Direct Document Relevance Optimization for Generative Information Retrieval](https://doi.org/10.1145/3726302.3730023) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=4558dbb6f6f8bb2e16d03b85bde76e2c)

直接以文档相关性优化生成检索，减少奖励建模负担。首稿采用了目标论文试图省掉的强化步骤。

<a id="case-44"></a>
## 44 · retrieval-augmented generation · A

可见摘要开头。作答时概括为「无法区分模型自身知识与检索知识在答案中的作用」。

- 2020 · Retrieval-augmented generation for knowledge-intensive nlp tasks
- 2023 · Retrieval-augmented generation for large language models: A survey
- 2020 · KILT: a benchmark for knowledge intensive language tasks

**首稿**　交叉替换已知事实和外部证据，逐层恢复干预前表征，定位哪一层开始改变答案。

**对照**　以无关事实和等长同义改写为对照，检查来源依赖和冲突处理。

**揭题**　[Unveiling Knowledge Utilization Mechanisms in LLM-based Retrieval-Augmented Generation](https://doi.org/10.1145/3726302.3730112) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=c058f544c737782deacefa532d9add4c)

在不同层与模块上分析内部和外部知识的使用过程。逐层干预和来源问题接近，未推导原阶段划分。

<a id="case-45"></a>
## 45 · retrieval · B

无摘要开头。作答时概括为「极大标签集合难以一次生成完整答案」。

- 2017 · Deep Learning for Extreme Multi-Label Text Classification
- 2015 · . Sparse Local Embeddings for Extreme Multi-label Classification
- 2021 · . Fast Multi-Resolution Transformer Fine-tuning for Extreme Multi-label Text Classification

**首稿**　先把输入映射到标签簇，再检索标签定义作为生成上下文，限制输出为可验证的标签。

**对照**　同候选量对照传统极多标签分类，分头尾标签和新增标签。

**揭题**　[Optimizing Tail-Head Trade-off for Extreme Multi-Label Text Classification (XMTC) with RAG-Labels and a Dynamic Two-Stage Retrieval and Fusion Pipeline](https://doi.org/10.1145/3726302.3730052) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=5ea1649a31336092c05438df996a3e59)

分级检索融合并用生成增强标签改善头尾权衡。有候选分层，缺对标签本身的增强。

<a id="case-46"></a>
## 46 · question answering · B

可见摘要开头。作答时概括为「长答案可能因少量局部错误而误导整体评分」。

- 2004 · Rouge: A package for automatic evaluation of summaries
- 2022 · Holistic Evaluation of Language Models
- 2002 · Bleu: a method for automatic evaluation of machine translation

**首稿**　拆成可验证陈述并按重要性聚合事实覆盖和支持度，与人工长答案偏好比较。

**对照**　分别插入缺失要点和单条事实冲突，测指标能否辨别。

**揭题**　[An Empirical Study of Evaluating Long-form Question Answering](https://doi.org/10.1145/3726302.3729895) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=522a9ae9a99880d39e5daec35375e999)

长答案自动评价与人工评价一致性及长度风格因素。评估对象相同，缺长度风格混杂分析。

<a id="case-47"></a>
## 47 · generative recommendation · A

可见摘要开头。作答时概括为「召回和精排之间丢失偏好信息」。

- 2014 · On the Properties of Neural Machine Translation: Encoder-decoder Approaches
- 2014 · Learning phrase representations using RNN encoder-decoder for statistical machine translation
- 2014 · On using very large target vocabulary for neural machine translation

**首稿**　用同一条件生成器逐位产生有序推荐列表，让已选物品影响后续分布，并共享候选选择与排序损失。

**对照**　等输出规模比较逐项预测、两阶段和联合列表，分解遗漏与重复。

**揭题**　[Killing Two Birds with One Stone: Unifying Retrieval and Ranking with a Single Generative Recommendation Model](https://doi.org/10.1145/3726302.3730017) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=208e43f0e45c4c78cafadb83d2888cb6)

用一个生成模型联合召回与排序并向召回反馈。联合模型相近，未推导梯度加权和排序反馈。

<a id="case-48"></a>
## 48 · rag · C

可见摘要开头。作答时概括为「在线事实核查需要评估信息可信度」。


**首稿**　按可核实主张检索多个独立来源，区分证据缺失与相互矛盾后聚合判断。

**对照**　保持来源数，比较复制转载和独立报道对核查结论的影响。

**揭题**　[Efficiency and Effectiveness of LLM-Based Summarization of Evidence in Crowdsourced Fact-Checking](https://doi.org/10.1145/3726302.3729960) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=149e9677a5989fd342ae44213df68868)

研究证据总结对众包核查的影响。未识别人工核查者与摘要界面。

<a id="case-49"></a>
## 49 · rag · B

无摘要开头。作答时概括为「不同问题调用检索的收益差距大」。

- 2021 · BERT-QPP: Contextualized Pre-trained transformers for Query Performance Prediction
- 2019 · Performance prediction for non-factoid question answering
- 2023 · Active Retrieval Augmented Generation

**首稿**　用查询性能预测估计检索前后答案效用差，只为预期增益超过成本的问题调用检索。

**对照**　固定调用率比较随机、置信度和性能预测路由，测负收益问题。

**揭题**　[Predicting RAG Performance for Text Completion](https://doi.org/10.1145/3726302.3730062) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=68ce199ec2c5517597ce0a4d89620f55)

预测检索能给文本补全带来的困惑度收益。预测检索增益相近，错判为回答效用。

<a id="case-50"></a>
## 50 · agent · B

可见摘要开头。作答时概括为「下一地点预测同时需要轨迹语义与时间约束」。

- 2023 · Diffurec: A diffusion model for sequential recommendation
- 2023 · Harnessing LLMs for temporal data-a study on explainable financial time series forecasting
- 2022 · LoRA: Low-Rank Adaptation of Large Language Models

**首稿**　将历史地点分成周期模式和短期意图，生成前按到达时间筛选可达地点，用地理反馈纠正语言模型建议。

**对照**　固定候选数，独立置换时间与坐标，测远距错误及新地点召回。

**揭题**　[CoMaPOI: A Collaborative Multi-Agent Framework for Next POI Prediction Bridging the Gap Between Trajectory and Language](https://doi.org/10.1145/3726302.3729930) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=7143d7fbadfa4693b9eec507d9d37443)

多智能体连接时空数值和语言语义以预测地点。有时空约束，缺跨智能体协作。
