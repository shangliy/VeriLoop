# 选题复盘与新候选

原稿及逐题数据保留在 [evidence-distance](../../studies/evidence-distance/README.md)。本次停止扩写，复用已有记录检查替代问题。下列判断是内部初筛，未获得独立评审。

| 问题 | 决定 | 最强反对理由与下一步 |
|---|---|---|
| 换检索指标会不会改变赢家 | [停止单独成篇](retired/question.json) | 只观察到同一语料上的两种词法策略。计划内间距实验的置信下界为零。已有工作讨论了[检索部分与全部证据的差异](https://aclanthology.org/2026.findings-emnlp.2222/)及[证据指标对系统选择的作用](https://arxiv.org/abs/2608.26379)。还缺影响实际选择的独立证据。 |
| 补多少份有效标注会改变检索器选择 | [修改后再评](question.json) | 已有[补充缺失相关性标注的研究](https://arxiv.org/abs/2602.06526)。应比较相同预算下，定向复标是否比随机复标更能降低错误选择率。先找能独立判别的完整标注。 |
| 部分证据能否帮助模型决定是否拒答 | 暂缓 | [Sufficient Context](https://arxiv.org/abs/2411.06037) 已研究信息充分性。必须先定义错误作答和拒答的实际代价，再决定是否需要新实验。 |
| 搜索失败记录缺失时，复现者还能否判定模型排名 | 保留为另一方向 | [Show Your Work](https://aclanthology.org/D19-1224/) 已讨论实验预算与模型比较。优先找有失败记录和完整试验历史的公共档案。比较在删除尝试记录后还能否恢复等预算结论，缺少完整历史就停止。 |

## 小检查

固定问题和预测，把第一份可用标注换成所有可用备选集合。表内净增量是邻段策略找全的题数减去 BM25 找全的题数。允许不同标注给出不同的完整证据集合。

| 固定人群 | 题数 | 第一份 | 全部 |
|---|---:|---:|---:|
| 测试集全部 | 1,225 | −29 | −36 |
| 按第一份标注定义的跨段测试题 | 358 | +15 | +8 |
| 按全部标注定义的跨段测试题 | 211 | +8 | +11 |
| 训练集全部 | 1,855 | −73 | −74 |

测试集有 147 题因新增的单段备选退出跨段组，训练集有 5 题。直接比较 +15 和 +11 会同时改变分组和计分规则。固定分组后，两套规则仍选出相同赢家。新增备选只能使单个方法从未命中变成命中，因此逐题胜负无法直接反转，只会通过平局改变净差。上述结果为事后敏感性分析，未模拟真实新增标注成本。

## 回放

~~~sh
python eval/question_review/replay.py | cmp - eval/question_review/pilot.json
python veriloop research -w eval/question_review/retired --check-question --json
python veriloop research -w eval/question_review --check-question --json
~~~

最后两条应分别返回 drop 和 revise，退出码均为 2。详见[选题检查说明](../../docs/RESEARCH_QUESTION.md)。
