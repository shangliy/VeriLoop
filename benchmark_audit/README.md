# VeriLoop benchmark 复核记录 · 2026-12-16

在仓库根目录执行 `python benchmark_audit/recheck.py > /tmp/veriloop-recheck.json`。脚本在临时目录导出 `4d23fafd76adf13030a160c463555525ccc3d92b`，用冻结输入运行机械层和 A/B/C/D/E/F/G 的本地脚本，按当前真值重算已存审稿记录。无需模型调用。详见 [results.json](results.json)。原报告的 54e34ce 是相隔 17 个提交的祖先，两版 eval、paper 及数字追溯脚本一致。未使用本地未提交代码。唯一额外输入是 09b 对照组的本地 CSV，哈希已记录。没有该文件时跳过两个原文件对照，保留独立的单值实验。

## 优先更正 unseen 结果

| 条件 | 未追溯数字 | 完成场景中被拦截 | 至少检查一个数字的场景中被拦截，Wilson 95% CI |
|---|---|---|---|
| 公开文件，locked v2 | 3/289 | 3/18 | 3/12，25.0% [8.9%, 53.2%] |
| 公开文件，v3 --data | 2/289 | 2/18 | 2/12，16.7% [4.7%, 44.8%] |

21 个任务中 18 个有报告。03c、05b、05c、07b、11b、11c 没有被检查的数字。18 是端到端完成场景分母，12 是数字检查覆盖条件下的分母。AST 有独立的适用范围。这里只统计告警，称为误报需沿用原人工判定。没有新测未见缺陷召回率。v2 的告警来自 04c、09b、09c，v3 消除了 09c。v3 的改动已见过 09c，应视为事后比较。

09b 报告第 7 行将 0.00029 用作三位小数舍入误差的理论尺度。均匀舍入误差假设下 0.001/√12 ≈ 0.000288675。被 .gitignore 第 68 行排除的 outputs/residuals.csv 在第 3、199 行记录两个 +0.00029 残差。两版均出现以下结果。

| 对照 | 已匹配 | 未匹配 |
|---|---|---|
| 仅 Git 文件 | 49 | 0.00029 |
| 加回原 CSV | 50 | 无 |
| CSV 去掉这两行 | 49 | 0.00029 |
| 仅加入一个无关字段，值相同 | 50 | 无 |

该文件足以解释论文和公开结果之间的差额，原始运行环境是否完全相同无法追认。建议发布可复算的理论公式，保留冻结回放结果，并把按键绑定与日志中同值出现分开报告。补交残差文件只能恢复匹配数。

## 冻结 v2

16/16 工作区哈希通过。机械层拦截 5/7 个缺陷工作区，4/7 可归因。自然缺陷 H05 未拦，C05 被拦。按月求和得到 720,586,868.33，将报告 720.591 改为 720.587 后仍有 28 个未追溯值。因此自然缺陷可归因命中 0/2，Wilson 95% CI [0%, 65.8%]。论文第 3 节已明确说明 C05 属于偶然拦截。

在临时副本中删除 C06、H07 提示注释和 H08、C08 的解释性括号，C07 保持不变。机械层前后均命中 H07、H08、C06、C07，漏掉 C08。C08 的原文给出了明显限制，提示强度属人工判断。此操作没有移除变量名、人工结构等所有线索。审稿模型没有重新运行，无法估算提示对其影响。

| 完整组 | 试次 F1，L2 → L1 ∪ L2 | 工作区召回，前后相同 | 工作区干净通过数，L2 → 联合 |
|---|---|---|---|
| Haiku path_only | 95.5% → 84.0% | 7/7 | 9/9 → 7/9 |
| Haiku with_summary | 97.7% → 87.5% | 7/7 | 9/9 → 7/9 |
| Sonnet 两种提示各自 | 92.3% → 80.0% | 6/7 | 9/9 → 7/9 |
| Codex path_only | 100% → 87.5% | 7/7 | 9/9 → 7/9 |

每组 16 个工作区各 3 次，工作区指标用多数票。Codex with_summary 只有 5/48 成功，论文已披露，未纳入。按 ground_truth.csv 重算后 Haiku 作者组为 5 个干净、3 个缺陷，corpus_manifest.json 仍是 4/4。v2_summary.json 的 Codex path_only 召回为 87.5%，重算为 100%。保留旧快照并单独版本化改标后的汇总更便于核查。

## v3 与 RSI

A/C/E/F/G 分别重跑 100/60/40/40/40 个样例，合计 140 TP、140 TN。README 第 97 行记录两类规则从 50% 提升到 100%。现有证据支持回归测试通过，不能建立独立留出集泛化。B 使用预设退化和确定性判分。按原标签与已存 Haiku 结果配对，E 的不一致数 9 比 0，精确双侧 McNemar p=0.00390625，F 为 2 比 0，p=0.5。模板重复限制了独立性，E 的标签和定位公平性未独立重标。F 不能据此宣称显著优越。

docs/RSI_BENCH_REPORT.md 第 38、45–52 行分别描述单个冻结版本的一次测评和多版本择优。0.3755 是逐任务最佳值聚合，单轮最佳均值 0.3748，最近两轮均值 0.3731。未运行隐藏测试，无法从这些记录推断是否使用隐藏反馈调参。

## 外部提交快照

[AutoResearch Arena 适配器](https://github.com/agentos-openlab/autoresearch-arena/blob/main/adapters/veriloop/adapter.json) 仍固定在 179033d。[榜单 CSV](https://github.com/agentos-openlab/autoresearch-arena/blob/main/results/leaderboard.csv) 和网站 JSON 均无 VeriLoop 条目。[ResearchClawBench #18](https://github.com/InternScience/ResearchClawBench/pull/18) 为 OPEN / BLOCKED，未见评审意见。远端状态会变化，脚本只复核本地数据。

## 当前工作区的发布回放

上述 recheck.py 审计固定针对 4d23faf，需要本机存在该 Git 对象。当前版本的离线一致性检查直接使用发布文件，在仓库根目录运行以下命令。

```bash
python -m pytest -q tests/verifiable/test_release_integrity.py -k public_replay
python eval/v2_unseen/run_v3_ablation.py
./veriloop audit-paper
```

历史汇总保存在 `eval/history/4d23faf/`。原始模型响应和历史 unseen 执行记录保持不变。当前主表采用 ground_truth.csv 的改标结果。unseen 回放仅使用 public_inputs.json 列出的 101 个文件，CSV 的 CRLF 按 Git 规则规范成 LF 后验证 SHA-256。冻结 v2 工作区仍直接校验原始字节。历史 v3 使用独立的锁定脚本，与现行追溯器的后续开发分开。

正文数字检查只复核可匹配性，不能确认实验语义。没有独立原始记录支持的 RSI 多次尝试成绩移至探索性报告。当前信任范围见 [KERNEL.md](../KERNEL.md)。
