# VeriLoop v5.8 Technical Communication & Release Notes Kit

> **Verified Fact Sheet (all figures come from committed logs or official offline host scorers; evaluation scope is stated explicitly):**
> - **Core Kernel:** Pure Python 3.10+ stdlib (`dependencies = []`), MIT license, **`157`** verifiable unit tests + **`6`** skill-catalog tests passing (`98` skills).
> - **Links:** Repo `https://github.com/shangliy/VeriLoop` · Paper `https://arxiv.org/abs/2611.38363` (`paper/arxiv_submission.tar.gz`, v2 compiled clean) · Papers with Code `https://paperswithcode.co/paper/2611.38363` · Interactive Audit Workbench `https://shangliy.github.io/VeriLoop/` · HF Benchmark (`N=320`) `https://huggingface.co/datasets/Shawnlight/VeriLoop-Benchmark`.
> - **Controlled Gate Benchmark (`eval/v3_manuscript_gates/`, Suites A–G, `N = 320`):**
>   - Deterministic Suites `A+C+E+F+G` (`N = 280`, 26 deterministic gate families): **`100.00%`** Recall (`140/140`, 95% Wilson CI `[97.33%, 100.00%]`), **`0.00%`** FPR (`0/140`, `[0.00%, 2.67%]`), **`0.182 ms`/case**, `$0`.
>   - Full dual-layer `A+C+D+E+F+G` (`N = 300` binary + `20` rollback = `320`): **`100.00%`** Recall (`150/150`) and **`0.00%`** FPR (`0/150`). Suite D (`N = 20`) explicitly isolates non-lexical semantic faults (`0%` Layer-1 recall / `0%` hard-clean FPR, closed to `100%` Recall / `0%` FPR by blind Layer-2 cross-model audit).
>   - Suite F (`N = 40`) blind head-to-head: VeriLoop `100.0%` F1 (`0.182 ms`/case, `$0`) vs. vanilla `claude-haiku` `95.0%` F1 (`5.0%` FPR, missed SHA-256 protocol tampering, `4,296 ms`/case, `$0.1204`).
>   - Suite B (`N = 20`) monotonic rollback ablation: draft regressions `40.0% → 0.0%`, G8 fact fidelity `60.0% → 100.0%`, blind SxS `8W / 12T / 0L`.
> - **Frozen Workspaces & External Audits:**
>   - `16` SHA-256 frozen workspaces (`245` paired trials): Layer-1 blocks `71.4%` at `$0`; Layer-2 brings recall to `100.0%`.
>   - `21` unseen `SciIntegrity-Bench` scenarios: `0.0%` AST FPR, `3/289 (1.04%)` number-level FPR on published inputs (`2/289` in the post-hoc v3 comparison).
>   - External deterministic audit of `7` official `HKUDS/AI-Researcher` showcase PDFs: `25` unlogged or log-exceeding table values across 3 papers (`0/79` AST false positives).
>   - Local RTX 3060 Ti 3-domain execution (`115` runs across CV/GNN/RecSys): `416/416` (`100.0%`) PDF expanded values traced to raw logs.
> - **Anti-Goodhart Paper Compiler Demo (`examples/truth-locked-paper-compiler/run_demo.py`, `<1s`, `$0`):**
>   - Unconstrained reviewer-score optimization commits 3/3 synthetic fabrications (`0.4% → 98.9%`) and discards 2 legitimate clarity/ablation edits.
>   - `./veriloop accept-cal guard-step` rejects 3/3 invalid edits in `<1 ms` (`$0`) and commits only the 2 valid edits (`0.4% → 88.1%`).
> - **Empirical Benchmark Evaluations (scope & protocol stated explicitly):**
>   - **AutoResearch Arena** (offline contract runs, `$0` API / `$0` cloud GPU, official host scorers; upstream PR `#12` open):
>     - `TDC-ADMET-Tox` (4-config CPU contract, `--stage framework` & `--stage final` both passed, `16/16` claims traced): **`0.8751`** Macro AUROC (`AMES=0.8714`, `hERG=0.8487`, `DILI=0.9052`, Brier `0.1298`, ECE `0.0786`; validation-only selection picked `run_003` at `0.8660` over overfit `run_004` at `0.8608`; published reference range `0.8046–0.8493`).
>     - `PsyDefDetect` (canonical 160 train / 40 held-out eval dialogues, offline locally cached `bge-large-en-v1.5` + `bge-m3` + DMRS clinical prototypes + balanced lexical fusion): **`0.2615`** Macro-F1(1–8) (`Macro-F1 0–8 = 0.3192`, `Acc = 0.5011`; published reference range `0.1782–0.2282`).
>   - **RSI-Compass `proteingym_task_b` (`v0.3.0`)** (Modal L40S 3-volume isolated offline `python3 -I` verifier): **`0.6763`** `mean_spearman` (`183.95s`, row-order invariant; published open-weight entries `0.6008–0.6713`, live proprietary frontier entries `0.7094–0.7330`).
>   - **Scale AI RSI Bench** (unattended live Modal + Harbor 3 standard CPU tasks, `VeriLoopHarborAgent v3.2` submitted to `leaderboards@scale.com`): `3/3` beat hidden baseline (`0/3` invalid), mean normalized score **`+0.2621`** (`online-feature-scheduling` `52.31 → 64.68`, `projected-graph-navigation` `0.00 → 50.49`, `wanda-llm-pruning` `43.74 → 44.99`).

