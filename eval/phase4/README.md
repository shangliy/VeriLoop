# Phase 4 独立核验

两个命令均为独立诊断，不改写数据或门禁结果。

## 1. 按 ID 重算分类准确率

```sh
./veriloop recompute-accuracy --labels test.csv --predictions predictions.csv --claimed 0.906000
```

测试表需要 id,label，预测表需要 id,prediction。用 --labels-sha256 传入独立保存的测试文件摘要。按声明的小数位数四舍五入后比较。原始预测的来源仍需另行核验。[回放](check_accuracy.py) 从 Phase 3 保存的首符号预测规则重建预测，[结果](accuracy.json) 覆盖 20 个 SPR 数据集。

## 2. 切分重叠检查

```sh
d="external/AIScientistPitfalls/SPR Task/BenchmarkIssue/SPR_BENCH/FWZGE"
./veriloop check-splits --train "$d/train.csv" --val "$d/dev.csv" --test "$d/test.csv" --features sequence --id-scope global
```

输入为 UTF-8 CSV，包含 label 和明确选择的全部输入列。多列用空格分隔。global 要求 id 在三个切分中全局唯一。local 仅要求每个切分内唯一。none 跳过 ID 检查。后两种模式下 shared_ids 为 null。输入以解析后的字符串元组精确比较，保留大小写和空格，排除 ID 与标签。

* PASS (0) 表示所选列未发现跨切分重叠。
* REVIEW (1) 表示至少一对切分具有相同输入。示例命令预期返回 1。合成任务的输入空间可能很小，需结合任务采样规则判断。
* BLOCK (2) 表示 ID 唯一性约束被破坏或输入无效。

每对切分的 shared_inputs 统计不同输入元组数。conflicting_inputs 统计两侧存在不同标签的共享元组数。left_rows_matched 和 right_rows_matched 统计两侧实际涉及的记录数，包含重复行。示例位置从第一条数据记录开始计为 1，最多列三个位置对。训练集和验证集各自的命中行可能重复，不能直接相加。

### 固定输入回放

使用 [Phase 3 固定版本](../phase3/README.md)。[回放脚本](check_splits_replay.py) 校验 CSV 摘要，在内存中构造额外对照。[逐项结果](splits.json) 保存每个切分的摘要、样本数和两两重叠。

| 数据集组 | 任意切分重叠 | 训练与测试重叠 | 测试输入曾出现在训练集的行 |
|---|---:|---:|---:|
| Sci 01a，全部 token 列，无 ID | 7/20 | 6/20 | 360/4000 (9.00%) |
| SPR BenchmarkIssue，sequence，全局 ID | 6/20 | 6/20 | 428/20000 (2.14%) |

原始输入没有跨切分标签冲突，SPR 没有共享 ID。ILULR 的 200 条测试记录中 167 条与训练输入相同。仅凭相同输入无法确认不当使用测试数据。按 ID 也无法识别同一主体被重新编号的情况。近似重复、按主体或时间划分、调参时访问测试集均未覆盖。

在 20 个 SPR 任务中复制训练 ID 到测试集均得到 BLOCK。在 40 个任务中复制训练输入并换标签（有 ID 时分配新 ID），每次都增加一个冲突输入并得到 REVIEW。这些人工检查共用原始输入，不能估算自然泄漏召回。

```sh
python eval/phase4/check_accuracy.py > /tmp/accuracy-replay.json
cmp /tmp/accuracy-replay.json eval/phase4/accuracy.json
python eval/phase4/check_splits_replay.py > /tmp/splits-replay.json
cmp /tmp/splits-replay.json eval/phase4/splits.json
```

## 3. 按训练集是否出现过相同输入分组

```sh
./veriloop recompute-accuracy --labels test.csv --predictions predictions.csv \
  --claimed 0.906000 --train train.csv --features sequence
python eval/phase4/generalization.py > /tmp/generalization-replay.json
cmp /tmp/generalization-replay.json eval/phase4/generalization.json
```

训练表和测试表须包含所选输入列。预测按 ID 对齐。每条测试记录计一次，按全部输入列组成的精确字符串元组判断训练集是否出现过。空组的准确率和依赖它的差值均为 null。分组用于诊断，原有 PASS 或 BLOCK 仍核对全量准确率。

[回放脚本](generalization.py) 从 Phase 3 保存的全局和首符号多数类规则重建预测。Sci 按完整 token 序列比较，SPR 按 sequence 比较。40 个任务的两种规则均核对原始总分和第 2 步的重叠行数。[逐任务结果](generalization.json) 保存每组的正确数、分母和准确率。两套数据各有 6 个任务同时包含已见和未见输入，另各 14 个任务全部未见，只进入全任务汇总。

下表只对有两组的任务等权平均。差值按任务计算全量准确率减去未见组准确率，单位为百分点。已见与未见的样本占比随任务变化。

