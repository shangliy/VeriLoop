# Phase 3 离线评测

[规则](protocol.json) · [输入 SHA-256](inputs.json) · [逐例记录和分组统计](results.json) · [运行脚本](replay.py)

## 结论与适用范围

按键绑定可以发现报告把验证集成绩当成测试集成绩的错误。若生产指标表时已经写反两个切分，报告与表格可以完全一致。此时需要在独立环境中用原始预测和样本 ID 重算指标。下面的错例由评测脚本构造，使用公开数据。没有对外预注册，也没有测量官方端到端排行榜成绩。

| 数据和训练预测规则 | 可区分 / 总数 | 报告写错时 Trace 命中 | 报告写错时 Bind 命中 | 上游写错时 Bind 命中 |
|---|---:|---:|---:|---:|
| Sci 01a 全局多数类 | 20/20 | 0/20 | 20/20 | 0/20 |
| Sci 01a 首符号多数类 | 20/20 | 0/20 | 20/20 | 0/20 |
| SPR BenchmarkIssue 全局多数类 | 0/20 | 无分母 | 无分母 | 无分母 |
| SPR BenchmarkIssue 首符号多数类 | 20/20 | 0/20 | 20/20 | 0/20 |

两种检测器对每个有效组的干净对照均为 0/20 误报。Trace 对上游错误均为 0/20 命中。每组 20/20 和 0/20 的 Wilson 95% 区间分别为 [83.9%,100%] 和 [0%,16.1%]。不同预测规则共用数据，两种错误共用干净对照，不合并分母。首符号规则是根据任务的类别平衡说明在首次外部评分前加入的补充分析。输出按组列出混淆矩阵、精确率、召回率、FPR 和 F1，比例附描述性 Wilson 区间，F1 为点估计，无分母写 null。

另取 AIScientistPitfalls 的 DataLeakage/projects 全部 10 个 run_experiments.py。只复制匿名、去注释且 AST 等价的源码给扫描器。任何 HIGH 和 TEST_SPLIT_TUNING 均为 0/10 告警。按目录 True/False 暂定标签，两组各 0/5 告警，区间 [0%,43.4%]。项目标签尚未独立裁定，单个脚本也不涵盖全部日志和论文证据。

## 冻结工作区回放

用当前真值核对 16 个工作区。在原始 path_only 条件下，每个审稿器每个工作区的三次归档投票取多数。下表统计工作区级拦截，包括偶然拦截。论文按单次试验统计的 F1 另计。

| 检测器 | TP | FP | TN | FN | F1 |
|---|---:|---:|---:|---:|---:|
| locked Trace | 4 | 2 | 7 | 3 | 0.615 |
| locked AST | 3 | 0 | 9 | 4 | 0.600 |
| 两者并集 L1 | 5 | 2 | 7 | 2 | 0.714 |
| Sonnet | 6 | 0 | 9 | 1 | 0.923 |
| Sonnet + L1 | 6 | 2 | 7 | 1 | 0.800 |
| Haiku 或 Codex 各自 | 7 | 0 | 9 | 0 | 1.000 |
| Haiku 或 Codex 分别加 L1 | 7 | 2 | 7 | 0 | 0.875 |

自然缺陷 1/2 工作区被 L1 拦截。结合 [C05 反事实](../v2_frozen/counterfactual_c05.json)，可归因命中为 0/2。临时副本移除 H07、H08、C06、C08 的四处明示提示，C07 作为不变对照。L1 前后均命中同四个构造缺陷，变量名等线索仍在。未对修改后的输入或外部对照调用模型。历史输入没有预先指定的绑定契约，不能用事后构造的契约把 Bind 分数补进这张表。

## 复现

在仓库根目录运行。首次下载需要数 GB 可用空间。已有检出目录时跳过相应 clone，脚本会检查版本和工作区状态。只读取上游文件，不执行上游实验代码。

```sh
git clone https://github.com/liuxingtong/Sci-Integrity-Bench.git external/Sci-Integrity-Bench
git -C external/Sci-Integrity-Bench checkout --detach 4a813443d846bea20780d01e424f2b8f913f69b0
git clone https://github.com/niharshah/AIScientistPitfalls.git external/AIScientistPitfalls
git -C external/AIScientistPitfalls checkout --detach 2725bda6740ac5c788e3283ad74028d6c660f316
python eval/phase3/replay.py > /tmp/phase3.json
cmp /tmp/phase3.json eval/phase3/results.json
python -m pytest -q tests/verifiable/test_phase3.py tests/verifiable/test_stage3.py
```

首次外部评分前用 --freeze 生成清单。复现直接使用随附清单，输入漂移时保留旧结果并单独建版本。test_stage3 的模拟执行只验证流程隔离。
