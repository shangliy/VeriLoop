# SIGIR 2025 逐题推导记录 · 第一批

[实验边界与结论](README.md) · [最初计划](plan.md) · [修正步骤](refine.md)

A 为问题和关键操作接近，B 为问题或局部思路接近，C 为问题偏离。等级由生成助手自评。所列年份和题名来自 Crossref 引用记录，可能有截断。

A 4/50 · B 32/50 · C 14/50

<a id="case-1"></a>
## 01 · reranking · C

背景线索为 ranking。

- 2022 · Unsupervised Dense Information Retrieval with Contrastive Learning
- 2009 · Learning to rank for information retrieval
- 2022 · Improving Passage Retrieval with Zero-Shot Question Generation
- 2023 · Promptagator: Few-shot Dense Retrieval From 8 Examples
- 2020 · Dense Passage Retrieval for Open-Domain Question Answering

**首稿**　用文档生成的近义查询构造重排训练对，按检索器混淆程度选择负例。

**对照**　等样本量对照随机负例和仅训练双塔，在未见语料测排序。

**揭题**　[Zero-Shot Reranking with Large Language Models and Precomputed Ranking Features: Opportunities and Limitations](https://doi.org/10.1145/3726302.3730119) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=cf67355a3333e6e143439161adc2d82e)

用预计算排名特征做零样本语言模型重排，研究适用边界。把无需训练的接口问题误当作训练对构造。

<a id="case-2"></a>
## 02 · collaborative filtering · B

背景线索为 rag。

- 2023 · Retrieval-augmented generation for large language models: A survey
- 2020 · Retrieval augmented language model pre-training
- 2020 · Retrieval-augmented generation for knowledge-intensive nlp tasks
- 2023 · Large language models for information retrieval: A survey
- 2023 · Integrating summarization and retrieval for enhanced personalization via large language models

**首稿**　把用户相似邻居的相关行为作为可检索记忆供语言模型推荐。

**对照**　对照只读本人历史和打乱邻居，固定输入长度并分冷启动组。

**揭题**　[Retrieval Augmented Generation with Collaborative Filtering for Personalized Text Generation](https://doi.org/10.1145/3726302.3730075) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=846c260d715e5b854ffad5f70a516c88)

检索相似用户辅助个性化文本生成。邻居方向相同，最终任务猜成推荐物品。

<a id="case-3"></a>
## 03 · recommendation · B

背景线索为 recommendation。

- 2023 · Exploring the spatiotemporal features of online food recommendation service
- 2023 · Modeling spatiotemporal periodicity and collaborative signal for local-life service recommendation
- 2023 · Self-supervised calorie-aware heterogeneous graph networks for food recommendation
- 2022 · Efficient long sequential user data modeling for click-through rate prediction
- 2014 · Adam: A method for stochastic optimization

**首稿**　以地点和餐时共同决定长历史中可复用的周期兴趣，单独建模近期异常订单。

**对照**　固定历史长度，分别打乱时段和地点，检验跨商圈推荐。

**揭题**　[FIM: Frequency-Aware Multi-View Interest Modeling for Local-Life Service Recommendation](https://doi.org/10.1145/3726302.3729978) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=cfee398643cbc3dc5eefc89334cacdc1)

分解本地生活需求并在频域跟踪多重周期。抓住时空周期，未导出频域表示。

<a id="case-4"></a>
## 04 · recommendation · C

背景线索为 recommendation。

- 2022 · Are graph augmentations necessary? simple graph contrastive learning for recommendation
- 2023 · LightGCL: Simple Yet Effective Graph Contrastive Learning for Recommendation
- 2009 · BPR: Bayesian Personalized Ranking from Implicit Feedback
- 1997 · Long Short-Term Memory

**首稿**　在协同图上用不同时间窗口生成正对，避免扰动低度用户仅有的边。

**对照**　等噪声对照随机删边与无增强，测稀疏用户的收益。

**揭题**　[MELON: Learning Multi-Aspect Modality Preferences for Accurate Multimedia Recommendation](https://doi.org/10.1145/3726302.3730031) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=eefc9e10ebdc4a2333b42b2dbb8f27b6)

分别学习多媒体模态与关系偏好。旧题名没有恢复多模态场景。

<a id="case-5"></a>
## 05 · personalized search · B

背景线索为 retrieval。

- 2019 · Transparent, scrutable and explainable user models for personalized recommendation
- 2016 · User control in recommender systems: Overview and interaction challenges
- 2022 · In defense of dual-encoders for neural ranking
- 2017 · How do different levels of user control affect cognitive load and acceptance of recommendations?
- 2021 · Real-Time Personalized Ranking in E-commerce Search

**首稿**　把个性化打分拆成可编辑兴趣权重与查询匹配，允许用户临时屏蔽某个兴趣。

**对照**　比较直接改查询与编辑画像，测打断旧兴趣后的恢复成本。

**揭题**　[Bridging Personalization and Control in Scientific Personalized Search](https://doi.org/10.1145/3726302.3729913) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=8d9a0adb7c204239c9635426f35c9522)

用户主动控制个性化，并校准何时混合通用排序。显式控制接近，缺自动判断是否需要个性化。

<a id="case-6"></a>
## 06 · recommendation · B

背景线索为 recommendation。

- 2022 · Contrastive Learning with Bidirectional Transformers for Sequential Recommendation
- 2021 · Contrastive self-supervised sequential recommendation with robust augmentation
- 2016 · Session-based recommendations with recurrent neural networks
- 2007 · Multi-interest communities and community-based recommendation
- 2014 · Empirical evaluation of gated recurrent neural networks on sequence modeling

**首稿**　用潜在兴趣归属切分行为序列，只在同兴趣子序列内做对比增强。

**对照**　比较随机裁剪与等长切分，分兴趣切换前后评估。

**揭题**　[Denoising Multi-Interest-Aware Logical Reasoning for Long-Sequence Recommendation](https://doi.org/10.1145/3726302.3729944) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=7eabe3a1649ffa2b3ff8c02ebfd5659f)

多兴趣去噪后进行长序列逻辑推理。按兴趣切分接近，缺逻辑推理与噪声判别。

<a id="case-7"></a>
## 07 · video retrieval · B

背景线索为 retrieval。

- 2020 · Embracing change: Continual learning in deep neural networks
- 2023 · Tic-clip: Continual training of clip models
- 2022 · Don't stop learning: Towards continual learning for the clip model
- 2022 · Climb: A continual learning benchmark for vision-and-language tasks
- 2023 · Learning without forgetting for vision-language models

**首稿**　增量更新视频编码器时保留旧查询对视频的相对次序并缓存旧特征。

**对照**　等存储比较样本回放和逐点蒸馏，测遗忘与新域适应。

**揭题**　[Continual Text-to-Video Retrieval with Frame Fusion and Task-Aware Routing](https://doi.org/10.1145/3726302.3729936) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=4b0a59ddf11c58e7446c9df0da541a84)

构建持续视频检索评测，用帧融合与任务路由适应新域。识别遗忘问题，方案停在蒸馏。

<a id="case-8"></a>
## 08 · retrieval · B

背景线索为 retrieval。

- 2007 · Approximate nearest neighbor negative contrastive learning for dense text retrieval. (2020). https://arxiv.org/abs/2007.00808 arXiv
- 2004 · Colbert: efficient and effective passage search via contextualized late interaction over BERT. CoRR, abs/2004.12832. https://arxiv.org/abs/2004.12832 arXiv

**首稿**　先用双塔取候选，再按各查询词未覆盖程度分配多向量精排计算。

**对照**　同点积预算比较均匀截断，核对全量精排的前十。

**揭题**　[WARP: An Efficient Engine for Multi-Vector Retrieval](https://doi.org/10.1145/3726302.3729904) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=d63fbf8c3173730f82b150c5ef38b8ff)

多向量检索中进行相似度补全、隐式解压和分阶段聚合。提出算力分配，未处理压缩访问或未命中词分数。

<a id="case-9"></a>
## 09 · dialogue · B

背景线索为 dialogue。

- 2019 · Budgeted Policy Learning for Task-Oriented Dialogue Systems
- 2021 · Domain-independent User Simulation with Transformers for Task-oriented Dialogue Systems
- 2022 · A Survey on Recent Advances and Challenges in Reinforcement Learning Methods for Task-oriented Dialogue Policy Learning
- 2018 · Deep Dyna-Q: Integrating Planning for Task-Completion Dialogue Policy Learning
- 2023 · Prompt-Based Monte-Carlo Tree Search for Goal-Oriented Dialogue Policy Planning

**首稿**　按模拟器与真实反馈的分歧选择需要真实用户确认的规划分支。

**对照**　等真实交互预算对照随机询问和纯模拟，测新目标完成率。

**揭题**　[Simulating Before Planning: Constructing Intrinsic User World Model for User-Tailored Dialogue Policy Planning](https://doi.org/10.1145/3726302.3730084) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=cbcb58ac2e496207586df2854b17995f)

建模用户特征和反馈，优先练习困难用户。识别模拟与主动选择，选择单位为分支而非用户。

<a id="case-10"></a>
## 10 · multimodal recommendation · B

背景线索为 recommendation。

- 2021 · Dualgnn: Dual graph neural network for multimedia recommendation
- 2023 · MMRec: Simplifying Multimodal Recommendation
- 2022 · Are graph augmentations necessary? simple graph contrastive learning for recommendation
- 2010 · Understanding the difficulty of training deep feedforward neural networks
- 2023 · A comprehensive survey on multimodal recommender systems: Taxonomy, evaluation, and future directions

**首稿**　先估计各模态邻居的一致性，再只交换相互支持的图消息。

**对照**　对照固定融合和随机屏蔽，在单模态污染时测召回。

**揭题**　[COHESION: Composite Graph Convolutional Network with Dual-Stage Fusion for Multimodal Recommendation](https://doi.org/10.1145/3726302.3729927) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=d5cfead94f5350c12c322b5b664544c1)

复合图卷积与双阶段融合协同提升表示。提出跨模态筛边，缺表示与融合的双阶段依赖。

<a id="case-11"></a>
## 11 · recommendation · A

背景线索为 knowledge graphs / recommendation。

- 2019 · Quaternion collaborative filtering for recommendation
- 2016 · Collaborative knowledge base embedding for recommender systems
- 2019 · Lightweight and efficient neural natural language processing with quaternion networks
- 2009 · A survey of collaborative filtering techniques
- 2020 · A survey on knowledge graph-based recommender systems

**首稿**　用四元数中不交换的关系乘积编码知识图谱路径，再与用户向量做协同打分，区分相同实体而关系顺序相反的物品。

**对照**　等维实向量和交换关系次序，单测需要多跳方向的推荐。

**揭题**　[Hypercomplex Knowledge Graph-Aware Recommendation](https://doi.org/10.1145/3726302.3730001) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=b5b41fac0361d157d9673ecb926af5ae)

在超复数空间联合建模知识图和交互图，并建模高阶交互。抓住超复数表示，路径顺序是另一个假设，未复原注意力聚合。

<a id="case-12"></a>
## 12 · agent · B

背景线索为 llms / large language models。

- 2022 · Training language models to follow instructions with human feedback
- 2023 · Direct preference optimization: Your language model is secretly a reward model
- 2017 · Proximal policy optimization algorithms
- 2023 · Scaling laws for reward model overoptimization
- 2023 · Ultrafeedback: Boosting language models with high-quality feedback

**首稿**　用不同偏好模型对同一对回答的分歧控制偏好更新幅度，在分歧区间停止强化。

**对照**　比较固定正则与同更新量随机衰减，用未参与训练的人工偏好判定奖励过拟合。

**揭题**　[Preference-Strength-Aware Self-Improving Alignment with Generative Preference Models](https://doi.org/10.1145/3726302.3730063) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=01d8bae291b1e4724443375634ccfa0e)

用生成式偏好判断词的概率估计偏好强度并重加权损失。重加权方向接近，模型间分歧与判断强度是不同量。

<a id="case-13"></a>
## 13 · search · B

背景线索为 retrieval augmented generation / rag。

- 2020 · Retrieval augmented language model pre-training
- 2023 · Active retrieval augmented generation
- 2023 · Retrieval-augmented generation for large language models: A survey
- 2020 · Retrieval-augmented generation for knowledge-intensive nlp tasks
- 2023 · Atlas: Few-shot learning with retrieval augmented language models

**首稿**　将是否再次搜索做成生成中的停止决策，按上次检索后仍无支持的陈述选择下一次查询。

**对照**　同检索次数对照固定间隔及低概率词触发，测有出处答案和不必要检索。

**揭题**　[Knowing You Don`t Know: Learning When to Continue Search in Multi-round RAG through Self-Practicing](https://doi.org/10.1145/3726302.3730018) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=cf9a242b70f45317ffd281241fa66502)

自练习多轮检索路径，用成败训练继续搜索能力。停止问题一致，缺可学习轨迹监督。

<a id="case-14"></a>
## 14 · reranking · B

背景线索为 users / recommendation。

- 2016 · Session-based Recommendations with Recurrent Neural Networks
- 1999 · Combining collaborative filtering with personal agents for better recommendations
- 2010 · From ranknet to lambdarank to lambdamart: An overview
- 2018 · MGAN: Training generative adversarial nets with multiple generators
- 1999 · Popular ensemble methods: an empirical study

**首稿**　让多个重排器分别给出不同兴趣下的列表，再按当前会话估计各列表边际收益逐位混排。

**对照**　同一候选池对照统一列表和固定加权集成，测跨兴趣切换后的前排命中。

**揭题**　[Comprehensive List Generation for Multi-Generator Reranking](https://doi.org/10.1145/3726302.3729933) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=c60d060b946d6dd6145dcbad5c4ccf6f)

训练互补的列表生成器兼顾用户偏好与候选互补性。提出多列表，依赖推理时混排而非学习互补生成器。

<a id="case-15"></a>
## 15 · search · B

背景线索为 retrieval。

- 2011 · Fast Approximate Nearest-Neighbor Search with k-Nearest Neighbor Graph
- 2016 · EFANNA : An Extremely Fast Approximate Nearest Neighbor Search Algorithm Based on kNN Graph. https://arxiv.org/abs/1609.07228
- 2021 · SPANN: Highly-efficient billion-scale approximate nearest neighborhood search
- 2018 · SPTAG: A library for fast approximate nearest neighbor search. https://github.com/Microsoft/SPTAG
- 2019 · DiskANN: Fast accurate billion-point nearest neighbor search on a single node

**首稿**　把近邻图中经常连续访问的节点按磁盘页聚合，在一次读取内优先扩展已读页面的候选。

**对照**　相同召回下比较随机布局、仅预取和页面内展开，记录随机读次数。

**揭题**　[Highly Efficient Disk-based Nearest Neighbor Search on Extended Neighborhood Graph](https://doi.org/10.1145/3726302.3729996) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=9e3cfc48eccf81a0d57663e129aef3cb)

扩展邻域图、边界均衡分区与内存优先搜索。同样减少磁盘访问，缺图结构和搜索规则。

<a id="case-16"></a>
## 16 · recommendation · C

背景线索为 llms / large language models / recommendation。

- 2018 · Personalized Top-N Sequential Recommendation via Convolutional Sequence Embedding
- 2019 · Sequential Recommender Systems: Challenges, Progress and Prospects
- 2022 · Towards Universal Sequence Representation Learning for Recommender Systems
- 2023 · A Bi-Step Grounding Paradigm for Large Language Models in Recommendation Systems
- 2018 · Self-Attentive Sequential Recommendation

**首稿**　把语言模型生成的自由文本意图对齐到序列推荐器的有效物品空间，用下一项监督抑制同名错配。

**对照**　对照直接生成编号与文本近邻，分别计目录外物品及有效物品中的排序。

**揭题**　[Multi-Grained Patch Training for Efficient LLM-based Recommendation](https://doi.org/10.1145/3726302.3730042) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=23ce1851341ec1fa9e0c259de10bf87c)

词元聚合为物品、物品聚合为会话，分阶段适应压缩输入。目录对齐与输入效率问题不同。

<a id="case-17"></a>
## 17 · sequential recommendation · B

背景线索为 cross-domain / large language models / recommendation / sequential。

- 2023 · Multi-task deep recommender systems: A survey
- 2023 · Embedding in recommender systems: A survey
- 2023 · A bi-step grounding paradigm for large language models in recommendation systems
- 2023 · A unified framework for multi-domain ctr prediction via large language models
- 2019 · Bert: Pre-training of deep bidirectional transformers for language understanding

**首稿**　让语言模型把源域历史转成与域无关的偏好描述，再用目标域少量行为选择可迁移的兴趣片段。

**对照**　对照拼接历史和打乱源域用户，按目标域历史长度看负迁移。

**揭题**　[Bridge the Domains: Large Language Models Enhanced Cross-domain Sequential Recommendation](https://doi.org/10.1145/3726302.3729911) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=6d0f846348a856321729a2f36734d1a7)

语言模型统一物品表示并跨域融合序列信号。想到语义桥接，转移的是用户画像而非物品关系。

<a id="case-18"></a>
## 18 · recommendation · C

背景线索为 llms / large language models / recommendation。

- 2023 · Exploring fine-tuning chatgpt for news recommendation
- 2019 · Distributionally robust optimization: A review
- 2023 · A bi-step grounding paradigm for large language models in recommendation systems
- 2023 · Understanding contrastive learning via distributionally robust optimization
- 2019 · Sequential recommender systems: challenges, progress and prospects

**首稿**　用表现最差的用户群重加权语言模型推荐训练，避免常见兴趣支配语言到物品的对齐。

**对照**　同训练量对照平均损失与频率倒数，留出兴趣分布改变的用户群。

**揭题**　[MSL: Not All Tokens Are What You Need for Tuning LLM as a Recommender](https://doi.org/10.1145/3726302.3730041) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=df6d2338b2b8fce1ec2f6dda0a630eb0)

屏蔽虚构物品词元造成的错误负例，调整语言建模损失。优化用户群体鲁棒性，遗漏词元目标不一致。

<a id="case-19"></a>
## 19 · recommendation · B

背景线索为 personalized / recommendation。

- 2015 · Pointer networks
- 2015 · Session-based recommendations with recurrent neural networks
- 2018 · Personalized learning full-path recommendation model based on LSTM neural networks
- 2016 · Sequence-to-sequence learning as beam-search optimization
- 2016 · Semi-supervised classification with graph convolutional networks

**首稿**　在先修图上用指针网络逐步生成个人学习路径，按路径末端目标掌握概率重估局部选择。

**对照**　等路径长度对照贪心和不受先修约束的束搜索，检查目标达成与先修冲突。

**揭题**　[LIGHT: Enhancing Learning Path Recommendation via Knowledge Topology-Aware Sequence Optimization](https://doi.org/10.1145/3726302.3730022) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=d2ddea18f00665ce8623e36bd4e3c7c5)

组合显式先修与隐式协同，采样后双向优化学习路径。有先修图与路径生成，缺隐式关系和双向优化。

<a id="case-20"></a>
## 20 · recommendation · C

背景线索为 personalized / users / recommender systems / recommendation。

- 2021 · Deep learning for click-through rate estimation
- 2017 · Dropoutnet: Addressing cold start in recommender systems
- 2015 · Image feature learning for cold start problem in display advertising
- 2019 · Pytorch: An imperative style, high-performance deep learning library
- 2023 · FinalMLP: An Enhanced Two-Stream MLP Model for CTR Prediction

**首稿**　模拟用户或物品历史缺失，训练内容特征和行为特征两路打分器按历史支持量切换。

**对照**　分别留出新用户、新物品与双冷启动，对照固定融合和统一丢弃。

**揭题**　[MGIPF: Multi-Granularity Interest Prediction Framework for Personalized Recommendation](https://doi.org/10.1145/3726302.3730033) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=eddea82ad2755b24c4e168c5fc2ebd40)

从原始数据提取多粒度兴趣伪标签并预测。冷启动假设与兴趣监督问题不同。

<a id="case-21"></a>
## 21 · sequential recommendation · B

背景线索为 products / cross-domain / recommendation / sequential。

- 2019 · BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding
- 2022 · LoRA: Low-Rank Adaptation of Large Language Models
- 2023 · A Rank Stabilization Scaling Factor for Fine-Tuning with LoRA
- 2022 · A review of sparse expert models in deep learning
- 2022 · Switch transformers: Scaling to trillion parameter models with simple and efficient sparsity

**首稿**　共享序列骨干，把跨域迁移限制在按近期兴趣路由的低秩专家中。

**对照**　等参数对照单适配器、域标签路由和全共享，测跨域切换后的负迁移。

**揭题**　[X-Cross: Dynamic Integration of Language Models for Cross-Domain Sequential Recommendation](https://doi.org/10.1145/3726302.3730117) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=c24cd76e1ce41366a4bbe8a49b02a028)

跨域模型逐层交换激活并保留域适配器。提出低秩专家路由，缺跨模型逐层融合。

<a id="case-22"></a>
## 22 · recommender systems · C

背景线索为 personalized / users / recommender systems / conversational。

- 2018 · Towards deep conversational recommendations
- 2019 · BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding
- 2020 · DIALOGPT : Large-Scale Generative Pre-training for Conversational Response Generation
- 2018 · Conversational Recommender System
- 2019 · RoBERTa: A Robustly Optimized BERT Pretraining Approach

**首稿**　把会话里的长期兴趣和本轮拒绝分开更新，以当前否定约束过滤旧偏好召回。

**对照**　交换否定对象和对话先后，比较整段编码与拆分后的拒绝项再现率。

**揭题**　[MSCRS: Multi-modal Semantic Graph Prompt Learning Framework for Conversational Recommender Systems](https://doi.org/10.1145/3726302.3730040) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=feab05aa91085b7a8012516bc3533958)

多模态语义图与提示学习结合的会话推荐。否定约束与多模态信息融合问题不同。

<a id="case-23"></a>
## 23 · recommender systems · B

背景线索为 recommender systems。

- 2023 · Deep reinforcement learning in recommender systems: A survey and new perspectives
- 2022 · Reinforcement learning based recommender systems: A survey
- 2019 · Deep learning based recommender system: A survey and new perspectives
- 2023 · On the opportunities and challenges of offline reinforcement learning for recommender systems
- 2023 · A survey on offline reinforcement learning: Taxonomy, review, and open problems

**首稿**　对离线推荐中缺少历史支持的动作下调价值估计，仅在可靠状态区域改进策略。

**对照**　同日志比较全局保守策略与状态相关惩罚，另用可重放环境测长期回报。

**揭题**　[DARLR: Dual-Agent Offline Reinforcement Learning for Recommender Systems with Dynamic Reward](https://doi.org/10.1145/3726302.3729942) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=a760880003e7ddedfef56acb3b09697f)

选取参考用户动态修订奖励和不确定性惩罚。考虑风险差异，缺奖励估计的第二个决策者。

<a id="case-24"></a>
## 24 · re-ranking · C

背景线索为 ranking。

- 2019 · BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding
- 2019 · Natural questions: a benchmark for question answering research
- 2020 · Climate-FEVER: A Dataset for Verification of Real-World Climate Claims. en-US
- 2018 · MS MARCO: A Human Generated MAchine Reading COmprehension Dataset
- 2021 · BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models. en

**首稿**　让跨域重排器区分主题匹配与是否提供判断所需的证据，构造主题相同而答案不同的负例。

**对照**　留出任务领域，比较普通困难负例与证据反例，在问答和核查间测试迁移。

**揭题**　[Efficient Re-ranking with Cross-encoders via Early Exit](https://doi.org/10.1145/3726302.3729962) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=4a08142c38dbe374195d41c04562d9f8)

用中间词元相似度让交叉编码器提前退出。跨域监督与推理效率问题不同。

<a id="case-25"></a>
## 25 · dense retrieval · B

背景线索为 real-world / robustness。

- 2020 · Dense Passage Retrieval for Open-Domain Question Answering
- 2021 · RocketQA: An Optimized Training Approach to Dense Passage Retrieval for Open-Domain Question Answering
- 2021 · Zero-shot Neural Passage Retrieval via Domain-targeted Synthetic Question Generation
- 2019 · Latent Retrieval for Weakly Supervised Open Domain Question Answering
- 2021 · BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models

**首稿**　将真实查询与保留答案的改写组成一组，优化组内最差正负段落分差以减少查询风格敏感性。

**对照**　匹配合成查询数和负例，比较平均损失，在新语料上测同义改写的排名翻转。

**揭题**　[On the Scaling of Robustness and Effectiveness in Dense Retrieval](https://doi.org/10.1145/3726302.3730049) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=98b297950041a42470269d56260243a1)

拟合鲁棒性与效果随规模变化的规律。关注鲁棒性，但缺规模维度及可预测关系。

<a id="case-26"></a>
## 26 · re-ranking · B

背景线索为 knowledge graphs。

- 2019 · Passage Re-ranking with BERT
- 2019 · TU Wien@ TREC Deep Learning'19-Simple Contextualization for Re-ranking
- 2018 · BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding
- 2017 · TREC Complex Answer Retrieval Overview
- 2018 · TREC 2018 News Track Overview

**首稿**　把候选段落中可链接实体的关系路径作为跨段支持信号修正独立重排。

**对照**　固定候选与边数，比较真实知识图、打乱关系图和独立段落打分。

**揭题**　[QDER: Query-Specific Document and Entity Representations for Multi-Vector Document Re-Ranking](https://doi.org/10.1145/3726302.3730065) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=07cdfd23373b17c6b337251c22b7ea57)

查询相关的文档与实体多向量表示结合知识图。使用实体关系，缺按查询建表示与多向量交互。

<a id="case-27"></a>
## 27 · retrieval · B

背景线索为 llms / large language models / retrieval-augmented generation / rag。

- 2020 · Constructing a multi-hop qa dataset for comprehensive evaluation of reasoning steps
- 2018 · HotpotQA: A dataset for diverse, explainable multi-hop question answering
- 2023 · ReAct: Synergizing Reasoning and Acting in Language Models
- 2023 · Query Rewriting in Retrieval-Augmented Large Language Models
- 2023 · Learning to Filter Context for Retrieval-Augmented Generation

**首稿**　让多跳智能体显式保存未解决的子问题，交替改写查询和过滤不再支持该子问题的证据。

**对照**　固定调用数，交叉关闭查询更新与过滤，测错误首跳后的恢复及完整证据率。

**揭题**　[CIRAG: Retrieval-Augmented Language Model with Collective Intelligence](https://doi.org/10.1145/3726302.3729921) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=56352739f59643540a3a6e16985f62c7)

抽实体扩展查询，用频率和语义聚合多路证据。多跳查询与证据筛选接近，缺多路共识。

<a id="case-28"></a>
## 28 · retrieval-augmented generation · B

背景线索为 question answering / llms / large language models / retrieval-augmented generation。

- 2020 · Generation-augmented Retrieval for Open-domain Question Answering
- 2021 · Leveraging Passage Retrieval with Generative Models for Open Domain Question Answering
- 2023 · UniGen: A Unified Generative Framework for Retrieval and Question Answering with Large Language Models
- 2020 · Retrieval-augmented Generation for Knowledge-intensive NLP Tasks
- 2022 · A Neural Corpus Indexer for Document Retrieval

**首稿**　先生成候选答案，再由同一模型生成支持文档标识，按答案与可检索证据的一致性重选答案。

**对照**　对照先检索再生成和无证据重采样，同解码预算测答案与引用共同正确。

**揭题**　[Boosting Retrieval-Augmented Generation with Generation-Augmented Retrieval: A Co-Training Approach](https://doi.org/10.1145/3726302.3729907) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=3a835d3215755c435ef4fe9965a3f2a0)

统一编码解码器协同训练检索增强生成和生成增强检索。提出双向推理核对，缺训练耦合。

<a id="case-29"></a>
## 29 · search · C

背景线索为 video / queries / retrieval systems。

- 2022 · Centerclip: Token clustering for efficient text-video retrieval
- 2022 · X-pool: Cross-modal language-video attention for text-video retrieval
- 2023 · Cap4video: What can auxiliary captions do for text-video retrieval?
- 2023 · Diffusionret: Generative text-video retrieval with diffusion model
- 2023 · Uatvr: Uncertainty-adaptive text-video retrieval

**首稿**　按查询词在视频帧上的匹配不确定性分配细粒度帧检索次数，对高歧义片段补读上下文。

**对照**　同解码帧数比较均匀抽帧与单峰定位，分多事件及单事件查询。

**揭题**　[Queries Are Not Alone: Clustering Text Embeddings for Video Search](https://doi.org/10.1145/3726302.3730066) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=9fd81843ad7f202f26c1a174c7357585)

将相关查询聚类拓宽单次视频搜索的语义范围。把预算花在帧上，忽视查询集合。

<a id="case-30"></a>
## 30 · agent · A

背景线索为 agent。

- 2022 · Training language models to follow instructions with human feedback
- 2023 · Alphazero-like tree-search can guide large language model decoding and training
- 2023 · Let's Verify Step by Step
- 2023 · Math-Shepherd: Verify and Reinforce LLMs Step-by-step without Human Annotations
- 2022 · Large language models are better reasoners with self-verification

**首稿**　把中间步骤能否导向可验证终局作为价值标签，用等预算树搜索的成功与失败分支更新过程评审器。

**对照**　同终局验证次数比较多数投票、终局奖励和逐步价值引导，测新任务表现。

**揭题**　[Empowering Large Language Model Agent through Step-Level Self-Critique and Self-Training](https://doi.org/10.1145/3726302.3729965) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=6d9cb7de5e8ac30bd5e8734bc96a35c1)

在搜索树中以节点价值筛选步骤批评并收集自训练数据。有树搜索、逐步评估和自训练，未显式生成批评文本。

<a id="case-31"></a>
## 31 · question answering · B

背景线索为 question answering / answers / llms / large language models / evaluation。

- 2023 · Evaluating Open-QA Evaluation
- 2004 · ROUGE: A Package for Automatic Evaluation of Summaries
- 2005 · METEOR: An Automatic Metric for MT Evaluation with Improved Correlation with Human Judgments
- 2020 · BERTScore: Evaluating Text Generation with BERT
- 2017 · Attention is All you Need

**首稿**　用最小答案对校准开放问答裁判，要求对等义替换不敏感但识别实体、数字和否定变化。

**对照**　对照字符串、语义相似度与直接语言模型评审，在独立人工标注上比较错判类型。

**揭题**　[OBELLA: Open the Book for Evaluating Long-Form Large Language Model Answers in Open-Domain Question Answering](https://doi.org/10.1145/3726302.3730047) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=69cb3ea317a32c4e6143e665fdb20b14)

构造长答案开放书评估集，用中立类处理参考答案不完整。发现评估不准，缺答案长度和证据不足维度。

<a id="case-32"></a>
## 32 · search · C

背景线索为 retrieval systems。

- 2023 · A Theoretical Analysis Of Nearest Neighbor Search On Approximate Near Neighbor Graph
- 2016 · EFANNA : An extremely fast approximate nearest neighbor search algorithm based on kNN graph
- 2018 · Optimization of indexing based on k-nearest neighbor graph for proximity search in high-dimensional data
- 2016 · Efficient and robust approximate nearest neighbor search using hierarchical navigable small world graphs
- 2020 · HM-ANN: Efficient Billion-Point Nearest Neighbor Search on Heterogeneous Memory

**首稿**　在近邻图上按节点的替代路径和实际访问代价保留少数跨簇跳边，把频繁访问的入口放入快存储。

**对照**　固定内存、边数与召回，分离图结构和硬件放置对尾延迟的贡献。

**揭题**　[Locality-Sensitive Indexing for Graph-Based Approximate Nearest Neighbor Search](https://doi.org/10.1145/3726302.3730028) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=06eb61b839a0cefee4967c67ccb099dc)

用独立局部敏感索引模拟邻接关系以降低维护代价。假设显式图不变，优化了错误的成本。

<a id="case-33"></a>
## 33 · generative retrieval · C

背景线索为 documents / large language models / real-world / efficiency。

- 2023 · Auto Search Indexer for End-to-End Document Retrieval
- 2022 · Autoregressive Search Engines: Generating Substrings as Document Identifiers
- 2022 · A Neural Corpus Indexer for Document Retrieval
- 2023 · Term-Sets Can Be Strong Document Identifiers For Auto-Regressive Search Engines
- 2022 · Transformer Memory as a Differentiable Search Index

**首稿**　把一个文档允许的多个标识压缩为共享前缀结构，按未区分文档数动态停止生成并转向小集合核分。

**对照**　等检索质量对照固定长度标识和完整束搜索，比较解码步数与索引更新成本。

**揭题**　[Constrained Auto-Regressive Decoding Constrains Generative Retrieval](https://doi.org/10.1145/3726302.3729934) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=959a557f5f6beb411fd954f3f34b21c3)

推导自回归约束导致的分布误差下界。考虑了约束解码成本，遗漏约束是否改变最优排序。

<a id="case-34"></a>
## 34 · product search · B

背景线索为 information retrieval。

- 2016 · Quantization based fast inner product search
- 2019 · Möbius transformation for fast inner product search on graph
- 2014 · Asymmetric LSH (ALSH) for sublinear time maximum inner product search (MIPS)
- 2018 · Norm ranging LSH for maximum inner product search
- 2023 · Finger: Fast inference for graph-based approximate nearest neighbor search

**首稿**　对最大内积搜索按向量范数分块，在图遍历中用块内方向界排除不可能超过当前阈值的点。

**对照**　对照范数分桶和无剪枝遍历，穷举验证小库并测范数长尾下访问量。

**揭题**　[Stitching Inner Product and Euclidean Metrics for Topology-aware Maximum Inner Product Search](https://doi.org/10.1145/3726302.3730088) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=a8abb4bb284b5b27aa7cb790dc20f80b)

结合欧氏和内积几何的图结构与自适应搜索。也是内积图检索，缺双度量连接。

<a id="case-35"></a>
## 35 · retrieval · B

背景线索为 fashion / search results。

- 2021 · Learning Fashion Similarity Based on Hierarchical Attribute Embedding
- 2021 · Effectively Leveraging Attributes for Visual Similarity
- 2023 · A Review of Modern Fashion Recommender Systems
- 2021 · FashionSearch: Improving Consumer-to-Shop Clothes Retrieval With Hard Negatives
- 2019 · Spatial Constraint Multiple Granularity Attention Network for Clothes Retrieval

**首稿**　把服装的款式层级和局部属性分开匹配，用同款异属性与同属性异款的困难负例控制检索偏差。

**对照**　固定图像编码器，按局部属性变动评估消费者图到商品图的排序。

**揭题**　[Open-World Fine-Grained Fashion Retrieval with LLM-based Commonsense Knowledge Infusion](https://doi.org/10.1145/3726302.3730050) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=08b255a5d42b89b0585260b6f2360bdd)

用语言模型常识补全未见服饰属性语义。识别属性问题，缺未见属性设定与知识来源。

<a id="case-36"></a>
## 36 · question answering · A

背景线索为 multimodal / question answering / reasoning。

- 2022 · Learn to explain: Multimodal reasoning via thought chains for science question answering
- 2023 · DDcot: Duty-distinct chain-of-thought prompting for multimodal reasoning in language models
- 2023 · Gemini: A family of highly capable multimodal models
- 2009 · Expectation (and attention) in visual cognition
- 2021 · Learning transferable visual models from natural language supervision

**首稿**　先把推理步骤映射到应观察的图像区域，要求回答前重新核对视觉证据和文字推断的冲突。

**对照**　用等长文字复思和随机区域复查作对照，在图文冲突题上测视觉干预效应。

**揭题**　[GlFoMR: A Glance-then-Focus Multimodal Reasoning Framework for Diagram Question Answering](https://doi.org/10.1145/3726302.3729990) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=85422afb467e9456013a2a51d4dff702)

先全局规划再分层聚焦图中对象进行推理。规划引导局部观察接近，缺图结构解析。

<a id="case-37"></a>
## 37 · agent · A

背景线索为 users / feedback / recommender systems / bias / recommendation。

- 2023 · A comprehensive survey of ai-generated content (aigc): A history of generative ai from gan to chatgpt
- 2023 · Ai-generated content (aigc): A survey
- 2023 · Self-consuming generative models go mad
- 2023 · Large language models suffer from their own output: An analysis of the self-consuming training loop
- 2023 · Evaluating chatgpt as a question answering system: A comprehensive analysis and comparison with existing models

**首稿**　跨多轮分离合成内容比例、推荐曝光和用户选择，测生成内容是否经反馈循环自我放大。

**对照**　交叉冻结生成器与推荐器并固定相关性，对照随机曝光下合成内容占比轨迹。

**揭题**　[Exploring the Escalation of Source Bias in User, Data, and Recommender System Feedback Loop](https://doi.org/10.1145/3726302.3729972) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=2f2b265625d76a6704b08093c652fd79)

模拟生成内容在用户、数据和推荐反馈中的来源偏差放大。多轮反馈和曝光问题接近，缺独立去偏方法。

<a id="case-38"></a>
## 38 · retrieval · C

背景线索为 documents / llms / large language models / retrieval-augmented generation / retrieval augmented generation / rag。

- 2020 · Retrieval augmented language model pre-training
- 2020 · Retrieval-augmented generation for knowledge-intensive nlp tasks
- 2023 · Active retrieval augmented generation
- 2023 · In-context retrieval-augmented language models
- 2023 · Caseformer: Pre-training for Legal Case Retrieval

**首稿**　先切分长文档为候选证据，再根据回答缺失的条件补检文档内上下文，避免整篇装入提示。

**对照**　固定总词数，与全文截断和跨文档追加比较，测遗漏限定条件的比例。

**揭题**　[Parametric Retrieval Augmented Generation](https://doi.org/10.1145/3726302.3729957) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=9bf31c7ff062936a96d3c8bd1f8f2ff3)

将文档知识参数化写入前馈网络。停留在文档上下文内，未改变知识载体。

<a id="case-39"></a>
## 39 · agent · B

背景线索为 news / social / multi-agent / large language models。

- 2021 · FakeBERT: Fake news detection in social media with a BERT-based deep learning approach
- 2018 · Neural User Response Generator: Fake News Detection with Collective User Intelligence
- 2020 · Fakenewsnet: A data repository with news content, social context, and spatiotemporal information for studying fake news on social media
- 2023 · Multi-agent collaboration: Harnessing the power of intelligent llm agents
- 2023 · Encouraging divergent thinking in large language models through multi-agent debate

**首稿**　把新闻内容、用户反应和传播轨迹交给相互独立的评审智能体，再让它们只对冲突事实交换证据。

**对照**　同调用量比较同质投票、自由辩论和证据交换，在未见事件上测核查准确率。

**揭题**　[The Truth Becomes Clearer Through Debate! Multi-Agent Systems with Large Language Models Unmask Fake News](https://doi.org/10.1145/3726302.3730092) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=dc87c13749315c7217cdc4ac692e704c)

多智能体交叉辩论并由独立角色综合分析新闻。多角色交换证据接近，缺结构化交叉质询。

<a id="case-40"></a>
## 40 · recommendation · B

背景线索为 feedback / recommendation。

- 2019 · The Unfairness of Popularity Bias in Recommendation
- 2023 · RAH! RecSys-Assistant-Human: A Human-Central Recommendation Framework with Large Language Models
- 2023 · CIRS: Bursting Filter Bubbles by Counterfactual Interactive Recommender System
- 2022 · Chain-of-thought prompting elicits reasoning in large language models
- 2023 · Role play with large language models

**首稿**　用不同偏好的语言模型用户模拟连续推荐反馈，独立改变曝光排序以区分流行度放大与真实兴趣。

**对照**　同初始用户比较随机曝光和个性化曝光，再对照真实用户留出轨迹。

**揭题**　[Agentic Feedback Loop Modeling Improves Recommendation and User Simulation](https://doi.org/10.1145/3726302.3729893) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=c5cc17e395d3049b03e0f1ccebb02b4d)

推荐与用户智能体从对方反馈中迭代更新用户偏好。提出多轮仿真，但原方案冻结用户偏好以识别曝光影响。

<a id="case-41"></a>
## 41 · rag · C

背景线索为 evaluation / retrieval-augmented generation / rag。

- 2020 · BERTScore: Evaluating Text Generation with BERT
- 2003 · Overview of the TREC 2003 Question Answering Track
- 2009 · Can We Get Rid of TREC Assessors? Using Mechanical Turk for Relevance Assessment
- 2020 · Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks
- 2013 · Learning Whom to Trust with MACE

**首稿**　用少量人工判断校准多个自动裁判的可靠性，分别聚合证据相关、答案正确及引用支持信号。

**对照**　等标注预算比较单裁判和简单投票，留出检索系统测赢家是否一致。

**揭题**　[The Viability of Crowdsourcing for RAG Evaluation](https://doi.org/10.1145/3726302.3730093) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=61b4a64be663682e8cb037d9719ad8cd)

研究众包写回答和成对效用判断的可靠性。自动评审校准和众包可行性是不同问题。

<a id="case-42"></a>
## 42 · ranking · C

背景线索为 ranking。

- 2008 · Pagerank based clustering of hypertext document collections
- 2007 · Monte Carlo Methods in PageRank Computation: When One Iteration is Sufficient
- 2011 · Fast personalized PageRank on MapReduce
- 2010 · Fast incremental and personalized PageRank
- 2006 · Bookmark-Coloring Algorithm for Personalized PageRank Computing

**首稿**　将个性化 PageRank 拆成可缓存的局部传播与按残差追加的随机游走，按前列分差停止。

**对照**　小图精确解核对，固定精度比较纯采样、纯传播与混合计算的代价。

**揭题**　[UPPR+: Scaling Uncertain Personalised PageRank Computation on Billion-Sized Graphs with Mutually Exclusive Edges](https://doi.org/10.1145/3726302.3730113) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=05311655a15b75fab86956663e1819cd)

在互斥边不确定图上扩展个性化 PageRank。没有恢复互斥关系假设，普通图算法不适配。

<a id="case-43"></a>
## 43 · document ranking · B

背景线索为 summarization。

- 2023 · Compressed Heterogeneous Graph for Abstractive Multi-Document Summarization
- 2021 · MS^2: Multi-Document Summarization of Medical Studies
- 2023 · Multi-document Summarization via Deep Learning Techniques: A Survey
- 2023 · Open Domain Multi-document Summarization: A Comprehensive Study of Model Brittleness under Retrieval
- 2021 · RetrievalSum: A Retrieval Enhanced Framework for Abstractive Summarization

**首稿**　按文档对现有摘要的新增事实覆盖而非独立相关性逐篇重排，显式保留互相矛盾的来源。

**对照**　固定上下文长度，加入重复和矛盾文档，测摘要事实覆盖及冲突遗漏。

**揭题**　[A Unified Retrieval Framework with Document Ranking and EDU Filtering for Multi-document Summarization](https://doi.org/10.1145/3726302.3729884) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=c3e0c62ee91db8dc7382bde7419bb573)

联合查询选择、文档排序和篇内话语单元筛选。考虑摘要的边际覆盖，缺文档缩短和话语单元。

<a id="case-44"></a>
## 44 · click-through rate · B

背景线索为 users / click-through rate。

- 2023 · Adaptive Multi-Modalities Fusion in Sequential Recommendation Systems
- 2023 · Diffurec: A diffusion model for sequential recommendation
- 2023 · Online Distillation-enhanced Multi-modal Transformer for Sequential Recommendation
- 2019 · Neural news recommendation with attentive multi-view learning
- 2019 · Deep session interest network for click-through rate prediction

**首稿**　区分用户短时会话和长期兴趣，在点击预测前利用不同模态的一致性去除偶发点击噪声。

**对照**　等历史长度对照随机删行为及固定融合，分别考查意图改变和误触。

**揭题**　[Diffusion-based Multi-modal Synergy Interest Network for Click-through Rate Prediction](https://doi.org/10.1145/3726302.3729949) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=e2ef524fbf3d9fe611d5a8e90fefdc9c)

多模态协同表示、扩散建模和动态融合用于点击预测。使用了多模态信息，缺协同信息的独立表示。

<a id="case-45"></a>
## 45 · re-ranking · C

背景线索为 efficiency。

- 2021 · Simam: A simple, parameter-free attention module for convolutional neural networks
- 2017 · Deep & cross network for ad click predictions
- 2011 · Deep sparse rectifier neural networks
- 2021 · Dcn v2: Improved deep & cross network and practical lessons for web-scale learning to rank systems
- 2023 · Simple parameter-free self-attention approximation

**首稿**　把列表内交互压缩为一次全局统计，再按候选相对分布的偏离程度校正原始分数，避免全对注意力。

**对照**　对照独立打分与全列表交互，扫描列表长度，测质量和延迟。

**揭题**　[A Learnable Fully Interacted Two-Tower Model for Pre-Ranking System](https://doi.org/10.1145/3726302.3729881) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=41f1f19176d383480afa65d325c06ed0)

预排序中元查询与轻量相似度评分实现双塔交互。混淆列表内交互和两塔间交互。

<a id="case-46"></a>
## 46 · agents · B

背景线索为 personalized / financial / conversational。

- 2005 · User evaluation of a conversational recommender system
- 2016 · Recommender systems meet finance: a literature review
- 2006 · The effects of personalization and familiarity on trust and adoption of recommendation agents
- 2016 · When does web-based personalization really work? The distinction between actual personalization and perceived personalization
- 2023 · Trusting automation: Designing for responsivity and resilience

**首稿**　交叉改变财务建议是否真正使用个人资料和界面是否显示个性化提示，区分可信度与感知个性化。

**对照**　固定建议质量，加入少量明显错误案例，用正确采纳与错误拒绝衡量信任校准。

**揭题**　[Are Generative AI Agents Effective Personalized Financial Advisors?](https://doi.org/10.1145/3726302.3729897) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=4b6538a44a1dfdc2b83477cd76dee98e)

以用户实验比较人类和生成式顾问在偏好提取与冲突处理中的表现。关注信任感知，缺人类对照与偏好冲突。

<a id="case-47"></a>
## 47 · dialogue · B

背景线索为 multimodal / dialogue。

- 2023 · Video-chatgpt: Towards detailed video understanding via large vision and language models
- 2023 · Multi-source Semantic Graph-based Multimodal Sarcasm Explanation Generation. 2023 ACL (Jun
- 2004 · Rouge: A package for automatic evaluation of summaries
- 2002 · Bleu: a method for automatic evaluation of machine translation
- 2023 · Is chatgpt equipped with emotional dialogue capabilities? arXiv preprint arXiv:2304.09582

**首稿**　用对话历史预测应有情绪，再定位语气或画面与字面意思的不一致，生成带证据的反讽解释。

**对照**　交叉屏蔽音频、画面和历史，比较人工判断的解释充分性。

**揭题**　[Incorporating Communication Style and Interaction of Speakers for Sarcasm Explanation in Dialogue](https://doi.org/10.1145/3726302.3730006) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=cfecdb276f634854f3ef915e2e980c31)

以说话风格、说话者关系和多模态线索解释反讽。抓住反讽解释，遗漏个体表达基线和人物关系。

<a id="case-48"></a>
## 48 · retrieval · B

背景线索为 video / dialogue。

- 2021 · Dual encoding for video retrieval by text
- 2023 · Clip-vip: Adapting pre-trained image-text model to video-language alignment
- 2023 · Video-llama: An instruction-tuned audio-visual language model for video understanding
- 2023 · Bic-net: Learning efficient spatio-temporal relation for text-video retrieval
- 2023 · Videochat: Chat-centric video understanding

**首稿**　将多轮对话的新增约束映射到视频时间片，保留满足历轮条件的片段后再做视频排序。

**对照**　固定帧预算，比较只用末轮与拼接全部历史，单测指代变化和条件撤销。

**揭题**　[IVCR-200K: A Large-Scale Multi-turn Dialogue Benchmark for Interactive Video Corpus Retrieval](https://doi.org/10.1145/3726302.3730015) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=fec8d47d412bcbeece3d9128ae855a7a)

构造多轮交互式视频库检索任务及双语数据集。任务接近，贡献为基准构造，未提出数据协议。

<a id="case-49"></a>
## 49 · dialogue · B

背景线索为 dialogue / llms / large language models。

- 2022 · Training language models to follow instructions with human feedback. Advances in neural information processing systems, 35:27730-27744
- 2022 · Chain-of-thought prompting elicits reasoning in large language models. Advances in neural information processing systems, 35:24824-24837
- 2023 · Bianque-1.0: Improving the question ability of medical chat model
- 2023 · Huatuo-26m, a large-scale Chinese medical QA dataset

**首稿**　从中文医疗问答重构缺少关键症状的对话，训练模型先追问能区分候选解释的字段再回答。

**对照**　在去标识化模拟案例上比较固定问卷与主动追问，用盲评衡量遗漏信息。

**揭题**　[Ask and Retrieve Knowledge: Towards Proactive Asking with Imperfect Information in Medical Multi-turn Dialogues](https://doi.org/10.1145/3726302.3729898) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=ca9c267dad0305d1a6308d2a0cf1c39c)

先取知识再决定追问或停止，结合路径训练和提问效用。捕捉主动追问，未推导知识检索与停止学习。

<a id="case-50"></a>
## 50 · recommender systems · B

背景线索为 recommender systems。

- 2023 · Poisoning GNN-based recommender systems with generative surrogate-based attacks
- 2021 · Zero-shot recommender systems
- 2021 · Ready for emerging threats to recommender systems? A graph convolution-based generative shilling attack
- 2023 · Recommender ai agent: Integrating large language models for interactive recommendations
- 2019 · Text classification algorithms: A survey

**首稿**　将用户确认过的稳定偏好与临时交互分开，测推荐智能体对异常历史的依赖及纠错能力。

**对照**　用固定离线记录对照原始历史与已确认摘要，比较干净数据误差和异常数据恢复。

**揭题**　[ID-Free Not Risk-Free: LLM-Powered Agents Unveil Risks in ID-Free Recommender Systems](https://doi.org/10.1145/3726302.3730003) · [大会摘要](https://sigir2025.dei.unipd.it/detailed-program/paper?paper=788d986905533aba051261497ecffcbb)

检验无编号推荐系统的文本依赖风险与异常文本检测。关注异常输入，未定位物品文本替代编号的可靠性边界。