---

## 1. X / Twitter Technical Posts

> **Visual attachment:** [`docs/assets/hero_demo.gif`](assets/hero_demo.gif) or [`docs/assets/veriloop_overview.png`](assets/veriloop_overview.png). Keep tone factual and mechanism-focused; avoid exclamation marks and superlatives.

### Short Post — English (268 / 280 chars)
```text
Notes on adding deterministic verification gates to autonomous research loops (VeriLoop, pure Python stdlib):

- Byte-traced log->LaTeX macro binding (exit 2 on drift)
- Anti-Goodhart checks for reviewer-guided editing
- Tool-call collapse early-stop & cyclic judge checks

https://github.com/shangliy/VeriLoop
```

### Short Post — 中文（246 / 280 chars）
```text
整理了一套给自主科研与论文迭代加确定性边界的工程工具链 VeriLoop（纯 Python 3.10+ 标准库，MIT）：

1. 实验日志到 LaTeX 宏的确定性绑定，数值漂移或未核验引文返回退出码 2
2. 审稿分数优化中的反 Goodhart 门控与单调回滚
3. 裁判循环置换校验、工具调用拐点早停与 Verifier 预检

本地 1 秒复现：python3 examples/truth-locked-paper-compiler/run_demo.py
https://github.com/shangliy/VeriLoop
```

### 5-Tweet Technical Thread — English

**Tweet 1 (Problem framing)**
When an LLM agent runs experiments and drafts LaTeX in a closed loop, most silent errors are not syntax bugs—they are invariant violations: unlogged table numbers, dropped 95% CIs during paraphrasing, unverified BibTeX keys, or proxy-score Goodharting.

Here are the deterministic checks we built in VeriLoop (pure Python 3.10+ stdlib, MIT) and what broke in practice:

**Tweet 2 (Reviewer-guided editing & Goodharting)**
Pairing a peer-ranked reviewer estimator (e.g., P-Accept) with an iterative editor turns paper revision into black-box optimization.

In a 1-second local repro (`examples/truth-locked-paper-compiler/run_demo.py`), an unconstrained loop commits 3/3 synthetic fabrications (`0.4% -> 98.9%`) and drops 2 valid clarity edits.

