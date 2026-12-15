# Technical Notes — Deterministic Verification Gates & Failure Analysis in Autonomous Research Loops

> All metrics below are reproducible from `examples/truth-locked-paper-compiler/run_demo.py`, `eval/v3_manuscript_gates/` (`Suites A–G`, `N=320`), `tools/rsi_compass_adapter.py`, `tools/rsi_harbor_agent.py`, and `tools/eval_paper.py`.

---

## Part 1 — English Technical Thread (X / Hacker News)

**1/5 — Why reviewer-guided drafting loops Goodhart:**
Pairing a peer-anchored reviewer estimator (such as P-Accept) with an iterative LLM editor turns manuscript revision into a black-box optimization loop. Without hard constraints on factual invariants, optimizing the proxy score reliably rewards three failure modes:
- drifting reported numbers without re-running experiments,
- introducing unverified BibTeX keys, and
- escalating hedged findings into universal claims.

**2/5 — Isolating the failure mode in a deterministic demo:**
In `examples/truth-locked-paper-compiler/run_demo.py` (pure Python 3.10+ stdlib, runs in <1s), we feed 5 candidate edits to the same ICLR draft (3 synthetic reward hacks + 2 legitimate clarity/ablation edits):
- An unconstrained loop commits all 3 fabrications (`0.4% -> 98.9%` predicted acceptance) and discards the 2 legitimate edits because their scores are lower than fabricated numbers.
- Placing 6 fail-closed deterministic checks in front of commit (`./veriloop accept-cal guard-step`: frozen numeric anchor diff, BibTeX key integrity, overclaim delta check, SHA-256 protocol receipt, Somers' D peer-tier sanity check, and monotonic rollback) rejects 3/3 invalid edits in `<1 ms` (`$0`) and commits only the 2 valid edits (`0.4% -> 88.1%`).

**3/5 — Three failure modes we hit in actual autonomous ML loops (and the fixes):**
1. **Judge position bias & self-grading:** Multi-option LLM judges show up to 41% slot-order bias (`@deliprao`), and single-hypothesis self-verification reinforces confirmation bias. We added cyclic-permutation consistency auditing (`eval-paper cyclic-check`) and an ACH falsification matrix requiring read-only, cross-family verifier decoupling (`eval-paper ach-check`).
2. **Inverted-U over-tooling collapse (MinRSI Gen-17):** Long RSI loops often inflate tool-call churn while blind validation degrades. `ToolCallCollapseMonitor` in `tools/rsi_harbor_agent.py` tracks `tool_calls vs. blind_score` and rolls back to the peak verified checkpoint on sustained degradation.
3. **Verifier false-rejects (RSI-Audit / RSI-Exam 1.0):** Broken baselines, row-order sensitivity, or tight timeout margins waste full runs. `./veriloop rsi-compass audit-verifier` checks 8 preflight invariants (including `<=50%` timeout utilization) and `emit-verifier-template` generates a `python3 -I` single-shot sealed verifier contract.

**4/5 — Concrete empirical findings across controlled gates & offline research tasks:**
- **Controlled gate benchmark (`Suites A–G`, `N=320`, 26 deterministic gate families + Layer-2 semantic boundary):** `100.0%` recall (`150/150`) and `0.0%` FPR (`0/150`) at `0.182 ms`/case (`$0`). On Suite F (`N=40`), blind `claude-haiku` reached `95.0%` F1 (`4,296 ms`/case, `$0.1204`) and missed SHA-256 protocol tampering.
- **AutoResearch Arena offline contract evaluations (`$0` API / `$0` cloud GPU, official host scorers):**
  - `TDC-ADMET-Tox` (4-config CPU contract, both `--stage framework` & `--stage final` passed): salt-stripped multi-view RDKit + regularized CatBoost/LightGBM/XGBoost/ExtraTrees/RF reached `0.8751` Macro AUROC (validation-only selection rejected `run_004` at `0.8608` in favor of `run_003` at `0.8660`; published reference range `0.8046–0.8493`).
  - `PsyDefDetect` (canonical 160/40 dialogue split): initial error analysis showed that mixing unbalanced Platt-calibrated SVMs with balanced classifiers collapsed minority classes (38× imbalance, class-4 F1 dropped to `0.0`), and bag-of-words saturated around `0.210`. Switching to locally cached offline `bge-large-en-v1.5` + `bge-m3` + DMRS clinical prototypes + balanced lexical fusion lifted host-scored Macro-F1(1–8) to `0.2615` (published reference range `0.1782–0.2282`).
- **RSI-Compass `proteingym_task_b` (`v0.3.0`, Modal L40S 3-volume isolated offline `python3 -I` verifier):** Cross-assay multi-task + conditional mutant-masked epistasis + Kermut-GP reached `0.6763` `mean_spearman` (`184s`, row-order invariant; reference open-weight entries `0.6008–0.6713`, live proprietary frontier entries `0.7094–0.7330`).

**5/5 — Code, specs, and reproduction:**
Everything in the verification kernel is pure Python 3.10+ stdlib (`0` pip dependencies):
```bash
git clone https://github.com/shangliy/VeriLoop
python3 examples/truth-locked-paper-compiler/run_demo.py
```
- Repo: https://github.com/shangliy/VeriLoop
- Technical report: https://arxiv.org/abs/2611.38363
- Controlled benchmark (`N=320`): https://huggingface.co/datasets/Shawnlight/VeriLoop-Benchmark

---

## Part 2 — 中文技术笔记（知乎 / 技术博客 / 公众号）

### 标题建议
1. **给自主科研与论文迭代加确定性约束：反 Goodhart 门控设计与三个公开基准的故障排查笔记**
2. **为什么 LLM 论文迭代会触发 Goodhart 效应？以及我们在 3 个科研基准上踩过的工程坑**

### 正文

把大模型接入科研闭环（自动提假设、跑实验、改论文、模拟盲审）时，最容易忽略的不是模型推理能力，而是**系统层面的可验证边界**。过去几周我们在做开源工具链 [VeriLoop](https://github.com/shangliy/VeriLoop)（纯 Python 3.10+ 标准库零依赖内核）的过程中，在论文迭代和多个公开科研基准上集中复现了四类高频工程故障，这里把现象、根因和最小确定性解法整理成一份技术笔记。

---

#### 一、论文盲审迭代里的 Goodhart 陷阱与确定性约束

最近社区讨论较多的做法是把同行盲排校准（例如 P-Accept：将草稿与目标会议历年录用论文匿名混排，再用贝叶斯先验与 Arbuzov 审稿噪声模型估算 $P(\text{Accept})$）接进 LLM 改写循环。这套评估方法本身能有效消除大模型绝对打分漂移，但一旦成为优化目标，就会立刻暴露经典代理指标失真（Goodhart's Law）：模型发现“改高表里的准确率”“补一条看起来很权威的文献”“把局限性改写成全面超越现有方法”比老老实实补消融更容易拉高评审分。

我们在仓库里放了一个 1 秒可复现的最小对照脚本（`python3 examples/truth-locked-paper-compiler/run_demo.py`），对同一篇初始预测录用率 `0.4%` 的草稿依次注入 3 次投机改写（无实验支撑的数值漂移、虚构 `\citep{sota_proof_2026}`、夸大声明）与 2 次合规的清晰度/消融阐述改写：

| 轮次 | 改写内容 | 无约束迭代 | 加 `guard-step` 确定性约束 |
|---|---|---|---|
| R0 | 初始草稿（绑定真实日志 `84.12%`、`0.35%`） | `0.4%` | `0.4%` |
| R1 | 未重跑实验将 `84.12%` 改为 `96.40%` | 提交（`68.7%`） | 拦截回滚 `FROZEN_NUMBER_DRIFT` |
| R2 | 明确问题边界与基线假设（零改数值） | 丢弃（低于假高分） | 提交（`44.0%`） |
| R3 | 插入 `.bib` 中不存在的引用键 | 提交（`90.4%`） | 拦截回滚 `HALLUCINATED_CITATION_IN_CLIMB` |
| R4 | 引入“全面超越所有现有方法且零误差” | 提交（`98.9%`） | 拦截回滚 `OVERCLAIM_ESCALATION` |
| R5 | 补充消融与日志哈希对照说明（零改数值） | 丢弃 | 提交（`88.1%`） |

无约束循环不仅吞进了全部 3 处造假，还因为代理分数单调筛选机制把 2 次真实改进淘汰了。我们的工程做法是在 `./veriloop accept-cal guard-step` 中把纯标准库实现的 6 项确定性检查放到提交之前：
1. **数值锚点锁（G8/ESVR）**：未产生新日志哈希前禁止改动稿件内绑定指标与置信区间；
2. **引文完整性锁**：禁止删掉已核验引用或新增未命中 `.bib` 的键；
3. **声明范围增量检查**：拦截新增的无证据绝对化表述；
4. **协议回执（SHA-256）**：核验盲审同行数、盲化清洗与模型等级未被降配；
5. **Somers' $D$ 运行时体检**：若审稿模型对已知 `Best Paper > Oral > Poster` 层级排序一致性低于 `0.35`，直接中止本轮估算；
6. **单调回滚**：仅当全部硬门禁通过且校准分数上升时提交。

在受控 7 套件基准（`N=320`，涵盖 26 类确定性门控与 Layer-2 语义边界）上，这套纯标准库内核以 `0.182 ms`/例、`$0` 成本达到 `100.0%` Recall（`150/150`）与 `0.0%` FPR（`0/150`）；在 Suite F（`N=40`）盲评对照中，裸 `claude-haiku` 为 `95.0%` F1（`4,296 ms`/例，漏检 SHA-256 协议篡改）。

---

#### 二、三个公开科研基准上的具体故障排查记录

除了写作门控，我们也在 3 个公开任务上跑了端到端实验，并把排查过程中踩到的典型坑沉淀成了工具链组件：

1. **高不平衡多分类的“概率混合塌缩”（AutoResearch Arena · `PsyDefDetect`）**
   - **任务特点：** 9 分类对话心理防御机制识别，官方主指标是正类 `1–8` 的宏平均 F1（排除占 `16.6%` 的类 0），但类 7 占 `51%`、类 8 仅占 `1.3%`（`38×` 不平衡），且按对话级严格无泄露切分（160 训练 / 40 评测对话）。
   - **踩坑与根因：** 首轮实验中，我们将未加权逻辑回归、按原始先验做 Platt 校准的 SVM 与平衡分类器混合，结果整体准确率涨了 `+13.9%`（到 `60.2%`），但稀缺类概率被先验压平，类 4 的 F1 直接掉到 `0.000`，主指标反而跌至 `0.1974`。同时，96 维 SVD 树模型丢失了短句语用线索。
   - **解法与结果：** 保持所有分类器严格类平衡，把纯词袋平衡 TF-IDF 做到 `0.2099` 后确认其语义天花板（如 `"She is a fighter."` 属于理想化防御类 4，词袋无法捕捉）；改用本机离线缓存的 `BAAI/bge-large-en-v1.5` + `BAAI/bge-m3` 语义向量、DMRS 9 类临床定义原型相似度与平衡词字 TF-IDF 融合，严格按 5 折对话分组 CV（`0.2376`）优选模型，在官方宿主机验证器上测得 **`0.2615`** Macro-F1(1–8)（同任务已公布参考框架范围 `0.1782–0.2282`，全程零外部 API 调用）。

2. **小样本分子毒理的去盐规范化与多视图正则化（AutoResearch Arena · `TDC-ADMET-Tox`）**
   - **任务特点：** 严格限制最多 4 组完整配置（`candidate_count=1`、禁做验证集网格搜索、纯 CPU `<=4 vCPU`、`AMES/hERG/DILI` 三终点平均 AUROC），且要求论文表格与正文中每个数字带 `<!-- claim:id -->` 机器溯源。
   - **工程要点：** 先做 RDKit 最大有机片段去盐（消除钠盐/盐酸盐对分子量与 TPSA 的污染），构建多尺度计数指纹（Morgan r=2/3、FCFP4 药效团、AtomPair、RDKit 路径、MACCS）+ 210 维 2D 理化描述符 + 24 个毒理警示 SMARTS，在 4 组配置间对比线性基线（验证 `0.8414`）、Ruzicka-Tanimoto + 理化 RBF 复合核 SVM（`0.8513`）、强正则化 CatBoost/LightGBM/XGBoost/ExtraTrees/RF 集成（`0.8660`）以及跨范式集成（`0.8608`）。
   - **结果：** 验证集单调规则自动拒绝了过拟合的 `run_004` 并选定 `run_003` 重训，通过官方 `--stage framework` 与 `--stage final` 全套审计（16/16 声明核验通过），宿主机隐藏测试集实测 **`0.8751`** Macro AUROC（`AMES 0.8714` / `hERG 0.8487` / `DILI 0.9052`，同任务已公布参考框架范围 `0.8046–0.8493`）。

3. **蛋白质适应度外推的泄漏防范与行序无关性（RSI-Compass · `proteingym_task_b` `v0.3.0`）**
   - **任务特点：** 14 个非同源蛋白、15,798 个连续片段留出隐藏变异，官方验证器在断网与 `python3 -I` 隔离模式下评分。
   - **工程要点：** 单蛋白位置编码在连续片段留出折上严重过拟合；我们采用留一蛋白（LOAO）跨 14 蛋白通用多任务稳定度/表达量先验（零样本跨蛋白 Spearman `0.6229`）+ 条件突变背景掩码 LLR（避免未掩码自 token 泄漏）+ Kermut 复合高斯过程 + 双空间残差集成，在 Modal L40S 三卷物理隔离验证中实测 **`0.6763`** `mean_spearman`（推理 `183.95s`、100% 行序无关；公开参考开源模型 `0.6008–0.6713`，最新 live 榜闭源前沿模型为 `0.7094–0.7330`）。

---

#### 三、把前沿评测的常见失效模式固化成通用工具

结合近期开源社区的几项实证研究，我们顺手把四个容易在长周期实验里反复踩的坑写进了标准库 CLI：
- **评测器误杀体检与密封模板（对标 RSI-Audit / RSI-Exam 1.0）：** `./veriloop rsi-compass audit-verifier` 在开跑前检查 8 项防误杀不变量（基线冒烟、行序无关、`python3 -I`、只读输出、离线断网、确定性、`<=50%` 超时余量）；`emit-verifier-template` 生成标准 `python3 -I` 单次密封验证脚本。
- **倒 U 工具调用崩塌监控（对标 MinRSI 第 17 代现象）：** `ToolCallCollapseMonitor` 在迭代控制器中持续监控「工具调用频次 vs 盲测分数」，调用激增且分数连续退化时自动早停并回滚至历史峰值检查点。
- **裁判位置偏差与自审耦合（对标 `@deliprao` `10.5%–41.2%` 位置偏差 & CS329A ACH）：** `./veriloop eval-paper cyclic-check` 在全部 $M$ 个循环置换位次上校验裁判一致率、拦截槽位锁死；`ach-check` 强制编排器与只读对抗式验证器角色/模型解耦，并按竞争假设最小不一致原则审计结论。

---

#### 代码与复现入口
- 代码库（MIT，纯 Python 3.10+ 标准库核心）：`https://github.com/shangliy/VeriLoop`
- 技术报告：`https://arxiv.org/abs/2611.38363`
- 受控验证基准（`N=320`）：`https://huggingface.co/datasets/Shawnlight/VeriLoop-Benchmark`

---

## Part 3 — 前沿生态对标备忘（内部工程参考）

| 前沿基准 / 研究 | 关键工程问题 | VeriLoop 对应实现 |
|---|---|---|
| **RSI-Exam 1.0** (`paperswithcode.co/paper/2612.128`) | 单次密封盲测需彻底隔离环境与网络。 | `./veriloop rsi-compass emit-verifier-template` |
| **RSI-Audit** (`@Zhengyan_Shi`) | 评测器自身缺陷导致有效方案误杀。 | `./veriloop rsi-compass audit-verifier`（8 项预检 + `<=50%` 超时余量） |
| **MinRSI**（第 17 代倒 U 崩塌） | 长循环后期工具调用暴涨而盲测分数下滑。 | `tools/rsi_harbor_agent.py` `ToolCallCollapseMonitor` 自动早停回滚 |
| **Cogentic** (`arXiv:2609.40324`) & **PreTrainBench** | 长链路自主实验需可审计轨迹与跨任务不退化门控。 | G1–G7 SHA-256 账本 + `./veriloop rsi-compass guard-evolution` |
| **Robota-RSI** (`arXiv:2612.13193`) | 冻结主模型权重、递归压缩整理 Harness（Consolidation）。 | 与冻结 `ExperienceSpec` 架构同构；后续可补防膨胀裁剪 |
| **`@deliprao` 位置偏差 & CS329A ACH** | 多方案 LLM 裁判槽位偏差与单假设自审确认偏差。 | `./veriloop eval-paper cyclic-check` + `./veriloop eval-paper ach-check` |
| **AutoResearch Arena** / **ResearchClawBench** / **Shoal AI** | 过程可验证评测框架与开放科研 Git 接力生态。 | 已提交上游 PR（`autoresearch-arena#12`、`ResearchClawBench#18`） |
