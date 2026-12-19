# 用 SIGIR 2025 练习从背景推导方法

[第五批历史先例与二次机制检索试验](history/README.md) · [第四批 50 篇短文同篇幅试验](transfer/README.md) · [检索标注成本小实验](transfer/pilot/README.md) · [第三批同题生成与匿名比较](paired/README.md) · [第一批 50 篇逐题记录](cases.md) · [第二批 50 篇逐题记录](second-cases.md) · [50 道迁移练习](exercises.tsv) · [第一批来源](sources.json) · [第二批来源](second-sources.json)

**最值得改的是从问题到技术操作的推理。** 第二批有 29 个方案停在相近问题或局部想法上。例如看到编码器只保留首词向量，我们提出给其他词加训练监督。原论文则让中间层逐步缩短序列，直接消除计算开销。应该先问被浪费的是计算、信息还是训练信号，再选择干预位置。[第 27 题](second-cases.md#case-27)

## 试跑结果

| 作答时可见的线索 | 题数 | A 核心操作接近 | B 同问题或局部接近 | C 偏题 |
|---|---:|---:|---:|---:|
| 第一批开发题，任务词与旧引文 | 10 | 0 | 8 | 2 |
| 第一批后续，另有场景词 | 40 | 4 | 24 | 12 |
| 第二批，有自动截取的摘要开头 | 41 | 13 | 24 | 4 |
| 第二批，无合格摘要开头 | 9 | 0 | 5 | 4 |

第二批整体为 13 / 29 / 8。A 要求任务与关键机制同时接近，允许实现细节不同。例如[共同参照物校准打分](second-cases.md#case-37)、[测试时序列增强](second-cases.md#case-20)、[意图条件下生成对比视图](second-cases.md#case-5)。更保守的判断应同时看到[精确剪枝的保证缺失](second-cases.md#case-4)、[优化目标选错](second-cases.md#case-43)和[误把规模研究当建模题](second-cases.md#case-17)。

同一助手生成并根据大会摘要自评，未独立审稿或验证技术贡献、实验强度和新颖性。局部相似不能算作完整重现。两批使用不同论文、方向比例和背景长度，没有同题基线，不能用分差证明技能效果。重合度低的独立解法也可能有价值。上述成绩不能证明研究质量已达到 SIGIR 水平。

## 如何练习

~~~sh
python studies/sigir25/drill.py --help
python studies/sigir25/drill.py timing
# 保存自己的方案、反例和实验，再查看练习参考
python studies/sigir25/drill.py timing --reveal
~~~

先写谁要做什么决定、观察来自哪里、最终要交付什么、哪项资源最稀缺。用最小输入证明原方案的不足。独立尝试改表示、信息载体、操作时机或监督来源，选择最直接改变失败条件的方案。最后加一个不需要新模型的强对照。练习从第二批题目的差距重构，答案是迁移练习，不归属于原论文。现在两批均为开发材料。

一个实做案例把推荐中的抽样偏差与检索中的提前停止联系起来。只复核旧失败会把 2Wiki 的赢家选反。旧策略成功提供了可利用的集合约束。在固定归档次序下，按新输出是否变化做筛选需复查 416 道旧成功题才能判定赢家，加入集合包含关系后需 76 道。[推导、复算和限制](../link-transfer/commitment/transfer.md) 这项探索早于两批 SIGIR 练习，不作为本轮效果证据。

## 来源及隔离边界

从 [SIGIR 2025 正式长文名单](https://sigir2025.dei.unipd.it/accepted-papers.html#full-papers)的 239 条记录与[大会日程数据](https://sigir2025.dei.unipd.it/detailed-program/rest/papers)按题名匹配，按正则归入六组，依 DOI 哈希排序取样。排除了开头和检索中注意到的若干题目。两批 DOI 与官方序号均无重叠。主题是粗筛，含视频检索、图搜索和跨模态应用等邻近方向。真正的递归自改进并不多，涉及智能体不代表研究了 RSI。第一批第 34 题的 product search 词来自 inner product search，不能据此认定是商品搜索。

作答助手没有把目标题名或完整摘要作为生成输入。自动筛选会接触目标文档，第一批任务词来自题名白名单，后 40 题还用到题名和摘要首句中的场景词。引用由作者事后选择，按 [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) 的年份字段筛到 2023 年，可能含噪声或不完整条目。第一批第 27、49 题修正了误解析的作者或会议名，第 42 题由引用 DOI 补查。第二批第 48 题没有可提取的旧引文。第二批生成时只显示每条引文的前 75 字符。

第二批的摘要前缀来自目标作者，最多三句、650 字符，正则遇到常见方法披露用语即停。即使没有直接给出答案，问题也可能已被定位。例如第 1 题明示欧氏空间的局限，旧引文标题提到双曲网络。第 16 题的引文直接提示架构搜索。第 19 题已指出分开训练的问题。这些只能说明在强提示下能否构造方案。模型记忆、先前浏览与引用选择带来的泄漏无法排除。两个阶段的首稿在各自揭题前记录 SHA-256，本地记录不提供独立时间证明。没有调用外部审稿模型。

## 复算

~~~sh
python studies/sigir25/verify.py
work=$(mktemp -d)
curl -fsSL https://sigir2025.dei.unipd.it/accepted-papers.html -o "$work/list.html"
curl -fsSL https://sigir2025.dei.unipd.it/detailed-program/rest/papers -o "$work/program.json"
python studies/sigir25/verify.py --official "$work/list.html" "$work/program.json"
~~~

离线检查只用标准库。官方复核需要 Beautiful Soup，核对两批抽样、题名、DOI、序号、官方摘要和第二批前缀的 SHA-256。网页改动可能导致失败。源文件散列分别为 `222fbf267f7bc132401a7e8252139cdf98b6072b0b2ce1c77312f3081395c56f` 和 `b6f07b651c48fcc16bb863c2b76cfe89e81a49f255f8ac4b8964eaed5dcb929a`。后续重新出题应由独立人员保存目标和评分表，给生成者只读的背景包。

从仓库根目录运行以下命令可在临时目录重做背景包。命令沿用上一段的 work 环境，读取公开引用元数据。仅组织者运行，避免把含解法的文件提供给生成者。作答是人工推导，脚本不重造首稿。

~~~sh
src="$PWD/studies/sigir25"
python "$src/prepare.py" "$work/list.html" "$work/program.json" "$work/key1"
python "$src/round2.py" "$work/list.html" "$work/program.json" "$work/key2"
python "$src/fetch_refs.py" "$work/key1" "$work/refs"
python "$src/fetch_refs.py" "$work/key2" "$work/refs"
python "$src/extra_refs.py" "$work/key1" "$work/refs"
(
  cd "$work" || exit 1
  python "$src/background.py" key1 refs > background.json
  python "$src/cues.py" key1 refs > later.json
  python "$src/prompt.py" key2 refs 1 50 > questions.txt
  cmp background.json "$src/background.json"
  cmp later.json "$src/later.json"
  cmp second-background.json "$src/second-background.json"
)
~~~

## 同一背景下比较独立研究价值

第二批另有 50 对匿名比较材料。两侧分别来自冻结的生成方案与事后人工概括的论文方案，只呈现方法陈述。隐藏原题、来源、结果、首稿的附加对照和此前分级。背景用生成者在揭题前写的任务概括，可能使提案占优。文字长度、写作风格和已知方法也可能提示来源。适合筛查值得继续的不同解法，不能证明完整论文同等优秀。

~~~sh
python studies/sigir25/jury.py /tmp/sigir25-new-review
python studies/sigir25/jury.py /tmp/sigir25-new-review --ratings first.json second.json
~~~

组织者保留 private-key.json 和 private-lengths.json，在分发前检查每题篇幅差距。只分发 questions.json 和 ballot.json。每位评审填写不同的 reviewer 代号，逐题说明理由，分别比较问题的重要性、机制的具体程度、可反驳性与实施可行性。可选 left、right、tie、insufficient。无法根据短描述判断时选择 insufficient。评分脚本检查身份字段、问题和答案对应关系，保留每人每维计数，不验证实际独立性。已做[内部换位复评](jury-study/README.md)，50 道题均可用长度识别来源，只用作偏差诊断。尚无外部评审。