Putting 6 fail-closed stdlib checks in front of commit (`./veriloop accept-cal guard-step`: frozen numeric anchor diff, BibTeX lock, overclaim delta, SHA-256 protocol receipt, Somers' D sanity floor, monotonic rollback) rejects 3/3 in `<1 ms` (`$0`) and keeps only the 2 valid edits (`0.4% -> 88.1%`).

**Tweet 3 (Failure modes from actual autonomous ML loops)**
Three other failure modes we kept hitting and turned into deterministic CLI checks:
1. Judge slot-order bias & self-grading -> cyclic-permutation consistency audit (`eval-paper cyclic-check`) + read-only cross-family ACH falsification check (`eval-paper ach-check`).
2. Inverted-U tool-call collapse in long RSI loops (MinRSI Gen-17) -> `ToolCallCollapseMonitor` rolls back to peak verified checkpoint on sustained churn + blind-score drop.
3. Verifier false-rejects (RSI-Audit / RSI-Exam 1.0) -> 8-point preflight (`rsi-compass audit-verifier`, enforcing `<=50%` timeout margin) + sealed `python3 -I` verifier generator.

**Tweet 4 (Empirical measurements & scope)**
Controlled & offline measurements (all logs/scripts committed):
- Controlled gate benchmark (`Suites A–G`, `N=320`, 26 deterministic gate families + Layer-2 semantic slice): `100.0%` recall (`150/150`), `0.0%` FPR (`0/150`), `0.182 ms`/case (`$0`). On Suite F (`N=40`), blind `claude-haiku` hit `95.0%` F1 (`4,296 ms`) and missed SHA-256 protocol tampering.
- External audit of 7 `HKUDS/AI-Researcher` showcase PDFs: `25` unlogged/log-exceeding table values (`0/79` AST FPR).
- Offline contract evaluations with official host scorers (`$0` API / `$0` cloud GPU): AutoResearch Arena `TDC-ADMET-Tox` `0.8751` Macro AUROC (ref `0.8046–0.8493`), `PsyDefDetect` `0.2615` Macro-F1(1–8) (ref `0.1782–0.2282`); Modal L40S offline `proteingym_task_b` `0.6763` `mean_spearman` (`184s`).

**Tweet 5 (Reproduce locally)**
Zero `pip install`, `157+6` unit tests passing, MIT license:
```bash
git clone https://github.com/shangliy/VeriLoop && cd VeriLoop
python3 examples/truth-locked-paper-compiler/run_demo.py
./veriloop test
```
Code: https://github.com/shangliy/VeriLoop
Paper: https://arxiv.org/abs/2611.38363
Benchmark (`N=320`): https://huggingface.co/datasets/Shawnlight/VeriLoop-Benchmark

---

## 2. 知乎技术长文大纲与首屏正文

### 标题建议
- **给自主科研与论文迭代加确定性约束：反 Goodhart 门控设计与三个公开基准的故障排查笔记**
- **当 LLM 参与写代码、跑实验与改论文：我们在 26 类确定性门控和 3 个科研基准上的工程实践**

### 首屏正文
把大模型接入科研闭环（文献检索 → 代码实现 → 实验执行 → LaTeX 写作与模拟审稿）后，最难排查的通常不是显性报错，而是**返回退出码 0、编译通过、行文流畅，但事实锚点已经漂移**的静默失效：例如表格里的数字未出现在训练日志中、润色时丢失 95% 置信区间、把“受限条件下有效”改写成“全面超越”、或在长程自改进循环中出现工具调用膨胀而验证指标倒退。

我们在开源工具链 [VeriLoop](https://github.com/shangliy/VeriLoop)（MIT，核心仅依赖 Python 3.10+ 标准库，`dependencies = []`）里采用了一套更保守的工程思路：**把能用确定性规则验证的不变量全部下沉到低成本前置门控（违规直接退出码 `2` 阻断并回滚），只把真正的非词法语义冲突留给路径隔离的跨模型审稿。**

### 正文 5 段结构
1. **为什么纯存在性检查和单模型自审不够？**
   - 拆解 3 类具体故障：除错样本量仍退出码 `0`、`7` 篇 `HKUDS/AI-Researcher` 官方展示论文外审中检出的 `25` 处无日志/超日志表格数值（`0/79` AST 误报）、以及审稿分数优化中的 Goodhart 效应（`run_demo.py` 对照表）。
2. **双层确定性验证架构（G1–G10 + Anti-Goodhart `accept-cal guard-step`）**
   - Execution 阶段（G1–G7）：SHA-256 声明账本、Python AST 反泄漏/反硬编码检查、日志到 LaTeX `\newcommand` 字节级绑定（`paper_bind.py`）。
   - Manuscript / Citation / Visual 阶段（G8–G10）：数值/置信区间/极性锁、4 层联网引文核验与 `quarantined.bib` 隔离、逆向大纲与单调回滚（`refinement_worklog.json`）、PDF 浮动体与 2×2 排版审计。
   - 6 项反 Goodhart 提交前检查：冻结数值锚点 diff、BibTeX 键完整性、过度声明增量、SHA-256 协议回执、Somers' $D \ge 0.35$ 排序一致性下界、单调回滚。
3. **长程自主科研循环里的 3 个工程坑与确定性解法**
   - 多方案裁判位置偏差（`@deliprao` 10.5%–41.2%）与自我验证偏差 → 循环置换一致率检查（`eval-paper cyclic-check`）+ 只读跨家族验证器解耦（`eval-paper ach-check`）。
   - 长程 RSI 迭代的工具调用倒 U 崩塌（MinRSI 第 17 代现象）→ `ToolCallCollapseMonitor` 监控 `tool_calls vs. blind_score` 拐点并自动回滚到峰值 checkpoint。
   - Verifier 误杀与环境泄露（RSI-Audit / RSI-Exam 1.0）→ 8 项预检清单（含 `<=50%` 超时裕量）与 `python3 -I` 密封单次验证模板。
4. **可复现实验数据与评测边界说明**
   - 受控门控基准（`Suites A–G`，`N=320`）：26 类确定性门控 `100.0%` Recall / `0.0%` FPR（`0.182 ms`/例）；Suite D 显式刻画 Layer-1 非词法语义边界，Layer-2 补齐至 `100%`；Suite B 回滚消融将改稿退化率从 `40%` 降至 `0%`。
   - 公开科研基准实测（明确区分本地离线合约评估与托管榜单评估）：
     - AutoResearch Arena 离线合约评估（官方 host scorer，上游 PR `#12` 审核中）：`TDC-ADMET-Tox` `0.8751` Macro AUROC（单调验证选择拒绝过拟合 `run_004`，参考区间 `0.8046–0.8493`）；`PsyDefDetect` 经误差分析定位 38× 类别不平衡下非均衡 Platt-SVM 坍塌与词袋上限，切换本地离线 `bge-large-en-v1.5` + `bge-m3` + DMRS 临床原型融合后达 `0.2615` Macro-F1(1–8)（参考区间 `0.1782–0.2282`）。
     - RSI-Compass `proteingym_task_b` `v0.3.0`（Modal L40S 三卷隔离离线 `python3 -I` 验证）：`0.6763` `mean_spearman`（`184s`，行顺序不变；开源参考 `0.6008–0.6713`，闭源在线前沿 `0.7094–0.7330`）。
     - Scale AI RSI Bench（Modal + Harbor 3 题 CPU 任务）：3/3 超越隐藏基线，均值 `+0.2621`（`0/3` invalid）。
5. **10 秒本地复现与开源地址**
   - 给出 `run_demo.py`、`./veriloop test`、GitHub 仓库、arXiv `2611.38363` 与在线交互查账台链接。

---

## 3. 短图文 / 技术社区动态（小红书 / 朋友圈 / 即刻）

### 标题建议
1. **给科研 Agent 加确定性门控：从实验日志到 LaTeX 成稿的故障排查清单**
2. **用 6 条纯标准库规则拦截 LLM 改论文时的 Goodhart 幻觉**

### 正文
把 Claude Code / Codex / Gemini 接进科研闭环时，踩得最多的坑不是代码跑不通，而是“看起来一切正常”的静默偏移：表格数字和原始日志对不上、润色时悄悄丢掉 95% 置信区间、或者为了刷高模拟审稿分数而编造引用、夸大结论。

我们把这段时间踩过的坑整理成了开源项目 **VeriLoop**（MIT，核心纯 Python 3.10+ 标准库零依赖，`157+6` 单测），核心思路是把事实不变量交给确定性脚本检查，违规直接退出码 `2` 阻断并回滚：

- **日志到论文绑定（G1–G7）**：训练日志直接绑定为 LaTeX `\newcommand` 宏，未重跑实验直接改表内数字会被锚点 diff 拦截；
- **写作与审稿防 Goodhart（G8–G10 + `accept-cal guard-step`）**：锁死数值/CI/极性、4 层核验引文并隔离异常条目到 `quarantined.bib`、单调不退化回滚（受控消融中改稿退化率 `40% → 0%`）；
- **长程迭代工程护栏**：裁判选项循环置换校验（降位置偏差）、工具调用频次 vs 盲测分数拐点早停、`python3 -I` 隔离 Verifier 预检。

几个可复现的实测点：
- `N=320` 受控门控基准（26 类确定性门控 + Layer-2 语义边界）：`100.0%` Recall / `0.0%` FPR，`0.182 ms`/例；
- 1 秒对照实验 `python3 examples/truth-locked-paper-compiler/run_demo.py`：无约束循环会提交 3/3 合成造假，加门控后拦截 3/3 并只保留 2 次有效清晰度修改；
- AutoResearch Arena 离线合约评测（官方 scorer）：`TDC-ADMET-Tox` `0.8751` Macro AUROC，`PsyDefDetect` `0.2615` Macro-F1(1–8)。

代码：`github.com/shangliy/VeriLoop` · 论文：`arXiv:2611.38363` · 在线查账演示：`shangliy.github.io/VeriLoop`

---

## 4. 技术媒体 / 专栏投稿简报（机器之心 / 量子位 / PaperWeekly）

- **建议标题**：*为自主科研闭环补上确定性验证层：纯标准库内核 VeriLoop 开源，剖析论文迭代 Goodhart 效应与多基准故障排查*
- **3 条技术摘要**：
  1. **确定性前置门控架构**：纯 Python 3.10+ 标准库零依赖实现，将日志-LaTeX 宏绑定（G1–G7）、稿件/引文/排版约束（G8–G10）、反 Goodhart 审稿提交门控（`accept-cal guard-step`）与只读跨模型审计分层解耦，违规退出码 `2` 阻断并支持单调回滚。
  2. **透明的受控与外部实证**：在 `N=320` 受控 7 套件基准（26 类确定性门控 + Layer-2 语义切片）上达 `100.0%` Recall / `0.0%` FPR（`0.182 ms`/例）；在 `7` 篇公开 `HKUDS/AI-Researcher` 展示 PDF 中检出 `25` 处无日志/超日志表格指标（`0/79` AST 误报）；Suite B 消融中改稿退化率由 `40%` 降至 `0%`。
  3. **多基准工程适配与故障分析**：已实现 Harbor v3.2（Scale AI RSI Bench 3 题 CPU 任务均值 `+0.2621`）、AutoResearch Arena 离线合约评测（`TDC-ADMET-Tox` `0.8751`、`PsyDefDetect` `0.2615`，上游 PR `#12`）、RSI-Compass `proteingym_task_b` 离线三卷验证（`0.6763` `mean_spearman`），并开源 `ToolCallCollapseMonitor`、循环置换裁判校验与 Verifier 8 项预检工具。
- **附带资料**：
  - 仓库：`https://github.com/shangliy/VeriLoop`
  - arXiv：`https://arxiv.org/abs/2611.38363` · Papers with Code：`https://paperswithcode.co/paper/2611.38363`
  - 交互查账台：`https://shangliy.github.io/VeriLoop/`
  - 架构图与演示素材：`docs/assets/veriloop_overview.png`、`docs/assets/hero_demo.gif`

---

## 5. Hacker News (`Show HN`)

**Title:** `Show HN: VeriLoop – Zero-dependency deterministic verification gates for AI research loops`

**Body:**
Hi HN,

We built VeriLoop (MIT, pure Python 3.10+ stdlib, zero required `pip install`) to enforce fail-closed verification invariants in autonomous research and paper-drafting loops—from raw training logs to compiled LaTeX PDFs.

When running coding/research agents end to end, the failure modes we kept seeing were silent rather than crash-inducing: scripts that exit 0 with wrong denominators, table entries drifting from raw logs, polishing passes dropping 95% CIs or degrading draft quality, and reviewer-guided editing loops Goodharting proxy acceptance scores by fabricating numbers or citations.

VeriLoop puts deterministic checks (`exit code 2` on violation) ahead of any commit and leaves only non-lexical semantic review to read-only cross-model auditing:
1. **Execution & Binding (`G1–G7`):** SHA-256 claim ledger, Python AST leakage/hardcoding checks, and byte-traced log-to-LaTeX macro binding (`paper_bind.py`).
2. **Manuscript, Citation & Anti-Goodhart (`G8–G10`, `accept-cal guard-step`):** Bidirectional numeric/CI/polarity diff lock against `verified_manifest.json`, 4-layer citation verification with auto-quarantine (`quarantined.bib`), monotonic non-degradation rollback, SHA-256 review protocol receipts, Somers' D rank-consistency floor, and PDF float/2×2 layout checks.
3. **Long-Horizon RSI Guardrails:** Cyclic-permutation judge consistency check (`eval-paper cyclic-check`), read-only ACH verifier decoupling (`eval-paper ach-check`), `ToolCallCollapseMonitor` for inverted-U over-tooling regression, and an 8-point preflight + sealed `python3 -I` verifier generator for offline benchmarks.

Key measurements from committed logs and scripts:
- **1-second anti-Goodhart repro (`examples/truth-locked-paper-compiler/run_demo.py`):** an unconstrained optimization loop commits 3/3 synthetic fabrications (`0.4% -> 98.9%`) and discards 2 legitimate clarity edits; `accept-cal guard-step` rejects 3/3 in `<1 ms` (`$0`) and commits only the 2 valid edits (`0.4% -> 88.1%`).
- **Controlled benchmark (`eval/v3_manuscript_gates/`, Suites A–G, `N=320`):** `100.0%` recall (`150/150`) and `0.0%` FPR (`0/150`) across 26 deterministic gate families (`0.182 ms`/case) + Layer-2 semantic slice. On Suite F (`N=40`), blind `claude-haiku` reached `95.0%` F1 (`4,296 ms`/case) and missed SHA-256 protocol tampering. Monotonic rollback cut polish regressions from `40% -> 0%` (`N=20`).
- **External audit:** Zero-cost audit of 7 official `HKUDS/AI-Researcher` showcase PDFs flagged 25 unlogged or log-exceeding table values (`0/79` AST false positives).
- **Offline benchmark evaluations (official host scorers, `$0` API / `$0` cloud GPU):** AutoResearch Arena `TDC-ADMET-Tox` `0.8751` Macro AUROC (ref `0.8046–0.8493`), `PsyDefDetect` `0.2615` Macro-F1(1–8) (ref `0.1782–0.2282`); Modal L40S isolated `proteingym_task_b` `0.6763` `mean_spearman` (`184s`).

Local reproduction (zero API keys, `157+6` unit tests):
```bash
git clone https://github.com/shangliy/VeriLoop.git && cd VeriLoop
python3 examples/truth-locked-paper-compiler/run_demo.py
./veriloop test
```

Repo: https://github.com/shangliy/VeriLoop
Paper: https://arxiv.org/abs/2611.38363
Interactive audit demo: https://shangliy.github.io/VeriLoop/

Interested in hearing what invariant checks or failure modes others have run into in automated experiment/paper pipelines.

---

## 6. Reddit (`r/MachineLearning` `[P]` / `r/LocalLLaMA`) & HF Daily Papers

- **Reddit `[P]` Title:**
  `[P] VeriLoop: Zero-dependency deterministic verification gates (G1–G10 + anti-Goodhart editing guards) for autonomous research & LaTeX drafting`
- **Hugging Face Daily Papers 2-Sentence Pitch:**
  > Autonomous LLM research and paper-editing loops frequently drift from raw execution logs, drop confidence intervals during revision, or Goodhart proxy reviewer scores via fabricated claims. **VeriLoop** separates zero-dependency deterministic invariants (`G1–G10`, log-to-LaTeX macro binding, anti-Goodhart `accept-cal guard-step`, monotonic rollback, cyclic judge checks, and tool-call collapse early-stop) from read-only cross-model semantic auditing—achieving `100.0%` recall / `0.0%` FPR (`0.182 ms`/case) on an `N=320` controlled benchmark across 26 gate families and catching 25 unlogged table values across 7 external AI-Researcher showcase PDFs.

---

## 7. Current Submission & Release Checklist

- [x] **Papers with Code:** Live at `https://paperswithcode.co/paper/2611.38363` (linked to `shangliy/VeriLoop`).
- [x] **GitHub Topics:** `20/20` topics configured on `shangliy/VeriLoop`.
- [x] **Scale AI RSI Bench:** `VeriLoopHarborAgent v3.2` + Modal proof bundle emailed to `leaderboards@scale.com` (Cc: `seal@scale.com`).
- [x] **ResearchClawBench:** Upstream PR `#18` opened (`InternScience/ResearchClawBench#18`) + evaluation email sent.
- [x] **AutoResearch Arena:** Upstream PR `#12` opened (`agentos-openlab/autoresearch-arena#12`) + verified offline host-scored runs posted for `TDC-ADMET-Tox` (`0.8751`) and `PsyDefDetect` (`0.2615`).
- [x] **arXiv v2 Tarball:** `paper/arxiv_submission.tar.gz` verified clean (`pdflatex` ×2, 14 pages).
- [ ] **arXiv Replacement Upload:** Upload `paper/arxiv_submission.tar.gz` as v2 of `arXiv:2611.38363` (requires author login on arXiv.org).
- [ ] **Hugging Face Daily Papers:** Submit `2611.38363` on `huggingface.co/papers` once v2 is live.
- [ ] **Technical Posts:** Publish X technical thread, Show HN (US Pacific 8–10 AM), and Zhihu technical note.
