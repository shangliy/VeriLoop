# 从同一背景生成研究思路

[逐题答案、论文和评语](cases.md) · [来源与摘要指纹](sources.json) · [事先方案](plan.md) · [主结果](results.json) · [诊断](diagnostics.json)

**当前最明显的困难是选对技术操作。** 在 50 个相同背景下，两种提示有 38 题都没有达到论文核心机制接近。技能提示的优势主要出现在带对照的长方案中，限长复评未保留偏好优势。这里没有论文录用水平的证据。

## 怎么读结果

从 [SIGIR 2025 正式长文](https://sigir2025.dei.unipd.it/accepted-papers.html#full-papers) 中排除前两批 100 篇，按 [筛选程序](select_set.py) 取 50 篇。题目以推荐和检索为主。输入含由题名映射的任务类别、作者摘要开头和最多三篇早期引文的题名。评审未标出明显明示解法的背景，措辞、选题和模型训练记忆仍可能提示答案。这里考查已有问题下的方法推导，无法代表完全从历史文献独立选题，也不足以推断 RSI 或 Agent 的整体表现。

普通组读 [共同提示](common.txt)，技能组另读 [推导提示](skill.txt)。每组在新上下文中连续回答 50 题，每题一个方法和一个对照。只测试技能中的一段推导指令。生成者按指令限读输入，未做文件系统隔离。两个新评审按分别打乱的左右顺序阅读。机制评审可见大会摘要，A 为问题与机制均接近，B 为仅问题或局部接近，C 为偏离，U 为无法判定。价值评审只见背景与候选，可选平手或无法判定。价值比较双方均是模型提案。各轮属同一模型系列的内部评审，具体部署版本未知，无法排除同源偏好、文风辨识和批次效应。

| 每轮均为 50 题 | 新方案 A | 当轮普通 A | 价值偏好新方案 | 偏好普通 | 平手 |
|---|---:|---:|---:|---:|---:|
| 首轮推导 | 11 | 9 | 21 | 1 | 28 |
| [只评方法，隐藏对照](method.json) | 未复评 | 未复评 | 11 | 2 | 37 |
| [强制更换假设](alt-results.json) | 4 | 11 | 11 | 20 | 19 |
| [限制每个字段长度](short-results.json) | 12 | 11 | 7 | 7 | 36 |

- 主试验两组共同 A 有 8 题。技能独有 [15](cases.md#case-15)、[17](cases.md#case-17)、[42](cases.md#case-42)，普通独有 [23](cases.md#case-23)。第 17 题从手选替换位置推进到学习编辑器，但没有推导出原文的三元组损失。A 仍允许细节不同。
- 首轮技能组有 46 题更长，21 个偏好胜例全部更长。隐藏对照后其中 13 个变为平手。限长生成者只看到了各字段上限，平均合计 64.16 字符，普通组 78.02。提示、输出和评审上下文也改变了，无法单独估计长度或对照的作用。
- [追加改写](alternative.md) 允许读取普通稿并增加一次生成，新增 3 个 A、失去 10 个 A。有些稿件提及原方案，可能暴露身份。普通稿跨轮保持原文，替代和限长复评分别有 47 和 48 题与首轮等级一致。不能将一两题的净差解释为可靠改进，也不能在揭题后取多组最优成绩。
- 四组答案与七份评分均保留。每组只有一次批量生成，50 道题不代表 50 次独立重复。全部题目现已用于开发。下一轮应在新来源上事先锁定同一历史时间点、相同字数和计算预算，另请独立评审在看不到来源时直接比较候选与论文方案，并容许不同机制同样有价值。

## 用反例改进第一稿

从仓库根目录运行下列练习。先写出两条规则在相同输入上的预测，再加 `--reveal` 看可执行的小例子。它们是读过答案后的推理练习，未计入生成成绩。

| 命令中的主题 | 来自哪道题 | 需要拆开的概念 |
|---|---|---|
| coordinates | [06](cases.md#case-6) | 本地预测相同与向量可直接相加 |
| assignment | [15](cases.md#case-15) | 随机分配与事后筛选人群 |
| margin | [28](cases.md#case-28) | 已见查询从未命中与任意查询均可删除 |
| cost | [42](cases.md#case-42) | 曝光差距与缩小差距的边际代价 |

~~~sh
python studies/sigir25/challenge.py assignment
python studies/sigir25/challenge.py assignment --reveal
python studies/sigir25/paired/validate.py
~~~

最后一条离线核对稿件、评分方向、长度、摘要统计、报告和跨批来源去重。持有大会列表 HTML、日程数据及引文缓存时，可按下列顺序重新构造材料。按 [上级目录说明](../README.md) 获取大会快照，使用空的工作目录。摘要和评审输入不随仓库分发。哈希用于检查一致性，不能证明时间顺序或独立性。

~~~sh
cd studies/sigir25/paired
work=$(mktemp -d)
python select_set.py "$HTML" "$PROGRAM" "$work/key.json"
python packet.py "$work/key.json" "$REFS" "$work/questions.jsonl"
cp plain.tsv "$work/answer-1.tsv"
cp guided.tsv "$work/answer-2.tsv"
python alternate.py "$work"
python concise_packet.py "$work"
python validate.py "$work"
python report.py --official "$HTML" "$PROGRAM" | cmp - cases.md
~~~