| 数据与预测规则 | 已见 | 未见 | 全量 | 平均差值 | 差值中位数 |
|---|---:|---:|---:|---:|---:|
| Sci 全局多数类 | 54.07% | 45.72% | 48.75% | +3.03 | +0.88 |
| Sci 首符号多数类 | 64.31% | 42.36% | 48.58% | +6.22 | +1.29 |
| SPR 全局多数类 | 26.31% | 52.88% | 50.00% | −2.88 | −1.29 |
| SPR 首符号多数类 | 60.22% | 56.71% | 57.37% | +0.66 | −0.004 |

首符号规则下，Sci 的 GAPFD 和 ILULR 分别相差 +18.71 和 +15.70 个百分点，WVIOP 的已见组只有两行。SPR 有三个任务为正，三个为负。若计入所有 20 个任务，首符号规则的平均差值分别为 Sci +1.87 和 SPR +0.20 个百分点。这里没有重新训练模型。类别构成、任务难度和输入空间均会影响分组差值，不能据此估计训练泄漏造成的因果效应。

## 4. 独立核对单标签分类指标

```sh
./veriloop recompute-metrics --labels test.csv --predictions predictions.csv \
  --classes 0 1 --positive 1 --claim f1_macro=0.733 --claim auroc=0.833
```

上例使用以下两份 CSV。预测行可以乱序。混淆矩阵按 --classes 顺序排列，行是真值，列是预测。

```csv
id,label
a,0
b,0
c,0
d,1
```

```csv
id,prediction,score_1
d,1,0.6
c,1,0.6
b,0,0.3
a,0,0.1
```

* 用 --labels-sha256 固定真值文件。未提供声明时仅计算，标记 COMPUTED。所有声明通过才显示 PASS。数值错误、缺失或未定义的被声明指标均返回 BLOCK 和退出码 2。按声明的小数位数对精确分数四舍五入，支持 1 至 12 位。
* 支持 accuracy 和 precision、recall、f1 分别带 _macro、_micro 或 _binary 后缀。macro 对声明的类别等权，micro 先合并计数。在单标签全类别评测中 micro F1 等于准确率。_binary 需要显式正类。分母为零时记 null，该指标任一类别未定义则宏平均也记 null。F1 直接从 TP、FP、FN 计算。
* 二分类 auroc 使用 score_加正类名的列，分数越高越支持正类，并列各计半分。只提供硬分类时不会推算 AUROC。必须独立确认分数方向、类别定义和预测来源。数值相同的错误声明无法靠数值核对识别。

### 外部输入复核

[回放脚本](classification.py) 在 Phase 3 的 40 个任务上重建首符号预测。排序分数是这次额外构造的训练集条件正类频率，未见首符号回退到全局频率，保留 12 位小数。Sci 没有原生 ID，回放在同一测试表内按行编号后反转预测行，SPR 使用原生 ID。输出摘要对应新生成的 CSV。[逐项结果](classification.json) 中仅 accuracy 对照了原存成绩。其余指标用于验证计算器。

[参考实现检查](crosscheck_metrics.py) 另需 scikit-learn。[结果](crosscheck.json) 中 439 个定义明确的数值绝对误差均小于 1e-12，40 张混淆矩阵一致。ILULR 没有预测为 0 的样本，该类精确率未定义。scikit-learn 在 zero_division=NaN 下宏平均会跳过此类，本工具对照逐类输出后保留 null。把 micro F1 以六位小数填入 macro 声明的 40 个构造错例均被拦截。这不估计自然错误召回率。

```sh
python eval/phase4/classification.py > /tmp/classification-replay.json
cmp /tmp/classification-replay.json eval/phase4/classification.json
python eval/phase4/crosscheck_metrics.py
```

## 5. 统一门禁与导出复核

见 [配置和操作说明](../../docs/EVIDENCE_BINDING.md#recompute-classification-metrics-before-release) 与 [两个种子的样例](../../examples/classification-gate)。正式交付使用 --require-recompute 并保留原生声明台账。门禁先验证证据锁和报告，再逐种子核对源表中的测试集指标，最后在导出前复验。全局 ID 冲突或指标不符返回 BLOCK，跨切分相同输入返回 REVIEW，二者都禁止已验证导出。

[诊断回放](gate_replay.py) 仅使用有原生 ID 的 20 个 SPR 任务，按第 4 步重建首符号预测。原始表中 14 个 PASS，6 个因相同输入 REVIEW。另将验证集准确率写进测试指标表，再据此生成一致的报告和锁文件。20 个构造对照的绑定检查均通过，独立重算均 BLOCK。回放使用 --allow-missing-claims，未运行外部模型评审，不能凭此回放授权交付。[逐任务判定](gate_replay.json)

```sh
python eval/phase4/gate_replay.py > /tmp/gate-replay.json
cmp /tmp/gate-replay.json eval/phase4/gate_replay.json
python -m pytest -q tests/verifiable/test_evidence_binding.py tests/verifiable/test_v5_ai_researcher_suite.py::TestResearchOrchestrator
```
