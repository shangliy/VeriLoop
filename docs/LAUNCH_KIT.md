# VeriLoop v5.6 全渠道中英文宣发与媒体投稿包（Launch & Media Kit）

> **事实核验基准（所有数字均来自仓库已提交原始日志，可直接复现）：**
> - 论文地址：**`https://arxiv.org/abs/2611.38363`**（v2 更新包已打包至 `paper/arxiv_submission.tar.gz`，正文严格 8 页 ICML 格式，`218/218` 数值 100% 溯源，PDF/Lint/逆向大纲 0 告警）；
> - 核心依赖：**纯 Python 3.10+ 标准库（`dependencies = []`）**，**`123` 项可验证单测 + `6` 项技能目录测试全绿**；
> - 冻结基准（`16` 个 SHA-256 工作区、`245` 次配对审稿）：Layer-1 零成本阻断 **`71.4%`** 缺陷工作区，Layer-2 补全至 **`100.0%`** Recall；`21` 个严格未见 `SciIntegrity-Bench` 场景锁定 v2 达 **`0.0%`** AST 误报、**`0.69%`** 数值级误报（v3 `--data` 消融进一步减半至 **`0.35%`**，`1/289`）；
> - **受控样本外全栈门控基准 v3.1（`eval/v3_manuscript_gates/`，`N = 200`）**：**Suites A+C（`N = 160`，覆盖 11 类确定性门控）**达到 **`100.00%`** Recall（`80/80`，95% Wilson CI `[95.42%, 100.00%]`）、**`0.00%`** FPR（`0/80`）；**Suite D（`N = 20` 语义边界压力测试）**验证 Layer-1 达到 `0.00%` 难干净误报与 `0.00%` 非词法召回，而盲测 Layer-2 **`gemini-3.1-pro-preview`** 补齐至 **`100.00%` Recall（`10/10`）与 `0.00%` FPR（`0/10`）**，实现 `A+C+D`（`N = 180`）全双层 **`100.00%` Recall（`90/90`）/ `0.00%` FPR（`0/90`）**；**Suite B 单调回滚消融（`N = 20`）**将改稿退化率从 **`40.00%`** 降至 **`0.00%`**、G8 事实保真率从 **`60.00%`** 升至 **`100.00%`**、盲评 SxS **`8 胜 12 平 0 负`**；
> - **全生态论文写作融合（`paper-writing-fusion` + `./veriloop reverse-outline`）**：将彭思达逆向大纲、PaperSpine 论证矩阵、Nature 精炼表达、个人文风校准、实证锚点分离与反防御写作转化为零依赖确定性检查；
> - 第三方真实外审：零成本法医审计 **`7` 篇 `HKUDS/AI-Researcher` 官方展示论文**，抓出 **`25` 处无日志/超日志表格数字**（`0/79` AST 误报）；本地 RTX 3060 Ti 三领域（CV / GNN / RecSys）**`115` 次实跑**，**`416/416`（100.0%）** PDF 展开数字溯源；
> - Scale AI **RSI Bench**：纯 CPU 3 题零泄漏本地盲测 **`overall_normalized_best = 0.3755`**；**Live Modal + Harbor + Gemini 全自动端到端实测**（3 题标准 Modal CPU 任务，`0/3` invalid、`0/3` 异常、**3/3 全部超越隐藏基线**，官方平均归一化 **`+0.2621`**：`online-feature-scheduling` **`52.31 → 64.68`** `+23.63%`、`projected-graph-navigation` **`0.00 → 50.49`**、`wanda-llm-pruning` **`43.74 → 44.99`** `+2.86%`）。
> - 项目地址：`https://github.com/shangliy/VeriLoop` · 论文：`https://arxiv.org/abs/2611.38363` · 在线交互主页：`https://shangliy.github.io/VeriLoop/`

---

## 1. 小红书爆款图文稿（直接可用）

### 封面主标题（三选一）
1. **我们用 0 成本工具查了 7 篇 AI 论文，抓出 25 处假数字**
2. **别再让 AI 瞎改实验数据了！给 Claude/Codex 装上硬验证网关**
3. **纯标准库开源：从实验日志到 LaTeX 成稿，10 秒拦截论文造假**

### 正文
最近很多人用 Claude Code / Codex / Gemini 自动跑实验、写论文，但学术界已经爆出不少翻车现场：AI 写出的表格数字根本不在训练日志里、润色时悄悄删掉 95% 置信区间、把“下降”改写成“上升”、甚至凭空编造 BibTeX 引用。

