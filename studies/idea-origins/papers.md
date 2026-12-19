# 50 条选题的起点和关键推理

按用户两批材料的顺序编号。链接指向候选原文。用摘要和题名做人工编码，作者列取第一作者或团队。第 50 项按期刊版匹配，另见[同作者早期相关工作](https://arxiv.org/abs/2508.05398)。描述性标题与正式论文的对应关系按作者、主题和方法判断，未独立核对全部单位及版本。

“切入点”和“关键一步”是根据公开材料重构的研究逻辑。它们不代表作者实际构思顺序。每篇只标一个主类别，边界可重叠。末列是对现有工具和技能的人工判断，没有给模型打成功率分数。文中的“缺”表示没有发现相应的专门生成步骤。

|编号|论文|主类|切入点|关键一步|对 VeriLoop 的判断|
|---:|---|---|---|---|---|
|1|[Recursive Dense Retrieval](https://arxiv.org/abs/2612.18472) · Justus-Jonas Erker|迁移|单跳、多跳各自训练，但每步都要决定下一次查什么|把目标和已见证据编码成下一次查询，递归展开|迁移视角可提示，缺检索树及读出设计|
|2|[Removing Position Bias in Decision Models](https://arxiv.org/abs/2612.17970) · Delip Rao|机制|同一道题换序后选择改变|检查注意力之外的循环状态是否泄露位置|能提换序对照，缺跨层信息流分析|
|3|[BlitzRank++ with Decision Models: Effective Reranking at Lower Cost](https://arxiv.org/abs/2612.22833) · Sahel Sharifymoghaddam|系统|低价决策模型可比较候选，但局部判断会冲突|联动子集调度、分差与解环|能提低价替代，缺调度算法|
|4|[TopoSID: Topological Pairwise Alignment for Semantic ID in Generative Recommendation](https://arxiv.org/abs/2612.20909) · Sirui Chen|机制|逐项重建好不保证物品间关系保存|以图上的成对关系约束离散编号|能提目标错位，缺拓扑约束|
|5|[Rethinking Vector Search in Databases with Local Indexes](https://arxiv.org/abs/2612.21906) · Leonardo Kuffo|系统|外挂向量索引难利用数据库已有分区|按行组建立局部索引并复用数据库执行能力|需识别存储与执行边界|
|6|[Valen-Decision-1.5 Technical Report](https://arxiv.org/abs/2612.19976) · Valen-Team|系统|同一多模态状态被多个决策反复读取|共享状态，一次前向同时回答和定位|缺共享计算与视觉头设计|
|7|[Query Likelihood, Three Decades Later](https://arxiv.org/abs/2612.25077) · Nour Jedidi|迁移|旧检索框架落后，可能受制于当年的概率估计器|保持无监督定义，用现代预训练模型重估查询似然|迁移视角较贴合，需旧方法知识|
|8|[What If Recommender Systems Were Circuits?](https://arxiv.org/abs/2612.22996) · Matteo Attimonelli|机制|点积模型训练常依赖负采样|换成可做精确概率推断的交互头|缺概率电路和归一化推导|
|9|[jina-decision-v1: Efficient Decisions from a Token the Language Model Never Generates](https://arxiv.org/abs/2612.23866) · Antonis Krasakis|系统|封闭选项决策为何还要解码文本|把回答改为标记与直接打分|缺模型接口重设计|
|10|[STOP: Sparse Task-Orthogonal Projections for Controlled Sharing in Multi-Task Recommendation](https://arxiv.org/abs/2612.27439) · Yiming Che|机制|共享嵌入与稠密门控都可能引入任务干扰|分离梯度路径，分别约束投影和门控|缺梯度路径分析|
|11|[OmniDeBERTa: Replacing Modality Towers with One Efficient Encoder that Embeds, Decides and Writes across Text, Images and Speech](https://arxiv.org/abs/2612.11176) · Mykhailo Shtopko|系统|多模态独立塔重复维护计算主干|以多塔教师训练共享编码器与模态专家|需蒸馏与架构设计|
|12|[BAD: Backtracking Autoregressive Decoding in Generative Recommendation](https://arxiv.org/abs/2612.07775) · Zhe Li|机制|错误前缀会让正确物品永久不可达|估计回退机会，允许改写已做决定|能提分步诊断，缺回退解码器|
|13|[Loop2Vec: Depth-Recurrent LLMs as Reasoning Retrievers](https://arxiv.org/abs/2612.07682) · Jakob Sturm|迁移|推理型检索需要多步计算，生成推理文本很贵|把深度循环用作检索器的隐式计算|能提迁移，缺训练配方|
|14|[RecScale: Stack Less, Loop More for Parameter-Efficient Scaling in Sequential Recommendation](https://arxiv.org/abs/2612.12107) · Yuqing Liu|迁移|更深序列模型同时增加计算和参数|循环共享主块，保留深度特有的低秩变化|迁移可提示，缺参数分解|
|15|[ParetoPush: Expanding the Accuracy-Efficiency Frontier of Search Agents Beyond Their Natural Rollouts](https://arxiv.org/abs/2612.14034) · Ruiying Peng|评测|只看最终答案掩盖同一路径中间的高点|沿轨迹测正确答案置信度并设计奖励|能提中途停止，缺逐步观测和奖励|
|16|[Can Coding Agents Build Search Engines?](https://arxiv.org/abs/2612.16984) · Jianlyu Chen|基准|完成一个代码片段不代表能交付搜索系统|构造端到端搜索建设和优化任务|缺真实任务与验收器|
|17|[PAT: Popularity-Aware Tokenization for Generative Recommendation](https://arxiv.org/abs/2612.08742) · Yue Pan|机制|物品流行度偏差可能在编码阶段已经形成|沿物品到词元频率追踪偏差并改量化目标|缺跨粒度分布诊断|
|18|[MaxSim Is Not One Function: LIRK-Bench, a Benchmark of CPU Late-Interaction Kernels for ColBERT-Style Reranking](https://arxiv.org/abs/2612.13986) · Marko Sladojevic|评测|多个实现同名却可能计算不同分数|先按各自定义验证数值，再比较速度|可提可比性检查，缺数值参考实现|
|19|[More Than a Match: State-Informed Attention for Unified Ranking](https://arxiv.org/abs/2612.10205) · Yuwen Hao|机制|匹配程度和当前情境下的重要性混用|增设受状态控制的注意力分数修正|缺分数分解与结构设计|
|20|[Omni2Vec: From Omni-Modal Language Models to Unified Embeddings](https://arxiv.org/abs/2612.09747) · Xuan Lu|系统|全模态生成模型已有统一输入，开放嵌入训练仍不足|用公开数据把生成骨干改为统一嵌入模型|缺多模态数据与训练工程|
|21|[What Makes Decoder-Based Sentence Embeddings Strong? Rethinking Encoder and Decoder Architectures for Sentence Embeddings](https://arxiv.org/abs/2611.41554) · Tatsuki Okada|评测|编码器和解码器的比较混入预训练规模|配平参数、分词、数据和训练流程|能提示混杂，需逐项构造匹配对照|
|22|[Decision Models as Rerankers: Matching Commercial Rerank APIs at a Fraction of the Cost](https://arxiv.org/abs/2611.35121) · Jakob Gruber|迁移|重排只需要相关性判断，商用接口成本高|把决策模型当相关性评分器，核对成本效果|决策与迁移视角较贴合|
|23|[Codebook-Based Semantic IDs in Generative Recommendation: Enabling Interface, Emerging Bottleneck](https://arxiv.org/abs/2611.40864) · Danil Gusak|评测|一个离散编号同时承担相似性、身份和抗漂移|拆分接口成功与身份表示失效的条件|能提适用边界，缺失效分类|
|24|[Does Positional Encoding Matter for Semantic ID-based Generative Recommendation?](https://arxiv.org/abs/2611.40349) · Yuqing Liu|机制|展平序列混合了交互顺序和物品内层级|分开改变两种位置编码|需识别嵌套的两种顺序|
|25|[Clipstral: Image, Video, and Multilingual Text Embedder](https://arxiv.org/abs/2611.40240) · Umberto Tomasini|系统|紧凑编码器难同时覆盖长文本、多语和视频|构建统一双编码器并跨模态检验|缺多目标训练配方|
|26|[OpenEmbed: A Family of Frontier Multimodal Embedding Models with Open Data, Code, and Weights](https://arxiv.org/abs/2612.02432) · Yanqing Liu|基准|模型权重可用不代表训练过程可复核|共同释放模型、数据和训练流程|缺开放数据工程|
|27|[Aligning Where It Matters: Critical-Branch Preference Optimization for LLM-based Generative Recommendation](https://arxiv.org/abs/2612.01649) · Ruifeng Ren|机制|预训练收益是否均匀分布在编号各层|按前缀层级诊断并调整偏好训练位置|缺按层归因和梯度诊断|
|28|[FlashRetrieve: Ultrafast and High-Throughput Sparse Retrieval using GPU Acceleration](https://arxiv.org/abs/2612.04332) · Sean MacAvaney|系统|稀疏检索在 GPU 上受并行负载影响|重新组织精确检索以分配并行工作|缺硬件执行模型|
|29|[AUTOEMBED: Can Coding Agents Train Text Embedding Models?](https://arxiv.org/abs/2612.01133) · Adnan El Assadi|基准|会写训练代码是否等于能在预算内提升嵌入|分开开发和评分数据并限定训练预算|能提留出评估，缺训练环境|
|30|[Nemotron 3.5 Embed and Rerank: Open State-of-the-Art Models for Multimodal and Multilingual Retrieval](https://arxiv.org/abs/2612.02850) · Yauhen Babakhin|系统|文本检索和文档图像检索需要跨语言复用|从文本能力逐阶段扩展到多模态检索和重排|缺分阶段训练工程|
|31|[Search From the Start: Search-Native Pretraining for Language Models](https://arxiv.org/abs/2611.26809) · Kaustubh Ponkshe|迁移|推理时使用检索，预训练时却很少练习|把搜索行为移到普通语料预训练阶段|需沿训练阶段迁移|
|32|[Weight Coding: Evolving Web-Scale Recommenders through Direct Weight Edits with LLM Agents](https://arxiv.org/abs/2611.29613) · Junpeng Hou|迁移|推荐模型更新通常依靠再训练|让编码智能体把权重本身作为可编辑对象|需跨越代码与权重的对象边界|
|33|[Search-RSI: Expanding Search Worlds Along Multimodal Agents' Capability Frontier](https://arxiv.org/abs/2611.27780) · Chengchao Lv|基准|生成的新任务可能没有可检索的答案|任务增长时同步扩充证据世界并验证可达性|能提示数据不足，缺闭环环境|
|34|[Speculative Decoding for Semantic-ID-Based Generative Recommendations](https://arxiv.org/abs/2611.32855) · Harshal A. Chaudhari|系统|束搜索没有逐请求的精确性保证|草拟候选、批量核分、界定未展开前缀|缺上界与正确性证明|
|35|[The abc index: Exact Retrieval for Learned Sparse Representations](https://arxiv.org/abs/2611.28555) · Rossano Venturini|迁移|学习稀疏向量改变了经典倒排算法的工作负载|重新组合传统剪枝、压缩和排序技术|迁移视角可提示，缺索引设计|
|36|[LazUnirec: Unifying Retrieval and Ranking in Multi-scenario Industrial Recommendation](https://arxiv.org/abs/2611.32590) · Xiaodong Li|机制|多场景召回与排序联合训练可能梯度冲突|区分共享和私有部分并协调更新方向|缺多任务优化分析|
|37|[ModernELECTRA: Replaced-Token Detection with Boundary-Window Reconstruction for Compact Encoders that Classify and Embed](https://arxiv.org/abs/2611.31495) · Mykhailo Shtopko|机制|替换检测不需要保留精确词元信息|补上边界窗口重建，检验表示质量|缺损失函数的信息需求分析|
|38|[SOARS: System One Assisted Reranking for Agentic Search](https://arxiv.org/abs/2611.32917) · Amin Bigdeli|迁移|深度搜索每轮重复付出重排成本|把快速相关性判定嵌入循环内部|可提方法迁移，缺逐轮调度|
|39|[PROSPER: LLMs as Sparse Retrievers for First-Stage Product Search](https://arxiv.org/abs/2611.28645) · Hongru Song|迁移|短商品查询需要扩词，又不能破坏品牌和型号|结合语言模型语义信息与稀疏字面匹配|能提语义与字面对照|
|40|[BRAG: Bayesian Retrieval Augmented Generation](https://arxiv.org/abs/2611.31656) · Javier Movellan|机制|相似度没有直接表示某个片段被使用的价值|建立查询生成与使用反馈的概率模型|缺概率模型推导|
|41|[Embeddings vs. Grep: Rethinking the Dense Advantage in Code Search](https://arxiv.org/abs/2611.20455) · Siqiao Xue|评测|公开榜单和代码智能体常用的搜索工具不一致|在真实仓库按查询来源比较稠密与字面搜索|矛盾与边界视角较贴合|
|42|[Better Rankers, Worse Retrievers: The Hidden Cost of RL Post-Training in Generative Recommendation](https://arxiv.org/abs/2611.22838) · Yuheng Chen|评测|训练后头部排名变好可能掩盖大候选集召回损失|扫描截断深度，再追踪负优势来自哪些样本|已有多指标筛查，缺负优势归因|
|43|[Deal With It: On Better Schedules for Listwise Reranking](https://arxiv.org/abs/2611.22392) · Benjamin Clavié|系统|分块时每组固定名额可能提前淘汰好文档|用原排名轮流发牌并分析淘汰风险|缺配额约束与理论分析|
|44|[KVUse: Reusable-KV User Memory for Efficient LLM Recommenders](https://arxiv.org/abs/2611.21920) · Xin Guo|系统|同一用户画像被重复编码|把画像存为可复用的注意力缓存|需跟踪可复用状态|
|45|[RAG in a Trenchcoat: When Minimal Memory Is Enough for Agentic Systems, and When It Isn't](https://arxiv.org/abs/2611.22179) · Jingyu Liu|评测|复杂记忆可能只在特定任务上必要|匹配阅读器后比较极简方案，另测行动任务|简单基线与边界视角较贴合|
|46|[Jetriever: Shifting Agent Memory Retrieval from Similarity to Utility](https://arxiv.org/abs/2611.21478) · Ruizhe Li|机制|相关经历未必能帮助这次决定|按对答案的用途打分并拆分召回和排序|能提效用替代，缺打分机制|
|47|[LQ-Rec: Late Quantization for Sequential Recommendation](https://arxiv.org/abs/2611.25256) · Satoshi Koide|机制|长离散编号同时影响量化精度和序列建模|将离散化推迟到物品输出端，拆分误差|缺算子移位和误差分解|
|48|[When Does Reusing Layers Help Multimodal Embeddings?](https://arxiv.org/abs/2611.19827) · Zhizhang Hu|评测|多执行一遍得到提升不代表查询改变了图像特征|区分是否使用额外计算、信息可达及实际收益|能提对照，缺可达性证明|
|49|[StreamEmbed: Real-Time Indexing from Pixels for Screenshot Retrieval](https://arxiv.org/abs/2611.18516) · Dayoon Ko|系统|相邻屏幕帧大部分像素不变|只更新变化部分的视觉表示|缺增量计算设计|
|50|[On Sampling Reliability in Offline Recommender Evaluation](https://doi.org/10.1145/3862855) · Bruno L. Pereira|评测|在固定日志上选采样策略可能掩盖曝光偏差|联合改变曝光过程和离线采样并对照完整数据|能提分组比较，缺联合干预设计|

