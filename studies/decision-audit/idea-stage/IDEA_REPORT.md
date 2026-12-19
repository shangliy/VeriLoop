# 主系统失败时，哪一个备份值得运行？

2026-12-18 · VeriLoop 选题初筛。评审状态见文末。旧稿保持冻结。

## Literature Landscape

- [Show Your Work](https://aclanthology.org/D19-1224/) 已经提出模型选择应考虑调参预算。[缺失分数下的系统评测](https://aclanthology.org/2024.findings-emnlp.688/) 研究了不完整的系统比较。要推进上次的调参问题，必须拿到含失败项的逐次搜索历史。
- [AMLB 论文第 16–17 页](https://jmlr.org/papers/volume25/22-0493/22-0493.pdf) 讨论了常数预测器插补、随机森林的成本和框架崩溃。[作者的结果页](https://openml.github.io/automlbenchmark/results.html) 明确限制版本解释。[2021Q3 归档](https://github.com/PGijsbers/amlb-results/blob/43a87ff4c44f847f5c785ca1c8714c8e9ddfb7f0/data/amlb_2021Q3.csv) 有 26,379 条框架、预算、任务与折的唯一组合，728 条缺失分数且有错误信息。没有内部搜索历史。
- [多版本软件失败](https://ntrs.nasa.gov/citations/19900041359) 和[算法组合的边际贡献](https://www.cs.ubc.ca/~kevinlb/papers/2016-AAAI-portfolio-shapley.pdf) 使“相关失败”和“互补算法”本身都不足以构成创新。[固定边际随机化](https://www.nature.com/articles/ncomms5114) 可用作诊断，须另行验证分层和采样收敛。
- [充分上下文](https://arxiv.org/abs/2411.06037)、[补充缺失相关性标注](https://arxiv.org/abs/2602.06526)及[证据评测的下游价值](https://arxiv.org/abs/2608.26379) 都限制了原检索方向的空间。初筛没有统计引用量或独立复现次数，不能据此称为低复现领域。

## Ranked Ideas

| 优先级 | 问题 | 决策与主要风险 |
|---|---|---|
| 1 | AutoML 备份系统应按平均成功率还是按主系统失败时的成功率选？ | 可做小检验。最强反驳是少数困难任务和估计噪声足以产生表面互补。训练时按任务留一，禁止用同一任务的其他折。 |
| 2 | 不同时间预算下，同一框架的失败能否预警另一预算下的失败？ | 备选。必须超过只知道任务难度的预测；共享任务不能当作独立重复。 |
| 3 | 哪些问题值得优先追加证据标注？ | [已有回放](../../../eval/question_review/README.md) 中固定问题组没有改变赢家，暂缓。 |
| 4 | 失败调参记录缺失时，还能否恢复等预算排名？ | 现有档案未保留完整内部尝试，停止。 |
| 5 | 片段不完整能否作为自动拒答标准？ | 缺少独立读者结果与错误代价模型，暂缓。 |

## Novelty Verification

Candidate under review. Fix each primary AutoML framework in turn. Use other datasets to choose one backup minimizing either unconditional failures or coincident failures with this primary. Replay whether either system returned a finite score on each held-out fold. Both policies allow a separate job at the same budget only if the first failed. Evaluate decision changes on unseen tasks and ask if gains survive conditioning on dataset difficulty. This is coverage of an offline portfolio, not evidence that sequential retries meet a deadline or improve accuracy. Reject a novelty claim based only on correlation or portfolio diversity.

初审意见为 PROCEED WITH CAUTION，仅限试验。[SATzilla §3.6](https://arxiv.org/pdf/1111.2249#page=14) 已在预求解和特征计算失败的条件下选择备份。保留的研究问题仅限“在未见过的 AutoML 任务上，知道主系统身份能比知道任务难度多救回多少次失败”。初审未返回确切模型身份，无法签发新颖性回执。

## External Critical Review

反方提出，擅长困难任务的备份可以对任何主系统都有效。折内置换无法排除该解释。新增困难度对照，在同一个训练折中按其余七个系统的失败比例为候选者的失败加权，排除主系统和候选者本身。若该对照持平或更好，就放弃主系统特异互补性的主张。

裁定（adjudication）为 ABANDON。1 小时没有提升空间；4 小时 4 胜 18 负，净收益为正的任务数为零。57 次未能救回的记录来自两个任务。预先选择固定系统的反事实只是事后敏感性检查，不应宣称更优。

## Replacement candidate

After an AutoML software upgrade, which formerly green dataset tests should a maintainer rerun first? Predict new job failures in 2023Q2 from failures of other frameworks on the same dataset in 2021Q3. Fix a 10% per-framework test quota on complete one-hour ten-fold datasets with ten historical successes in the focal system. Compare with prioritizing the same system's slowest historical tasks and random choice. Also compare with the same framework's four-hour failure history. The core question is whether peer failures are more useful than the focal system's own warning signals. Same tasks across releases, no new-task or causal version claims.

第二轮查新 PROCEED WITH CAUTION。[Arrieta §8.2](https://ebiltegia.mondragon.edu/bitstream/handle/20.500.11984/1124/Tesis%20Arrieta%20Marcos%20Aitor.pdf?isAllowed=y&sequence=1#page=185) 已考虑关联产品测试历史，[RETECS](https://arxiv.org/abs/1811.04122) 使用历史表现与时长。独立框架之间是否有额外信息需要组合对照。审阅者自报 GPT-6 Codex 家族，具体部署标识未知，保留临时意见。

## 两次筛选的结果

**两项选择规则都停止。** 以下是历史结果的离线重放，未重新训练原作者模型。两项方案分别在读到对应结果之前写入本地文件，均未外部预注册。

### 试验一 · 哪个备份能在主系统失败时交付结果？

使用 2021Q3 两个时间预算共有的 103 个完整任务、9 个系统和每任务 10 折。排除缺一条记录的 189355。每次拿出一个任务，完全用其他任务选择备份。成功仅指能返回有限分数，无法证明可在原时限内交付或预测准确。每个备份有单独的预算。按主系统失败的折计数，多个系统可能共享同一任务，不能当作独立样本。

| 单次预算 | 主系统失败 | 平时最少失败的备份仍失败 | 按共同失败率选仍失败 | 按其他系统难度选仍失败 |
|---|---:|---:|---:|---:|
| 1 小时 | 240 | 0 | 0 | 0 |
| 4 小时 | 411 | 57 | 71 | 88 |

1 小时下首选系统无失败，选择没有改动。4 小时下条件策略改变了 154 个失败场景，救回 4 次、丢掉 18 次。事先要求 1 小时至少提高 2 个百分点、至少 5 个任务净改善，并在 4 小时仍有净收益。均未达到。

**57 次未救回从哪里来？** 任务 360112 贡献 46 次，360975 贡献 11 次。在前者留出后，H2O 的 10 次失败全部从训练记录消失。该系统被选为备份，产生 45 次遗漏。保留任务内失败次数、打乱折对应关系后的期望是 57.4 次。不能据此断言同折的软件错误有共同原因。事后固定 AutoGluon 为备份，主系统为 AutoGluon 时换用 autosklearn，遗漏降至 16 次。这个比较看过结果，仅说明选择方式影响很大。直接移除留出任务、重新统计的脚本已核对全部 1,854 次策略决策。

### 试验二 · 升级后，先重测哪些过去一直成功的任务？

使用同一仓库的 [2023Q2 原始记录](https://github.com/PGijsbers/amlb-results/blob/43a87ff4c44f847f5c785ca1c8714c8e9ddfb7f0/data/amlb_2023Q2.csv)。任务沿用旧版本，不能据此宣称对新任务泛化。排除两个存在重复键的框架和一个没有新版记录的框架。每个“系统 × 任务”旧版 1 小时下 10 折必须全部成功，新版任一折失败记为一组失败。6 个系统共 573 组，其中 34 组在新版出现失败；各系统向上取整抽 10%，共 59 组。按同分均匀抽取计算期望，表中小数是期望命中数。

| 只用旧记录排序 | 找到的新失败组数 |
|---|---:|
| 随机 | 3.44 |
| 其他框架的失败数 | 3.67 |
| 其他框架平均时长 | 6.00 |
| 本框架最大时长 | 6.00 |
| 本框架 4 小时失败数 | 7.29 |
| 先看本框架 4 小时失败，再看时长 | 9.00 |
| 在上述两项之间插入其他框架失败数 | 7.00 |

规则要求比最佳单一对照至少多找到 2 组，且在至少 3 个系统上严格获胜。其他框架的失败数没有在任何一个系统上超过本框架 4 小时记录。评审裁定 ABANDON。34 组中 31 组来自 GAMA 和 TPOT。评审曾认为组合规则相对时长的全部收益来自 TPOT，逐项核对后纠正为 GAMA、mljar、TPOT 各增加 1 组。组合规则的收益不能单独归给长预算，它同时采用了时长来打破平局。

## Eliminated Ideas

放弃主系统与备份的条件选择规则，放弃以其他框架的失败记录优先排序。保留两项反例。打开新方向前先找独立数据，不在同一批结果上改阈值。

## Refined Proposal

**待筛问题：花额外算力做压力测试，能否比直接多跑几组常规回归测试更早发现真实故障？** 将已有长预算记录和需要付费生成记录的情境分开。先确定独立版本、故障分类和真实计算成本能否取得。详见[决策草案](../refine-logs/FINAL_PROPOSAL.md)。未批准全量实验。

## 审阅边界

按仓库技能，查新、反方、裁定及替代问题评审均在独立上下文执行。路由默认请求 gpt-6-astra，实际使用宿主继承的 Codex 审阅者，未获可核验的跨模型身份。两次科学评审均否决候选。没有记录正式接受。下方 BLOCKED 表示未取得完整批准，不影响上面的原始回放。

<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:START -->
## Evidence Gate
**Status:** BLOCKED

The workflow is not complete. Required stage evidence is missing:
- BLOCKED: novelty-check review evidence missing (status=done)
- BLOCKED: research-review review evidence missing (status=done)
<!-- ARIS_IDEA_DISCOVERY_EVIDENCE_GATE:END -->