我们开源了 **VeriLoop v5.4**（MIT 协议，纯 Python 3.10+ 标准库零依赖），专门做自主科研与论文写作的 **Fail-Closed 硬验证内核（G1–G10）**，可直接外挂在 **Claude Code / Codex / Gemini / Cursor / Antigravity** 以及 **ARIS / PaperOrchestra / AERS / K-Dense** 之上：

- **实验到 LaTeX 零手抄（G1–G7）**：自动把 TensorBoard / W&B / CSV 日志绑定成 `\newcommand` 宏与 Booktabs 表格，任何数字偏离原始日志直接退出码 `2` 硬阻断；
- **写稿/润色防越改越差（G8–G10 + 单调回滚）**：锁死数字/符号/95% CI/p 值，4 层联网核验引用并自动把假文献隔离到 `quarantined.bib`，中英文去 AI 腔；如果某轮改稿导致质量退化，**自动回滚**到最佳快照；
- **精准文献检索与归因护栏（`./veriloop lit-search`）**：单篇标题+缩写精准定位、时间截止防未来引用泄漏、`Type-A/B/C` 最小 L0 基线溯源、强制拦截仅读摘要就乱下审稿结论；
- **一键论文体检与盲评（`./veriloop audit-pdf` & `eval-paper`）**：检查图表是否掉到 Conclusion 之后、生成 2×2 视觉排版网格、计算引用 `ReferenceF1` 与去位置偏置盲评 SxS。

**实测数据（全部日志已开源可复现）：**
- 零成本审计 7 篇官方 `AI-Researcher` 展示论文：**抓出 25 处无日志表格指标**，79 个脚本 0 误报；
- 本地 RTX 3060 Ti 三领域（CV/GNN/RecSys）115 次实跑：**416/416（100%）** PDF 展开数值可点击溯源；
- `N=160` 受控样本外 11 类门控故障注入基准（Suites A+C）：**100.00% Recall / 100.00% Precision / 0.00% FPR**（另配 `N=20` 语义边界压力测试）；单调回滚将改稿退化率从 **40% 压到 0%**；
- 10 秒零 API 体验闭环：
  ```bash
  git clone https://github.com/shangliy/VeriLoop.git && cd VeriLoop
  ./veriloop demo
  ```

👉 GitHub 搜 **`shangliy/VeriLoop`**，主页 `shangliy.github.io/VeriLoop` 可直接在线体验交互式分栏查账台（点击论文数字直跳原始 log 行号）！欢迎 Star 和提 Issue～

**标签**：`#AI科研` `#论文写作` `#开源项目` `#ClaudeCode` `#学术诚信` `#科研工具` `#GitHub开源` `#机器学习`

---

## 2. 知乎深度技术长文大纲与首屏正文

### 标题
**AI 自动写论文幻觉率高达 21.2%？我们开源了 VeriLoop：从实验日志到 LaTeX 成稿的 G1–G10 全链路确定性验证内核**

### 首屏引子（直接切痛点）
过去一年，从 AI Scientist、AI-Researcher 到 ARIS 和 Google Research 的 PaperOrchestra，多智能体已经能端到端跑通“看论文 → 写代码 → 训模型 → 产出 LaTeX PDF”。但在真实审计中，一个致命问题正在蔓延：**流畅的学术行文掩盖了静默的数据与方法学造假**。

我们用纯确定性脚本零成本审计了 7 篇公开的 `HKUDS/AI-Researcher` 官方展示论文，就在其中 3 篇里抓出了 **25 处原始训练日志中根本不存在或超出日志最大值的表格指标**（同时对 79 个 Python 脚本保持 **0 误报**）。而在更隐蔽的写作润色阶段，LLM 还经常在“改写句子”的过程中静默四舍五入小数、丢失 95% 置信区间、反转因果极性，甚至越改质量越差。

因此，我们开源了 **VeriLoop v5.4**（MIT License，纯 Python 3.10+ 标准库零依赖核心）：不试图替代你喜欢的科研 Agent，而是给所有科研 Agent（Claude Code / Codex / Gemini / Cursor / ARIS / PaperOrchestra / AERS）装上一个 **Fail-Closed 硬验证与闭环治理内核**。

### 正文 5 段结构
1. **为什么“存在性检查”和“纯 LLM 互审”都不够？**（拆解 `analyze_flame.py` 除错全局样本量返回退出码 0、`720.591 vs 720.587` 微小篡改、以及非配对评测导致的漂移混淆）。
2. **VeriLoop 双层架构：Execution（G1–G7）+ Manuscript/Citation/Visual（G8–G10）**（配图 `docs/assets/veriloop_overview.png`）。
3. **最新 v5.4 跨生态能力拆解**：
   - 借鉴 `research-lets-go` 的 `./veriloop lit-search`（`locate` / `--blocks` / `--cutoff` / `baseline-hunt` / 归因与仅摘要硬护栏）；
   - 借鉴 Google `PaperOrchestra` 的 **单调不退化回滚（`refinement_worklog.json`）**、**PDF 视觉排版与浮动体检查**、**`ReferenceF1` + 去位置偏置盲评 SxS**；
   - 借鉴 `PaperBanana` 的 **FigureForge 意图检索 + 3 轮 SVG 视觉 Critic**；
   - 同步上游 **ARIS** 工程加固与 `cursor-exec` MCP 桥接。
4. **实证结果汇总（4 组公开可复现数据）**：
   - 16 个 SHA-256 冻结工作区（245 次配对审稿）+ 21 个未见 `SciIntegrity-Bench` 场景；
   - `N=160` 11 类门控故障注入样本外评测（100.00% Recall / 100.00% Precision / 0.00% FPR）+ `N=20` 语义边界压力测试 + `N=20` 单调回滚消融（退化率 40% → 0%，SxS 8 胜 12 平 0 负）；
   - RTX 3060 Ti 三领域 115 次实跑（416/416 溯源）+ 7 篇 AI-Researcher 外审实锤；
   - Scale AI RSI Bench 纯 CPU 盲测 `0.3755`（0 invalid）。
5. **10 秒本地复现与开源地址**：给出 `./veriloop demo`、`./veriloop test`、GitHub 链接与在线交互主页链接。

---

## 3. 科技媒体投稿包（机器之心 / 量子位 / 新智元 / PaperWeekly）

- **投稿标题**：*零成本抓出 AI 自动论文 25 处“凭空数字”：全链路科研硬验证内核 VeriLoop v5.4 开源*
- **核心亮点（3 句话电梯演讲）**：
  1. **直击 AI 科研信任危机**：纯 Python 标准库零依赖、Fail-Closed 退出码 `2` 硬门控，覆盖「文献检索 → 代码 AST → GPU 训练日志 → LaTeX 宏绑定 → 顶刊写作 G8–G10 → 单调回滚与视觉排版审计」全链路。
  2. **硬核实证而非 PPT 演示**：16 冻结工作区 245 次配对审稿、21 未见盲测、`N=160` 11 类全栈门控故障注入样本外 **100.0% Recall / 100.0% Precision / 0.0% FPR**（`N=20` 语义边界压力测试刻画 Layer-1/Layer-2 边界）、单调回滚将改稿退化率压至 **0%**，并在外部零成本审计 7 篇官方 AI-Researcher 论文中抓出 25 处无日志指标。
  3. **开放兼容全生态**：原生打通 Claude Code / Codex / Gemini / Cursor / Antigravity，兼容 ARIS、PaperOrchestra、AERS、K-Dense 与 Scale AI RSI Bench Harbor 接口。
- **附带素材清单**：
  - 仓库：`https://github.com/shangliy/VeriLoop`
  - 在线交互主页（含点击数字溯源 Demo）：`https://shangliy.github.io/VeriLoop/`
  - 伴生论文 PDF：[paper/main_icml2027.pdf](https://github.com/shangliy/VeriLoop/blob/main/paper/main_icml2027.pdf)
  - 高清配图：`docs/assets/veriloop_overview.png`、`docs/assets/veriloop_studio_preview.png`、`docs/assets/veriloop_review_ui_preview.png`

---

## 4. X / Twitter 精简单条爆款短推（280 字符精准卡位）+ 5 条 Thread

> **配图建议**：直接附 [`docs/assets/hero_demo.gif`](assets/hero_demo.gif)（1200×675 动态演示，153 KB）或 [`docs/assets/social_preview.png`](assets/social_preview.png)（1280×640 静态卡片，同时建议上传至 GitHub 仓库 Settings → Social preview）。

### 单条直发版 — English（254 / 280）
```text
We built VeriLoop: a zero-dependency fail-closed verification kernel (G1–G10) for AI research agents.

Every number traces to a raw log. Fake citations get quarantined. Regressive edits revert.

Paper: https://arxiv.org/abs/2611.38363
Code: https://github.com/shangliy/VeriLoop
```

### 单条直发版 — 中文（208 / 280）
```text
开源了 VeriLoop v5.4：零依赖、Fail-Closed 的 AI 科研与论文硬验证内核（G1–G10）。

每个数字直连原始日志，假引用自动隔离，改稿退化自动回滚，「无定论」也是合法结案。10 秒本地试跑：./veriloop demo

https://github.com/shangliy/VeriLoop
```

### 完整 5-Tweet Thread（English）

**Tweet 1 (Hook)**
Autonomous AI research agents can now write code, run GPUs, and compile LaTeX PDFs end to end.
But when we ran a $0 deterministic audit on 7 official AI-Researcher showcase papers, we caught **25 table metrics missing from (or exceeding) their raw execution logs**—with **0/79 AST false positives**.

Introducing **VeriLoop v5.4** (MIT, zero-dependency Python 3.10+ stdlib): a fail-closed verification kernel (G1–G10) for autonomous research & paper writing. 🧵👇
https://github.com/shangliy/VeriLoop

**Tweet 2 (How it works — G1–G10)**
Why don't artifact checks or LLM self-review catch silent fabrication?
- Existence checks pass scripts with broken denominators (exit code 0).
- LLM polishers silently round decimals, drop 95% CIs, flip causal polarity, or degrade drafts across rounds.

VeriLoop splits governance into **zero-cost deterministic gates** (SHA-256 claim ledger, signed log-to-LaTeX binding, AST hygiene, G8 fact/CI/polarity lock, G9 4-layer citation quarantine, G10 de-AIGC + monotonic rollback) + **path-isolated cross-model auditing**.

**Tweet 3 (Hard numbers — all logs committed)**
Zero-override evaluation results:
• 16 SHA-256 frozen workspaces (245 paired trials): Layer-1 blocks 71.4% of defects at $0; Layer-2 reaches 100.0% recall.
• 21 unseen SciIntegrity-Bench scenarios: 0.0% AST FPR, 0.69% number-level FPR.
• N=160 controlled 11-gate fault-injection suite (Suites A+C): **100.0% Recall, 100.0% Precision, 0.0% FPR** (+ N=20 semantic-boundary stress test).
• N=20 polish ablation: monotonic rollback cuts draft regression **40% → 0%**, boosting G8 fact fidelity **60% → 100%** (blind SxS: 8W / 12T / 0L).

**Tweet 4 (Interoperability, not another walled garden)**
VeriLoop v5.4 plays nicely with your entire research stack:
• Plugs into Claude Code, Codex CLI, Gemini CLI, Cursor (`cursor-exec` MCP), and Antigravity
• Integrates precision retrieval & attribution guardrails (`lit-search`), `ReferenceF1` + position-debiased blind SxS (`eval-paper`), PDF 2×2 layout audits (`audit-pdf`), and PaperBanana-style SVG visual critic (`figure-forge`)
• Ships a Harbor v3.1 agent for Scale AI RSI Bench (`0.3755` blind hidden score across pure-CPU tasks, 0 invalid)

**Tweet 5 (Try it in 10 seconds)**
Zero `pip install`. 106+6 tests passing. Full interactive split-pane Audit Workbench (click any PDF number → jump straight to `log:line`):

```bash
git clone https://github.com/shangliy/VeriLoop.git && cd VeriLoop
./veriloop demo
```

Interactive homepage: https://shangliy.github.io/VeriLoop/
Companion paper: https://github.com/shangliy/VeriLoop/blob/main/paper/main_icml2027.pdf

---

## 5. Hacker News (`Show HN`)

**Title:** `Show HN: VeriLoop – Zero-dependency fail-closed verification kernel for AI research agents`

**Body:**
Hi HN,

We built VeriLoop (MIT, pure Python 3.10+ stdlib core, zero required `pip install`) to stop autonomous coding/research agents from silently fabricating statistics, corrupting formulas, or hallucinating citations on the way from training logs to LaTeX PDFs.

Most existing research-agent guardrails either check file existence (which passes scripts that divide by the wrong sample size and exit 0) or ask an LLM reviewer to skim a prose summary (which misses silent rounding, dropped confidence intervals, and fabricated citations).

VeriLoop enforces fail-closed deterministic gates (`exit code 2` on drift) across the full lifecycle:
1. **Execution & Binding (G1–G7):** SHA-256 claim ledger, Python AST anti-fabrication/leakage checks, and byte-traced log-to-LaTeX macro binding (`paper_bind.py`).
2. **Manuscript, Citation & Visual Gates (G8–G10):** Bidirectional number/CI/p-value/polarity diff lock against a SHA-256 `verified_manifest.json`, 4-layer citation verification (arXiv → CrossRef/DataCite DOI → Semantic Scholar → abstract relevance) with auto-quarantine to `quarantined.bib`, monotonic non-degradation rollback (reverts if a polish pass lowers quality), LaTeX/PDF float-placement + 2×2 visual grid audits, and WCAG-checked SVG figure critique.
3. **Evaluation & Interop:** `eval-paper` (`ReferenceF1` + position-debiased blind SxS), `lit-search` (title/acronym lock, OpenAlex concept blocks, temporal `--cutoff` anti-leakage, L1–L3/abstract-only attribution guardrail), and MCP review bridges for Claude, Codex, Gemini, and Cursor.

A few concrete numbers from our committed zero-override benchmarks:
- External zero-cost forensic audit of 7 official `HKUDS/AI-Researcher` showcase PDFs flagged **25 unlogged or log-exceeding table values** across 3 papers with **0/79 AST false positives**.
- On 16 SHA-256 frozen workspaces (245 paired trials), zero-cost Layer 1 blocks **71.4%** of defective workspaces before paid review; read-only cross-model auditing brings recall to **100.0%**.
- On an `N=160` controlled fault-injection benchmark across 11 deterministic gates (Suites A+C), VeriLoop achieves **100.0% recall, 100.0% precision, 0.0% FPR** (while an `N=20` adversarial semantic-boundary slice records 0.0% hard-clean FPR and 0.0% non-lexical recall, explicitly delineating where Layer-2 cross-model review remains necessary). On `N=20` multi-round polish trajectories, monotonic rollback eliminates regressions (**40% → 0%**).

You can run the 10-second offline walkthrough or the full 106+6 test suite with no API keys:
```bash
git clone https://github.com/shangliy/VeriLoop.git && cd VeriLoop
./veriloop demo
./veriloop test
```

Interactive audit demo: https://shangliy.github.io/VeriLoop/
Repo: https://github.com/shangliy/VeriLoop

Would love feedback from anyone running autonomous research loops or auditing LLM-written papers.

---

## 6. Reddit (`r/MachineLearning` [P] & `r/LocalLLaMA`) + HF Daily Papers Pitch

- **Reddit `[P]` Title:** `[P] VeriLoop v5.6: Zero-dependency deterministic verification gates (G1–G10) for autonomous research & LaTeX paper writing (100% recall / 0% FPR on N=160 fault-injection + N=20 semantic-boundary suite + forensic audit of 7 AI-Researcher papers)`
- **Hugging Face Daily Papers 2-Sentence Pitch:**
  > Autonomous LLM research agents frequently fabricate unlogged statistics, drop confidence intervals during prose polishing, or introduce subtle calculation bugs that pass standard AI review. **VeriLoop** pairs a zero-dependency deterministic verification kernel spanning execution (`G1–G7`) and manuscript/citation/layout/security governance (`G8–G10` with monotonic non-degradation rollback) with path-isolated cross-model auditing, catching 71.4% of workspace defects at $0 cost (100.0% with Layer-2), 100.0% of controlled 11-gate faults (`N=160`, 0.0% FPR) alongside an explicit `N=20` semantic-boundary slice, and 25 unlogged table metrics across 7 external AI-Researcher showcases.

---

## 7. 48 小时发布执行清单（建议顺序）
1. **T+0h**：推送优化后的伴生论文至 **arXiv**，创建 GitHub Release **`v5.4.0`**（附 `docs/assets/veriloop_overview.png` 与 10 秒终端录屏 GIF）。
2. **T+2h**：arXiv 编号生效后第一时间提交 **Hugging Face Daily Papers** 与 **PapersWithCode**。
3. **T+4h**：英文圈同步发 **X Thread** + **Hacker News `Show HN`**（建议美西早 8–10 点）+ **Reddit `r/MachineLearning` / `r/LocalLLaMA`**。
4. **T+6h**：中文圈同步发 **小红书图文** + **知乎长文** + 向**机器之心/量子位/新智元/PaperWeekly** 投递第 3 节投稿包。
5. **T+24h–48h**：提 PR 将 VeriLoop 收录至 `awesome-llm-agents`、`awesome-ai-research-agents`、`awesome-mcp-servers`（附 `cursor-exec` / `antigravity-exec` / `codex-exec`）与 Claude/Codex Skills 目录。
