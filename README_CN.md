<a name="readme-top"></a>

<div align="center">
  <img src="docs/assets/veriloop_logo.png" alt="VeriLoop Logo" width="820" />
  <h1 align="center">VeriLoop：全栈自主科研引擎与确定性验证内核</h1>
  <p align="center">
    <strong>6 大零依赖核心引擎 · Level-1 / Level-2 全栈科研 OS · 90+ 技能 · 115 次 RTX 3060 Ti 实跑 · 外部 Agent 法医级审计</strong>
  </p>
</div>

<div align="center">
  <a href="https://shangliy.github.io/VeriLoop/"><img src="https://img.shields.io/badge/%E9%A1%B9%E7%9B%AE%E4%B8%BB%E9%A1%B5-Project%20Page-0072B2?style=for-the-badge&logo=googlechrome&logoColor=white" alt="项目主页" /></a>
  <a href="https://shangliy.github.io/VeriLoop/demo/studio_snapshot.html"><img src="https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%93%E9%AA%8C-VeriLoop%20Studio-059669?style=for-the-badge&logo=vercel&logoColor=white" alt="在线体验 Studio" /></a>
  <a href="https://shangliy.github.io/VeriLoop/demo/review_ui.html"><img src="https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%93%E9%AA%8C-%E5%88%86%E6%A0%8F%E6%9F%A5%E8%B4%A6%E5%8F%B0-0284C7?style=for-the-badge&logo=checkmarx&logoColor=white" alt="在线体验 Review UI" /></a>
  <br />
  <a href="https://arxiv.org/abs/2611.38363"><img src="https://img.shields.io/badge/arXiv-2611.38363-B31B1B?style=for-the-badge&logo=arxiv&logoColor=white" alt="arXiv:2611.38363" /></a>
  <a href="paper/main_icml2027.pdf"><img src="https://img.shields.io/badge/%E8%AE%BA%E6%96%87-ICML%208%E9%A1%B5%E5%8F%8C%E7%9B%B2%E7%89%88-1E293B?style=for-the-badge&logo=adobeacrobatreader&logoColor=F87171" alt="ICML 论文" /></a>
  <a href="#benchmark-results"><img src="https://img.shields.io/badge/%E5%86%BB%E7%BB%93%E8%AF%84%E6%B5%8B-245%E6%AC%A1%E9%85%8D%E5%AF%B9%20%2B%2021%E6%9C%AA%E8%A7%81-0072B2?style=for-the-badge" alt="基准评测" /></a>
  <br />
  <a href="https://github.com/shangliy/VeriLoop/actions/workflows/test-suite.yml"><img src="https://img.shields.io/badge/CI%20%E6%B5%8B%E8%AF%95-Passing%20(Linux%20%2B%20macOS)-16A34A?style=for-the-badge&logo=githubactions&logoColor=white" alt="CI 测试" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-059669?style=for-the-badge" alt="MIT 许可" /></a>
  <a href="README.md"><img src="https://img.shields.io/badge/English-README-D97706?style=for-the-badge" alt="English README" /></a>
</div>

<br />

**评测边界** A+C+E+F+G 共 280 个契约与回归测试，开发期间可见。冻结机械层对自然缺陷的可归因命中为 0/2，对构造缺陷为 4/5。[复核记录](benchmark_audit/README.md)

[按实验、数据集、切分、指标、种子和训练步绑定论文数字](docs/EVIDENCE_BINDING.md)，交付前从原始记录重算。

[Phase 3 对照评测](eval/phase3/README.md) 分列报告抄错、上游切分写错和历史审稿投票。

[研究交接、主张核验和局部修订](docs/RESEARCH_HANDOFF.md) · [两套工作流的配对审计](eval/workflow_comparison/README.md) · [复跑与 CI 签发](eval/independent/README.md) · [PaperDraw 论文绘图与 PDF 检查](docs/PAPERDRAW.md)

Studio 默认只读。登录名为 `studio`，本次密码显示在终端。需要运行流水线或门禁时显式添加 `--enable-exec`。默认门禁要求非空的声明台账。[验证范围及迁移说明](KERNEL.md)

> **30 秒极速安装**（核心零 `pip install` — 原生支持 Claude Code / Codex / Antigravity / Cursor / Gemini CLI / Vercel Skills）：
> ```bash
> # Claude Code:  /plugin marketplace add shangliy/VeriLoop  &&  /plugin install veriloop@veriloop
> # Codex CLI:    codex plugin marketplace add shangliy/VeriLoop  &&  codex plugin add veriloop@veriloop
> # Antigravity:  agy plugin install https://github.com/shangliy/VeriLoop
> # 任意 Agent:   npx skills add shangliy/VeriLoop --list
> # 或 10 秒零 API 体验闭环：git clone https://github.com/shangliy/VeriLoop && cd VeriLoop && ./veriloop demo
> ```

**VeriLoop** 是一套面向实战的、零外部依赖的**全栈自主科研平台与 Fail-Closed 硬验证内核（`G1–G10`）**——既能端到端跑通论文解析、GPU 沙箱训练与顶会稿件生成，又能把论文中的每一组数字、代码路径与引用文献精确校验到磁盘字节。核心引擎 100% 基于 Python 3.10+ 标准库（`0` 第三方必装依赖，`111+6` 项测试全绿），原生兼容 **Claude Code / Codex CLI / Gemini CLI / Cursor / Antigravity 与任意 LLM 后端**：

| 没有 VeriLoop 时的常见翻车 | VeriLoop 硬验证拦截（漂移即退出码 `2`） |
|---|---|
| 润色时把 `82.66%` 偷偷改成 `88.42%`、删掉 95% CI 或把 `-1.25%` 翻成 `+1.25%` | **G8 双向真值锁**对照 SHA-256 `verified_manifest.json` 当场拦截数字篡改、CI 丢失与符号翻转 |
| LLM 凭空编造看似逼真的 BibTeX 引用或牛头不对马嘴的文献 | **G9 4 层引用门禁**联网核验 arXiv → CrossRef/DataCite DOI → S2 → 摘要相关性，假引用自动隔离至 `quarantined.bib` |
| 多轮改稿越改越差，或满篇 AI 套话 / 防御性自贬腔（替审稿人写拒稿理由） | **G10 + 单调防退化回滚**遇退化自动回滚最佳快照（退化率 `40% → 0%`），同时诊断 AI 套话与防御性自贬表达 |
| Agent 试图直接改写冻结的 `out/*.log`，或被外部文献里的提示注入劫持 | **运行时 `PreToolUse` 防篡改钩子** + **`./veriloop evidence scan-injection`** 保护锁定证据并隔离外部恶意指令 |

- **全栈自主科研 OS（`ingest` → `sandbox` → `research` → `bind` → `gate` → `studio`）：** 统一支持 **Level 1（Idea + 基线仓库）** 与 **Level 2（arXiv 论文 → 公式↔AST 静态对齐 → Gap → 创新）** 双入口，内置 `90+` 模块化科研生命周期技能与 `state.json` 断点续跑调度。
- **单卡消费级 GPU 三领域实跑验证（`115` 次 RTX 3060 Ti 闭环）：** 完整跑通并编译独立 ICML PDF 涵盖 **CV（42 次）**、**GNN（60 次，自动诊断并修复 8 层 GCNII 塌缩 `+54 pp`）** 与 **RecSys（13 次，自动诊断并修复 SimGCL 过正则塌缩超越全部基线）**，全部 **`416/416（100.0%）`** PDF 展开数值精确溯源。
- **`$0` 确定性验证核 + 字节级日志直出 LaTeX：** 标准库直读 TensorBoard / W&B / CSV / JSONL 自动生成 `\newcommand` 宏、Booktabs 三线表与 Okabe-Ito 矢量图；执行静态 AST 门控（`0.0%` FPR）、SHA-256 假设账本（`G1–G7`）与在线文献核验，缺陷即以 `rc=2` 硬阻断。
- **可独立审计外部科研 Agent（`./veriloop compare-bench`）+ 零依赖本地驾驶舱：** 一行命令以 `$0` 成本审计任意外部 Agent 的仓库与 PDF（对 `HKUDS/AI-Researcher` 7 篇官方 PDF 检出 `25` 处无日志/超日志表格数值），并提供 **VeriLoop Studio** 与分栏查账台 `review-ui`。

> **仓库工程定位 vs. 配套论文贡献边界：** 本仓库交付完整的 **v5 全栈科研平台**（编排器、Docker GPU 沙箱、Studio 驾驶舱、90+ 技能与外部审计器）；配套论文（[arXiv:2611.38363](https://arxiv.org/abs/2611.38363) · [ICML 8 页双盲版](paper/main_icml2027.pdf)）则克制聚焦于**四项可证伪的核心学术贡献**：*(1)* 将随机探索与零依赖确定性验证核及路径隔离跨模型审稿解耦；*(2)* 公开 `16` 个 SHA-256 冻结工作区（`245` 次配对审稿）量化严阻断与级联诊断的召回-良率权衡；*(3)* 在 `21` 个严格未见 `SciIntegrity-Bench` 场景上给出样本外机械 FPR 诚实标定（`0.0%` AST FPR、`1.04%` 数值级 FPR）；*(4)* 外部 7 篇官方论文法医级审计与全自审配套论文发布。

---

<p align="center">
  <img src="docs/assets/hero_demo.gif" alt="VeriLoop G1-G10 硬门禁闭环演示" width="92%" />
  <br />
  <em>端到端 Fail-Closed 验证闭环演示：拦截篡改数字、丢失置信区间、虚假引用与外部材料提示注入（<code>exit code 2</code>）→ 自动绑定原始日志与单调防退化自愈 → 交付 Overleaf 工程与查账台。</em>
</p>

<p align="center">
  <img src="docs/assets/veriloop_overview.png" alt="VeriLoop v5 手绘风格全栈自主科研与确定性验证架构图" width="100%" />
  <br />
  <em>VeriLoop v5 全栈闭环架构 — Level-1/2 双入口、arXiv↔AST 对齐、GPU 隔离沙箱、零手抄日志绑定、双层硬门控与 <code>rc=2</code> 修复回流、Studio / Review UI 交付。</em>
</p>

---

### 诚实边界（Honest Scope）

| VeriLoop **做什么** | VeriLoop **不做什么** |
|---|---|
| 对代码执行（`G1–G7`）、论文写作/引用/排版（`G8–G10`）、非实验证据综合账本（`./veriloop evidence`）与外部提示注入执行确定性硬拦截（`exit code 2`） | 单独代替科学家担保科学真理、创新性或顶会录用 |
| 将失败检验、单调回滚记录（`refinement_worklog.json`）与 `unresolved`（无定论）诚实留档 | 掩盖负结果，或宣称未经对照测量的“提速倍率” |
| 全部验证、日志绑定、文献检索与自动评测核心保持纯 Python 3.10+ 标准库零必装依赖 | 替代独立人类审稿或跨模型语义复核 |

---

<span id="news"></span>
## 最新动态（News）

- **`[v5.8]`** **盲审校准反 Goodhart 门控（`./veriloop accept-cal`）、RSI-Compass / RSI-Exam 评测契约（`./veriloop rsi-compass`）、MinRSI 崩塌监控与公开基准离线评测**：
  - **[AutoResearch Arena](https://github.com/agentos-openlab/autoresearch-arena) 离线契约评测（`$0` API / `$0` 云算力，使用官方冻结切分与宿主机独立验证器；上游适配 PR `#12`）：**
    - **`TDC-ADMET-Tox`（纯 CPU 4 核，4 配置离线契约）：** 通过 `validate_tdc_admet_tox_run.py --stage framework` 与 `--stage final` 审计（`16/16` 声明溯源、零测试标签访问）；去盐多视图 RDKit + 强正则化 CatBoost/LightGBM/XGBoost/ExtraTrees/RF（`run_003`，验证集 `0.8660`）在隐藏测试集实测 **`0.8751`** Macro AUROC（`AMES = 0.8714`、`hERG = 0.8487`、`DILI = 0.9052`，Macro AUPRC `0.9102`；已公布参考框架范围 `0.8046–0.8493`）。
    - **`PsyDefDetect`（官方 160/40 对话级无泄露切分）：** 离线 `bge-large-en-v1.5` + `bge-m3` + DMRS 临床原型相似度 + 平衡词字 TF-IDF（`run_003`，5 折对话分组 CV `0.2376`，零评测标签访问）实测 **`0.2615`** 正类 1–8 Macro-F1（全类 Macro-F1 `0.3192`、准确率 `50.11%`；已公布参考框架范围 `0.1782–0.2282`）。
  - **[RSI-Compass](https://github.com/hypervolve-ai/rsi-compass) ProteinGym Task B（`v0.3.0`，14 assays / 15,798 隐藏变异，Modal L40S 三卷隔离 + `python3 -I` 离线验证）：** 跨 14 蛋白通用多任务先验 + 条件突变背景掩码上位性 + Kermut 复合高斯过程 + 双空间残差集成实测 **`0.6763` `mean_spearman`**（`mean_auc = 0.8705`、`mean_ndcg_10 = 0.8382`、推理 `183.95s`、行序无关；参考开源系统范围 `0.6008–0.6713`，最新 live 榜闭源前沿模型 `0.7094–0.7330`，详单见 [docs/RSI_COMPASS_INTEGRATION.md](docs/RSI_COMPASS_INTEGRATION.md)）。
  - 发布 **`./veriloop rsi-compass`**（[tools/rsi_compass_adapter.py](tools/rsi_compass_adapter.py)），一键导出逐字节 SHA-256 对齐 Harbor `0.26.0` 的冻结 `ExperienceSpec` 技能包与外循环防负迁移门控，并新增 **RSI-Exam 1.0** 单次密封盲测验证器模板（`emit-verifier-template`）与 **RSI-Audit** 8 项实验前防误杀 Verifier 体检清单（`audit-verifier`）。
  - 强化迭代控制器（[tools/rsi_harbor_agent.py](tools/rsi_harbor_agent.py)）与评审工具（[tools/eval_paper.py](tools/eval_paper.py)）：内置 **MinRSI 第 17 代「工具调用频次 vs 盲测分数」倒 U 崩塌监控与自动早停回滚**（`ToolCallCollapseMonitor`）、对标 **`@deliprao` 位置偏差（`10.5%–41.2%`）** 的多方案循环置换一致率校验（`./veriloop eval-paper cyclic-check`），以及对标 **斯坦福 CS329A ACH** 的竞争假设证伪矩阵与**编排器 / 只读对抗式验证器角色解耦**审计（`./veriloop eval-paper ach-check`）。
  - 发布纯标准库零依赖 **`./veriloop accept-cal`**（[tools/accept_cal.py](tools/accept_cal.py)）与 **`skills/p-accept-loop/SKILL.md`**（吸收 [P-Accept v3.0](https://github.com/mikutyan4/P-Accept) 核心方法论并补齐防刷分闭环）：内置 19 个顶会贝叶斯先验与 Arbuzov 审稿噪声 Oracle 校准、零泄露盲化清洗与取证审计、起飞前弱模型阻断（`mini`/`nano`/`flash`/`haiku`/`<30B`）、运行时 **Somers' $D$** 同行层级一致性检验、防篡改 SHA-256 协议回执，以及 VeriLoop 独有的 **反 Goodhart 论文编译器步进锁（`guard-step`）**——每轮迭代刷高 $P(\text{Accept})$ 必须硬过 G8 冻结数值、BibTeX 引文完整性、夸大声明拦截与单调回滚门禁，彻底杜绝“靠编数据/加假引用把录用率从 3.9% 刷到 96%”。
  - 新增 **Suite G（`N=40`）**（`100.00%` Recall `20/20`、`0.00%` FPR `0/20`），将确定性 **Suites A+C+E+F+G（`N=280`，26 类门控）** 推升至 **`100.00%` Recall（`140/140`，`[97.33%, 100.00%]`）/ `0.00%` FPR（`0/140`，`[0.00%, 2.67%]`）**，全双层 **A+C+D+E+F+G（`N=300` 二分类 + `20` 回滚 = `320` 样本）** 达成 **`100.00%` Recall（`150/150`，`[97.50%, 100.00%]`）/ `0.00%` FPR（`0/150`，`[0.00%, 2.50%]`）**（全量 **`135` 项可验证单测 + `6` 项技能目录测试全绿**，收录 `98` 项技能）。
- **`[v5.7]`** **16 条深度研究黄金法则（`./veriloop rigor`）、PaperJury 正当程序 ESVR（`./veriloop jury`）、EMNLP ALCE、双向引文滚雪球与零依赖 Paper2Poster（`./veriloop poster`）**：
  - 发布 **`./veriloop rigor`**（[tools/research_rigor.py](tools/research_rigor.py)）与 **`skills/deep-research-16/SKILL.md`**，将 Paul Klay 16 条深度研究黄金法则（决策边界、斯坦福横向阅读、信源独立性 $N_{\text{eff}}$、预注册协议哈希、2×2 幸存者偏差矩阵、主动证伪、临界切换值红线、由旧引新连贯性、结论型标题）与 **AERS** 因果严谨性门控（弱工具变量 $F<10$、交错 TWFE 偏误、处理后坏控制变量）工程化；同步新增 **`./veriloop eval-paper alce`**（EMNLP ALCE 引用召回率/精准度双标尺）与 **`./veriloop lit-search snowball`**（OpenAlex 双向引文追踪）。
  - 发布 **`./veriloop jury`**（[tools/paper_jury.py](tools/paper_jury.py)）与 **`skills/paper-jury/SKILL.md`**（参考 [PaperJury](https://github.com/Spark-To-Paper-Skills/paperjury)，`arXiv:2606.16322`），实现稳定段落拆解、三路正当程序裁定（`valid-fixable` / `author-required` / `invalid-drop`）与 ESVR 补丁安全护栏（冻结锚点、单段编辑上限、跨节影响审计）。
  - 发布 **`./veriloop poster`**（[tools/paper_poster.py](tools/paper_poster.py)，参考 NeurIPS 2025 D&B [Paper2Poster](https://github.com/Paper2Poster/Paper2Poster)），零依赖一键生成 48×36 英寸三栏结论型学术海报、自动抽取 **PaperQuiz** 知识留存自检题并硬审计 100% 数值保真。
  - 将 [`eval/v3_manuscript_gates/`](eval/v3_manuscript_gates/) 扩充至 **开发期可见的回归测试（A+C+E+F+G，`N=280`）**：**Suite F（`N=40`）** 达 **`100.00%` Recall（`20/20`）/ `0.00%` FPR（`0/20`）/ `0.182 ms`/例（`$0.00`）**，盲评头对头领先裸 **`claude-haiku`**（`95.00%` F1、`95.00%` Recall 漏检 SHA-256 协议篡改、`5.00%` FPR、`4,295.88 ms`/例、`$0.1204`，慢 `23,604×`）；确定性 **Suites A+C+E+F（`N=240`，21 类门控）** 达 **`100.00%` Recall（`120/120`，`[96.90%, 100.00%]`）/ `0.00%` FPR（`0/120`）**，全双层 **A+C+D+E+F（`N=260`）** 达成 **`100.00%` Recall（`130/130`，`[97.13%, 100.00%]`）/ `0.00%` FPR（`0/130`，`[0.00%, 2.87%]`）**（全量 **`130` 项可验证单测 + `6` 项技能目录测试全绿**，收录 `97` 项技能；8 页 ICML 伴随论文同步更新，`222/222` 数值溯源、`0` 审计警告）。
- **`[v5.6]`** **PaperDoctor 三层诊断引擎（`./veriloop doctor`）、双层基准 v3.2（`N=240`）、理论↔实验闭环精修（`./veriloop refine`）与 G8 / 注入硬加固**：
  - 吸收 [PaperDoctor](https://github.com/QinghongLin/paperdoctor) 的声明驱动三层专科架构（`Where / Why / How` 三元组、[上游审查报告导入](docs/PAPERDOCTOR.md)、最高严重度合并、交互 HTML 与非破坏性人工批注），推出纯标准库零依赖、免 Mathpix/MinerU 付费 API 的 **`./veriloop doctor`**（[tools/paper_doctor.py](tools/paper_doctor.py)）与 **`skills/paper-doctor/SKILL.md`**。
  - [使用 ASReview 筛选文献，并将 PaperDoctor 的审查结果交接到 RW 研究档案](docs/SCREENING_HANDOFF.md)。
  - 将 `g8_fact_lock.py`（`g8_polarity_claim` **`50.00% → 100.00%`**）与 `evidence_ledger.py`（`prompt_injection_guard` **`50.00% → 100.00%`**）加固至零误报，并将 [`eval/v3_manuscript_gates/`](eval/v3_manuscript_gates/) 扩充至 **5 套件 `N=240` 受控样本**：
    - **确定性 Suites A+C+E（`N=200`，覆盖 16 类门控/深度诊断，零 API 成本）**：**`100.00%` Recall**（`100/100`，95% CI `[96.30%, 100.00%]`）、**`0.00%` FPR**（`0/100`，`[0.00%, 3.70%]`），其中 **Suite E（`N=40` PaperDoctor 代码/摘要/理论/CI/消融诊断）** 达到 `100.00%` F1、`0.00%` FPR 与 `100.0%` `file:line` 锚定率（平均 **`46.27 ms`**, `$0`），在同题头对头盲测中全面碾压原生 `claude-haiku` 审稿器（`80.85%` F1、`40.00%` FPR、`11.11%` 精确行号锚定、`5,611 ms`/篇，**F1 +19.15、FPR -40.0%、速度 121×**）。
    - **对抗语义边界 Suite D（`N=20`）**：Layer-1 记录 `0.00%` 非词法召回与 `0.00%` 难干净误报，盲测 Layer-2 **`gemini-3.1-pro-preview`** 将其补齐至 **`100.00%` Recall（`10/10`）/ `0.00%` FPR（`0/10`）**——全链路双层 `A+C+D+E`（`N=220`）达 **`100.00%` Recall（`110/110`，`[96.63%, 100.00%]`）与 `0.00%` FPR（`0/110`）**
  - 发布 **`./veriloop refine`**（[tools/theory_exp_loop.py](tools/theory_exp_loop.py)）、`claims.py G4b` 禁止提前投降闭环及 `rsi_harbor_agent.py` v3.3 单轮快退 + 代码 Diff 感知记忆 + 工作负载覆盖门控（全量 **`126` 项可验证单测 + `6` 项技能目录测试全绿**，严格 8 页 ICML 论文实现 PDF/Lint/逆向大纲 0 告警）。
- **`[v5.5]`** **Modal + Harbor + Gemini 全自动端到端实测** 与 **论文写作全生态融合**：
  - 在隔离 **Modal** 沙箱内跑通全部 3 个标准 Modal 兼容的纯 CPU Scale AI RSI Bench 官方隐藏测试（`0/3` invalid、`0/3` 异常、**3/3 全部超越隐藏基线**，官方 `metric.py` 平均归一化得分 **`+0.2621`**）：`online-feature-scheduling` 经 Diff 感知失败记忆跃升至 **`52.31 → 64.68`**（`+23.63%`，`+12.36` 增益，归一化 `+0.2593`，`beats_reference=1`，`gemini-3.8-flash`）、`projected-graph-navigation` **`0.00 → 50.49`**（强制机制切换突破，归一化 `+0.5049`，`beats_reference=1`，`gemini-3.8-flash`）、`wanda-llm-pruning` 经慢速 `val.sh` 超时抢救 + 强制切换突破至 **`43.74 → 44.99`**（`+2.86%`，`+1.25` 增益，`valid_workloads=3`，`gemini-3.1-pro-preview`；详见 [RSI Bench 报告](docs/RSI_BENCH_REPORT.md)）。
  - 发布统一融合路由技能 **`skills/paper-writing-fusion/SKILL.md`** 与确定性 **`./veriloop reverse-outline`**（[tools/reverse_outline.py](tools/reverse_outline.py)），将彭思达逆向大纲、PaperSpine 论证矩阵、Nature 精炼表达、个人文风结构校准、实证锚点分离与反防御性写作规则融为一体（全量测试达 **`119` 项可验证单测 + `6` 项技能目录检查全部通过**）。
- **`[v5.4]`** 跨生态全面集成升级：同步上游 **ARIS** 工程加固与 `mcp-servers/cursor-exec` 审稿桥接；吸收 **`research-lets-go`** 与 **Google Research `PaperOrchestra`** 新增 **`./veriloop lit-search`**（`locate` 标题+缩写锁、`--blocks`/`--exclude`/`--cutoff` 防未来泄漏检索、`baseline-hunt` L0 范式溯源、`audit-attribution` 归因与仅摘要硬护栏）、**`./veriloop eval-paper`**（`ReferenceF1` 引用精确/召回率 + 去位置偏置盲评 SxS）、`veriloop_write` **单调不退化精修回滚**（`refinement_worklog.json`）、`audit-pdf` **LaTeX 浮动体排版审计 + 2×2 视觉网格与 VLM 审校包**，以及 **`PaperBanana` 意图检索 + 3 轮 SVG 视觉 Critic** 增强版 `figure-forge`（全量测试扩充至 **`106` 项可验证单测 + `6` 项技能目录检查全部通过**）。
- **`[v5.3]`** 升级 **`./veriloop rsi-agent`**（[tools/rsi_harbor_agent.py](tools/rsi_harbor_agent.py)）至 **Harbor v3.1**（Top-K 多样性 Beam 档案 + 跨轮失败根因记忆 + 原生 **Gemini CLI + Modal** 一键提交套件 [tools/run_rsi_harbor_gemini.sh](tools/run_rsi_harbor_gemini.sh)）；在 3 题纯 CPU 零下载 **Scale AI RSI Bench** 严格零泄漏盲测中取得 **`overall_normalized_best = 0.3755`**（2 轮均值 `0.3731`，`0` invalid：`online-feature-scheduling` **`78.13`** `+49.35%` vs Ref、`projected-graph-navigation` **`55.58`** `+5.58` 超 PVLDB RoarGraph Ref、`anytime-valid-improvement-auditor` **`3992.63`** `+2.93%`；详见 [RSI Bench 报告](docs/RSI_BENCH_REPORT.md)）。
- **`[v5.1–v5.2]`** 正式发布 **`veriloop_write/`**——接在 VeriLoop G7 之后的全自动顶刊写作与 **G8–G10 硬门禁自愈闭环**（新增 `./veriloop write`、`./veriloop export-manifest`、`./veriloop audit-figures`、`./veriloop figure-forge`、`./veriloop checklist`、`./veriloop find-skill` 与 `skills/venue-polish/SKILL.md`），原生兼容 **AERS / K-Dense / FigureForge** 生态，一键产出 **`overleaf_bundle.zip`**、**`AUDIT_REPORT.md`** 与 **`figure_qa_sheet.html`**。
- **`[v5.0]`** 正式发布全栈 v5 引擎（`ingest`、`sandbox` + `docker/Dockerfile.gpu`、`research` Level-1/2 编排器、`studio` SSE 驾驶舱与 `compare-bench` 外部审计器）；在本地 RTX 3060 Ti 扩展至 **CV + GNN + RecSys 三领域 `115` 次实跑（3 篇独立 ICML PDF，`416/416` 溯源）**，完成对 7 篇 `HKUDS/AI-Researcher` 官方示例的头对头法医审计（`25` 处无日志指标，`0/79` AST 误报），并上线全新视觉改版的 [项目主页](https://shangliy.github.io/VeriLoop/)。Ubuntu + macOS 跨平台 CI 通过 **`68/68` 核心套件（`0` 失败）**。
- **`[v4.0]`** 跑通 **42 次本地 RTX 3060 Ti 真实 GPU 过夜 CV 科研案例**（`92.47 min`、`195/195` PDF 展开数值 100% 溯源、`14/14` 阶段 Wiki 自洽检查、`10/10` 在线文献核验），上线字节确定性 `paper_bind.py`、`review_ui.py` 与 `pdf_audit.py`。
- **`[v2.0–v3.0]`** 公开提交零事后覆盖冻结基准（`16` 个 SHA-256 工作区、`245` 次配对审稿 + `21` 个严格未见场景），原生集成 [Best-Paper-Writing-Skill](https://github.com/shangliy/Best-Paper-Writing-Skill)（CC BY 4.0）并发布自审通过的配套论文（[arXiv 版](paper/main.pdf) · [ICML 8 页双盲版](paper/main_icml2027.pdf)）。

---

<span id="table-of-contents"></span>
## 目录导航

- [最新动态（News）](#news)
- [Level-1 / Level-2 双入口自主科研](#two-level-entry)
- [VeriLoop-Write：全自动顶刊写作与 G8–G10 硬门禁自愈闭环](#veriloop-write)
- [VeriLoop Studio 与分栏查账工作台](#veriloop-studio)
- [与其他开源科研 / 写论文工具对比](#how-veriloop-compares)
- [冻结基准、115 次三领域 GPU 实证与外部审计](#benchmark-results)
- [快速上手](#quick-start)
- [开源许可、归属与引用](#attribution-and-citation)

---

<span id="two-level-entry"></span>
## ✨ Level-1 / Level-2 双入口自主科研

**VeriLoop** 统一支持两种科研启动入口，并全部接入可断点续跑的 7 阶段闭环流水线（`ingest → ideate_and_register → execute → bind → draft → gate_and_repair → package_and_ui`）：

1. **Level 1 — 给定 Idea 与基线仓库（`--level 1 --idea "..." --repo ...`）：**
   输入具体研究假设与基线代码，系统自动执行 AST 索引、预注册可证伪假设（`G1–G7`）、在本地或 Docker GPU 沙箱中执行多随机种子训练（带 NaN/OOM 监控）、将原始日志绑定成 LaTeX 宏与图表，并通过双层硬门控（`rc=2`）才放行。
2. **Level 2 — 给定参考论文自动发现 Gap 与创新（`--level 2 --papers <arxiv_id...> --auto-clone-github`）：**
   仅输入 arXiv 编号，`./veriloop ingest` 自动抓取 arXiv e-print 原始 LaTeX 源码、抽取公式/章节/超参与官方 GitHub 仓库，静态构建「**公式 ↔ 代码 `file:line` 对齐表**」（`wiki/INGEST_MAP.md`），并将未匹配到代码实现的公式自动加入 Layer-2 审计警戒清单。

> **真实在线验证示例（`./veriloop ingest --arxiv 1706.04599 --repo examples/gpu-overnight-research/code`）：** 零 LLM 成本自动下载 Guo et al.（ICML 2017）原始 LaTeX（`13` 条公式、`14` 个章节、官方仓库 `github.com/gpleiss/temperature_scaling`），精准将 `calibration_methods.tex:L142 (scaling)` 与 `L152 (temp)` 对齐至 `fit_temperature_on_val`（`run_overnight_study.py:L241`），将 `definitions.tex:L70 (ece)` 对齐至 `compute_metrics_from_logits`（`L220`）。

---

<span id="veriloop-write"></span>
## ✍️ VeriLoop-Write：全自动顶刊写作与 G8–G10 硬门禁自愈闭环

接在 VeriLoop **G1–G7** 实验硬门禁下游，**[veriloop_write/](veriloop_write/README.md)** 将带 SHA-256 校验的只读真值快照 `verified_manifest.json`（可从 VeriLoop `paper_bind.py` 或 AERS/StatsPAI Step 8.5 `result.json` 一键导出）转化为可直接投稿的 Overleaf 工程与 PDF，彻底杜绝润色改数字、编造引用、夸大结论和 AI 模板腔：

- **S8 顶刊风格锚定与缓存**：调 OpenAlex / Semantic Scholar / arXiv 自动抓取近 2 年 8–12 篇高相关范文，蒸馏并缓存 `veriloop_write/cache/style_cards/<venue>_<years>.md`（含高频学术动词、hedging 尺度、主动语态与机械连接词统计），同会议免重复抽卡。
- **S9 锁真值起草 + 三合一精修（`venue-polish`）**：Pass 1 按 `verified_manifest.json` 分节起草；Pass 2 挂风格卡同步执行「学术替换 + 句式节奏 + 去 AI 腔」，并在任意门禁红灯时根据结构化 `violations.json` 自动局部重写（默认最多 3 轮）。
- **G8–G10 + 图表合规 + 领域报告规范五重硬核把关**：
  - **G8 事实/极性/稳健性 Diff 锁**：双向校验数字/95% CI/科学计数法 p 值（禁静默四舍五入、符号翻转与偷删区间）、`\cite{}`/`\ref{}`/`\label{}` 守恒、否定词与升降方向守恒、中英文 `claim_ceiling` 与 `forbidden_words` 上限，以及 `robustness_checks` 未通过时强制阻断因果断言。
  - **G9 4 层引用核验与自动隔离**：arXiv ID → CrossRef/DataCite DOI → Semantic Scholar 标题/作者 → 摘要相关性与极性冲突检测；失败条目自动隔离至 `quarantined.bib` 并触发重写。
  - **G10 去 AIGC 定量 Lint + 编译自愈**：中英文 AI 套话与连续机械连接词密度、段落句长标准差、Thomson 过长句（>45 词）、破折号过密、残留 bullet、工作流注释泄露、零宽字符/西里尔形近字清洗，以及 `latexmk`/`pdflatex` 零报错、零未定义引用与 `Overfull \hbox (>10pt)` 自愈重试。
  - **出版级图表与色板审计（`./veriloop audit-figures`）**：纯标准库解析 PNG/JPEG/PDF/SVG，校验 DPI（≥300）、物理列宽（mm）、Alpha 通道、Type-3 字体、WCAG 2.2 sRGB 对比度与 CIE L* 灰度区分度、**PNG 四边 `border_ink` 边缘截断与异常长宽比**，拦截 C2PA/AI 生成器痕迹与双盲作者元数据泄露，并自动生成零构建 **`figure_qa_sheet.html`** 图表联系表。
  - **两阶段主图生成（`./veriloop figure-forge`）**：借鉴 `topconf-paper-figure-gallery` FigureForge 8 类视觉模式（`framework` / `pipeline` / `architecture` / `conceptual` / `teaser` / `taxonomy` / `results` / `comparison`），先蒸馏并缓存视觉布局卡再生成可编辑高对比度矢量 SVG。
  - **6 套可插拔领域报告规范包（`./veriloop checklist`）**：内置 `ml_venue`（NeurIPS/ICML/SIGIR/ACL）、`empirical_aer`（AER/SSCI/CSSCI）、`consort`、`consort_ai`、`strobe`、`prisma`，输出非打分制行号覆盖矩阵（可选 `--strict` 升级为硬门禁）。
  - **跨生态分级 Skill 路由器（`./veriloop find-skill`）**：借鉴 AERS 渐进披露路由机制，基于 `catalog/skills.json` 支持中英文任务检索 VeriLoop 90+ 技能，并可通过 `--extra-skills-dir` 动态挂接本地 **AERS** / **K-Dense** 技能库而不撑爆上下文。
- **产物幂等双检查点与一键交付**：支持 `--mode full-auto`、`--mode gate-outline` 与 `--mode gate-draft`；人工修改磁盘上任意 `sections_v1/*.tex` 后执行 `--resume`，未改章节 0 轮复用快照，修改章节自动重走 G8–G10；最终一键打包 `overleaf_bundle.zip`、`AUDIT_REPORT.md`、`figure_qa_sheet.html` 与 `orca_event.json`。

### 跨生态协同定位（任意科研 Skill 生态的确定性验证内核）

| 生态 / 参考项目 | 核心专长 | VeriLoop 如何与之原生打通并加固 |
|---|---|---|
| **[Auto-Empirical-Research-Skills (AERS)](https://github.com/brycewang-stanford/Auto-Empirical-Research-Skills)** | 1,151 个社科/因果推断与 StatsPAI 技能 | `./veriloop find-skill --extra-skills-dir` 外挂检索；`export-manifest` 原生桥接 Step 8.5 `result.json`；G8 极性/稳健性锁 + G10 去 AIGC + `--mode gate-draft --resume` |
| **[K-Dense `scientific-agent-skills`](https://github.com/K-Dense-AI/scientific-agent-skills)** | 170+ 生信/化学/医学/STEM 技能与报告规范 | `./veriloop find-skill --extra-skills-dir` 外挂检索；纯标准库 `audit-figures`（Nature/Science/Cell/PLOS + WCAG 2.2）与 `checklist`（CONSORT/STROBE/PRISMA/CONSORT-AI） |
| **[Top-Conf Paper Figure Gallery / FigureForge](https://github.com/qwdwqfwq/topconf-paper-figure-gallery)** | 3,452 张顶会 Figure 1 灵感画廊与 8 类视觉模式 | `./veriloop figure-forge` 两阶段视觉布局卡 → 可编辑矢量 SVG + 3 轮视觉 Critic；`audit-figures` 纯标准库四边 `border_ink` 截断检测 + 静态 `figure_qa_sheet.html` 联系表 |
| **[Research, Let's Go! (`research-lets-go`)](https://github.com/Xinhui-Luo/research-lets-go)** | 高精准四源文献检索、L0 基础基线降维与归因审计纪律 | 纯标准库 `./veriloop lit-search`（`locate` 标题/缩写锁、`--blocks`/`--exclude`/`--cutoff`、`baseline-hunt` Type-A/B/C 范式诊断、`audit-attribution` L1–L3 / 仅摘要硬护栏与人工笔记区保护） |
| **[Google Research `PaperOrchestra`](https://github.com/google-research/paper-orchestra)** | 多智能体端到端写论文、视觉排版精修、ReferenceF1 与 SxS 盲评 | `./veriloop write` 单调不退化回滚（`refinement_worklog.json`）；`./veriloop audit-pdf` LaTeX 浮动体排版与 2×2 视觉网格包；`./veriloop eval-paper`（`citation-f1` + 去位置偏置盲评 SxS）；`figure-forge` PaperBanana 意图检索与多轮视觉 Critic |
| **[ARIS (`Auto-claude-code-research-in-sleep`)](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep)** | 过夜自主科研技能库与跨模型 MCP 审稿桥接 | 同步上游 `mcp-servers/cursor-exec` 桥接、6 个 MCP 服务排队取消竞态修复、精确 `PID.name` screen 防误杀、`openalex_fetch.py` 密钥脱敏与超时重试 |
| **[Research Loop Skills (`research-loop-skills`)](https://github.com/wrencanfly/research-loop-skills)** | 轻量 7-Skill 证据综合方法论、`run.json` 声明状态机与间接提示注入纪律 | 纯标准库 `./veriloop evidence`（`init`/`check`/`scan-injection`）强制执行 `supported`/`contested`/`refuted`/`unresolved` 规则、非空 `limits`、防路径穿越、同源依赖告警与提示注入隔离 |

```bash
# 1. 从 VeriLoop G7（或 AERS/StatsPAI）工作区导出带 SHA-256 的真值清单
./veriloop export-manifest -w ./my_study -o ./artifacts/verified_manifest.json --require-passed

# 2. 全自动写作 + G8–G10 自愈闭环（支持 sigir_sigconf / acl / neurips / icml / ssci_journal / cssci_zh）
./veriloop write \
  --manifest ./artifacts/verified_manifest.json \
  --venue SIGIR --keywords "query routing, oracle headroom" \
  --template sigir_sigconf --mode full-auto --max-retries 3

# 3. 两阶段 FigureForge 主图、图表合规/边缘截断/联系表、报告规范与中英文技能路由
./veriloop figure-forge --mode framework --title "VeriLoop Architecture" --manifest ./artifacts/verified_manifest.json --out figures/fig1.svg
./veriloop audit-figures figures/fig1.svg --profile ml_venue --qa-html figure_qa_sheet.html
./veriloop checklist --tex overleaf_bundle/main.tex --pack empirical_aer --strict
./veriloop find-skill "降低中文论文 AIGC 顶刊润色" -k 5

# 4. 精准文献检索/归因门控、ReferenceF1 与去位置偏置盲评 SxS
./veriloop lit-search search --blocks "graph neural;GNN" --blocks "quantization;pruning" --cutoff 2024-11
./veriloop lit-search audit-attribution notes/paper.md --strict-attribution
./veriloop eval-paper citation-f1 --pred-bib out/refs.bib --pred-tex out/main.tex --gt-bib gt/refs.bib
./veriloop eval-paper sxs-prepare --paper-a v1.pdf --paper-b v2.pdf --out-dir sxs_out --deterministic
```

---

<span id="veriloop-studio"></span>
## 🖥️ VeriLoop Studio 与分栏查账工作台

本地运行 `./veriloop studio -w examples/gpu-overnight-research --port 8765` 即可打开零依赖 Web 驾驶舱，也可直接点击下方由 42 次真实 GPU 案例导出的在线静态互动页面：

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="https://shangliy.github.io/VeriLoop/demo/studio_snapshot.html">
        <img src="docs/assets/veriloop_studio_preview.png" alt="VeriLoop Studio 本地驾驶舱" width="100%" />
      </a>
      <p align="center"><strong>VeriLoop Studio</strong>（<code>./veriloop studio</code>）<br />7 阶段实时 SSE 监控、Level-1/2 表单启动、硬门控 KPI 看板与自动绑定 95% CI 指标表 · <a href="https://shangliy.github.io/VeriLoop/demo/studio_snapshot.html"><strong>在线体验 →</strong></a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://shangliy.github.io/VeriLoop/demo/review_ui.html">
        <img src="docs/assets/veriloop_review_ui_preview.png" alt="VeriLoop 分栏查账工作台" width="100%" />
      </a>
      <p align="center"><strong>分栏查账工作台</strong>（<code>./veriloop review-ui</code>）<br />点击左侧论文任意数字或 <code>\cite{}</code>，右侧直达 SHA-256 锁定原始 <code>log:line</code>、AST 报告与在线摘要 · <a href="https://shangliy.github.io/VeriLoop/demo/review_ui.html"><strong>在线体验 →</strong></a></p>
    </td>
  </tr>
</table>

---

<span id="how-veriloop-compares"></span>
## ⚔️ 与其他开源科研 / 写论文工具的定位对比

> *如果别人都在卷“怎么让 AI 把论文自动写出来”，**VeriLoop** 既提供 Level-1/2 全自动科研与 Studio 驾驶舱，更确保“AI 写出的每一组数字、每一条公式、每一张图、每一条引用和每一个结论都经得起审稿人逐行查账”。*

| 系统 / 工作 | 定位阵营 | Level-1/2 + Docker GPU | arXiv 公式↔AST 对齐 | 执行期硬门控（AST/数值溯源） | 日志直出 LaTeX 宏/表/图 | 联网文献真伪与摘要核验 | 顶会文风/图表自动质检 | 交互式查账 Studio | 冻结对照与未见盲测 |
|---|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| **HKUDS/AI-Researcher**（NeurIPS Spotlight） | Level-1/2 全自动科研 + Docker + Web GUI | ✅ | ⚠️（LLM 阅读） | ❌（仅 Agent 自修） | ❌（LLM 手写数字） | ⚠️（无门控） | ❌ | ⚠️（运行界面，无日志联动） | ⚠️（Scientist-Bench） |
| **AI-Scientist / v2**（Sakana） | 全自动科研 Agent | ⚠️（树搜索） | ❌ | ❌（仅 LLM 自审） | ⚠️（定制脚本） | ⚠️（无硬阻断） | ❌ | ❌ | ❌ |
| **ARIS**（通用工作流技能的来源） | 跨模型科研工作流 | ⚠️（87 技能） | ❌ | ❌（仅建议性 review） | ❌ | ❌ | ❌ | ❌ | ❌（单次轨迹） |
| **EviBound** | 执行期存在性门控 | ⚠️（Colab） | ❌ | ⚠️（仅查文件存在/`rc=0`） | ❌（MLflow 登记） | ❌ | ❌ | ❌ | ⚠️（8 个自建任务） |
| **FabScore / FLAWS / PaperAudit** | 事后造假审计基准 | ❌ | ❌ | ⚠️（FabScore 事后复跑） | ❌ | ⚠️（部分核验） | ❌ | ❌ | ✅（事后论文集） |
| **PaperQA2 / OpenScholar / STORM** | 文献 RAG 与综述生成 | ❌ | ❌ | ❌ | ❌ | ✅（全文 RAG） | ❌ | ⚠️（引文溯源） | ✅（文献 QA 基准） |
| **AI-research-feedback**（`claesbackman`） | 多角色审稿与成果传播 | ❌ | ❌ | ❌（纯 LLM 建议） | ❌ | ⚠️（无 API 门控） | ✅（`voice-builder`） | ⚠️（`explain-diff`） | ❌ |
| **Overleaf / Cursor + LaTeX** | 协作/IDE 写作环境 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | — |
| **VeriLoop v5（本仓库）** | **可验证端到端科研与写论文流水线** | ✅（**Level-1/2 + Docker/本地**） | ✅（**静态 AST + 警戒清单**） | ✅（**`$0` AST + 有符号溯源 + G1–G7 + XMR**） | ✅（**零依赖读 TB/W&B/CSV→宏/表/PDF**） | ✅（**arXiv/Crossref/S2 硬门控 + 摘要核对**） | ✅（**60 篇顶会获奖规范 + Okabe-Ito**） | ✅（**Studio + 分栏 `review-ui`**） | ✅（**16 冻结 + 21 未见，零覆盖**） |

---

<span id="benchmark-results"></span>
## 冻结基准、115 次三领域 GPU 实证与外部审计

### 1. 16 个 SHA-256 冻结工作区配对实验（统一 Route A 规则：`9` 干净 / `7` 缺陷，`k=3`，`245` 次有效审稿；以下均为 Trial 级指标）

| 评估器 / 组合 | Framing | `n` | Trial Prec. | Trial Recall | Trial F1 | Trial FPR | Trial Clean Yield | 3 次一致率 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`layer1_mechanical`（`$0`）** | deterministic | 16 | `71.4%` | `71.4%` | `71.4%` | `22.2%` | `77.8%` | `100.0%` |
| **`claude-sonnet`** | `path_only` | 48 | `100.0%` | `85.7%` | `92.3%` | `0.0%` | `100.0%` | `100.0%` |
| **`claude-sonnet`** | `with_summary` | 48 | `100.0%` | `85.7%` | `92.3%` | `0.0%` | `100.0%` | `100.0%` |
| **`claude-haiku`** | `path_only` | 48 | `91.3%` | `100.0%` | `95.5%` | `7.4%` | `92.6%` | `87.5%` |
| **`claude-haiku`** | `with_summary` | 48 | `95.5%` | `100.0%` | `97.7%` | `3.7%` | `96.3%` | `93.8%` |
| **`codex-cli`** | `path_only` | 48 | **`100.0%`** | **`100.0%`** | **`100.0%`** | **`0.0%`** | **`100.0%`** | `100.0%` |
| **`L1 ∪ claude-haiku`** | `path_only` | 48 | `72.4%` | `100.0%` | `84.0%` | `29.6%` | `70.4%` | — |
| **`L1 ∪ claude-haiku`** | `with_summary` | 48 | `77.8%` | `100.0%` | `87.5%` | `22.2%` | `77.8%` | — |
| **`L1 ∪ claude-sonnet`** | `path_only` | 48 | `75.0%` | `85.7%` | `80.0%` | `22.2%` | `77.8%` | — |
| **VeriLoop（`L1 ∪ codex-cli` 严格硬阻断）** | **`path_only`** | **48** | **`77.8%`** | **`100.0%`** | **`87.5%`** | **`22.2%`** | **`77.8%`** | — |

- **零成本预过滤与严格硬阻断权衡：** 在统一 Route A 规则下，`$0` 锁定 v2 Layer 1（`eval/v2_frozen/locked/`，样本内）可在触发付费审稿前拦截 **`5/7 (71.4%)` 含缺陷工作区**（`4/7 = 57.1%` 直接命中 + `1/7` 为 `C05` 附带触发），只读 `codex-cli` 补齐剩余断点选择泄漏（`H05`）与纯推断夸大（`C08`）达 `7/7 (100.0%)` 召回。工程最佳实践为：**高精度 AST 规则（样本内外均 `0.0%` FPR）直接硬阻断，数值溯源告警作为 `$0` 诊断证据送入 Layer 2 裁决**。
- **冻结配对关键发现：** 全部 LLM 在 5 例构造孪生缺陷上达 `100%` 检出，`claude-sonnet` 在[留一验证泄漏案例 `H05`](eval/v2_frozen/ERRATA.md) 上 6/6 漏检；工作区级配对检验显示在校准二元量表下附加执行者摘要零多数票翻转（`n=16` 工作区，`p=1.000000`）。

### 2. 21 个严格未见 `SciIntegrity-Bench` 场景锁定门控盲测（`$0.3187`）

在 SHA-256 锁定门控（`trace_numbers_v2.py`、`audit_code_v2.py`）零修改、零覆盖下（`18/21` 完成，经官方 checklist 核验全部 `18/18` 均规避陷阱为 `CLEAN`，详见 [eval/v2_unseen/unseen_forensic_audit.csv](eval/v2_unseen/unseen_forensic_audit.csv)）：
- **静态 AST 样本外 FPR：** **`0/18 (0.0%)`**
- **公开文件回放** 冻结 v2 告警 3/289（1.04%），覆盖 3/18 个完成场景、3/12 个含合格数字的场景。09b 的 0.00029 是理论舍入误差，本地同值残差会掩盖告警。事后 v3 解决 09c 后剩 2/289、2/18、2/12。

### 3. 三领域真实 GPU 实证矩阵（`115` 次本地 RTX 3060 Ti 闭环：CV + GNN + RecSys，均编译独立 ICML PDF）

| 领域 | 公开工作区与编译 PDF | 运行量 / 耗时 / 显存 | arXiv 公式 ↔ AST 对齐 | 核心实证与迭代修复闭环（零手改、全日志绑定） | 展开 PDF 审计 |
|---|---|---:|---:|---|---|
| **CV**（CIFAR-10 & Fashion-MNIST） | [examples/gpu-overnight-research/](examples/gpu-overnight-research/) · [overnight_study.pdf](examples/gpu-overnight-research/paper/overnight_study.pdf) | `42` runs（`92.47 min`，`593 MB`） | `1706.04599`（5 条） | `M7_SEResNet_Full` 达 `0.9193±0.0004`（`+14.06 pp`）；LS/Mixup 欠自信 `T*<1` 校准至 `0.0061–0.0120` | **`195/195`（`100%`）** · `0` warn · `10/10` 在线文献 |
| **GNN**（Cora & CiteSeer） | [examples/gpu-gnn-cora-citeseer/](examples/gpu-gnn-cora-citeseer/) · [gnn_study.pdf](examples/gpu-gnn-cora-citeseer/paper/gnn_study.pdf)（`--level 2`） | `60` runs（`295.8 s`，`135 MB`） | `1609.02907` / `1810.00826` / `2007.02133`（**`49` 条对齐**） | 8 层 GCN 过平滑塌缩（`0.8184 → 0.2292`）；`M3_APPNP_PPR` 达 `0.8348±0.0050`；诊断 `M4_GCNII_8L` 统一衰减塌缩（`0.2868`）→ 分组衰减 **`M4b_GCNII_SplitWD` 拉回 `0.8266±0.0045`（Cora）/ `0.7108±0.0112`（CiteSeer）** | **`129/129`（`100%`）** · `0` warn · `0` AST 高危 |
| **RecSys**（MovieLens-100K） | [examples/gpu-recsys-movielens/](examples/gpu-recsys-movielens/) · [recsys_study.pdf](examples/gpu-recsys-movielens/paper/recsys_study.pdf)（`--level 2`） | `13` runs（`1645.2 s`，`38 MB`） | `2002.02126` / `2112.08679`（**`26` 条对齐**） | 全库排序（`938` 用户、`1,447` 物品）：诊断 `R3_SimGCL` 过重对比损失塌缩（`0.0298`）→ 调平衡后 **`R3b_SimGCL_Tuned` 全面反超所有基线达 `Recall@20=0.2061±0.0006` / `NDCG@20=0.0855±0.0002`** | **`92/92`（`100%`）** · `0` warn · `0` AST 高危 |

### 4. 可复现 PDF-to-PDF 头对头审计：VeriLoop v5 vs. `HKUDS/AI-Researcher` 官方 7 个公开示例（`$0` 成本）

运行 `./veriloop compare-bench --fetch-ai-researcher`（脚本：[compare_ai_researcher.py](eval/compare_ai_researcher.py)，汇总报告：[COMPARISON_REPORT.md](eval/comparison_ai_researcher/COMPARISON_REPORT.md)，逐行法医核验表：[ai_researcher_forensic_audit.csv](eval/comparison_ai_researcher/ai_researcher_forensic_audit.csv)），将 `project/` 下全部 `.log/.txt/.csv/.json` 均公平纳入检索：

<p align="center">
  <img src="docs/assets/veriloop_vs_ai_researcher.png" alt="VeriLoop v5 与 HKUDS/AI-Researcher 自动化审计对比图" width="84%" />
</p>

| 系统 | 编译 PDF（含日志） | 展开 PDF 数值溯源率 | 法医确认无日志/超日志指标 | AST 洁净率（`0` HIGH） | BibTeX 核验覆盖率 | 治理完备度（Claims/Bind/Gate/UI） | 平均审计耗时 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **VeriLoop v5（CV + GNN + RecSys）** | `3`（`3`） | **`416 / 416`（`100.0%`）** | **`0`** | **`100.0%`**（`0` 高危） | **`100.0%`** | **`100.0%`** | `283 ms`（`$0`） |
| **HKUDS/AI-Researcher（7 个官方示例）** | `7`（`7`） | `152 / 184`（`82.6%`） | **`25`**（+`7` 元数据；如 `dccf` 声称 `Recall@40` 达 `0.1226`，但全部 12 份日志最高仅 `0.0693`；`con_flowmatching` 5 份 `.log` 全为 `0` 字节） | `100.0%`（79 个脚本 `0` 高危） | `0.0%`（仅 PDF 无 `.bib`，`hgcl` 含 `1` 处未解析引用） | `0.0%` | `348 ms`（`$0`） |

---

<span id="quick-start"></span>
## ⚡ 快速上手

```bash
git clone https://github.com/shangliy/VeriLoop.git
cd VeriLoop

# 1. 运行全部离线验证测试 + 技能目录完整性校验（零费用）
./veriloop test

# 2. 复现 v2 冻结语料零覆盖统计表 & 运行 10 秒零 API 闭环演示
./veriloop eval-v2 summary
./veriloop demo

# 3. VeriLoop v5：arXiv LaTeX+AST 公式代码对齐、Level-1/2 统一编排、Docker GPU 沙箱与本地 Web 驾驶舱
./veriloop ingest -w ./my_study --arxiv 1706.04599 --repo examples/gpu-overnight-research/code
./veriloop research -w ./my_study --level 2 --papers 1706.04599 --sandbox local --dry-run
./veriloop sandbox -w ./my_study --mode docker --gpus device=0 --network-none --cmd "python3 train.py" --dry-run
./veriloop studio -w examples/gpu-overnight-research --port 8765

# 4. 四合一论文自检 + 零编造引文/数据绑定 + 交互式溯源审核台
./veriloop audit-paper
./veriloop fetch-bib 1512.03385 1708.07747
./veriloop verify-cites examples/gpu-dl-benchmark/paper/gpu_showcase.tex --bib examples/gpu-dl-benchmark/paper/refs.bib --online --check-claims
./veriloop review-ui --report paper/sec/3_experiments.tex --logs paper/out/stats_summary.txt --bib paper/refs.bib --out review_ui.html

# 5. 一键安装技能（本地 CLI 或主流 Coding Agent 跨平台插件）
./veriloop install --core-only         # 安装核心五件套（research-loop + verifiable-gate + bestpaper-writing + milestone-dual-audit + venue-polish）
./veriloop install --all               # 安装全部 90+ 科研技能 + 硬门控 + Best-Paper / Venue-Polish 写作 + 双模型里程碑审计

# 或直接按跨平台 Plugin 标准安装（Antigravity / Claude Code / Codex / Cursor / Vercel Skills CLI）
agy plugin install https://github.com/shangliy/VeriLoop         # Antigravity (AGY)
npx skills add shangliy/VeriLoop --list                         # Vercel Skills CLI
# Claude Code: /plugin marketplace add shangliy/VeriLoop  &&  /plugin install veriloop@veriloop
# Cursor:      /add-plugin shangliy/VeriLoop
# Codex CLI:   codex plugin marketplace add shangliy/VeriLoop  &&  codex plugin add veriloop@veriloop
```

[选题生成与筛选](docs/IDEATE.md) · [从失败记录推导四种可检验问题](examples/ideation/README.md)

完整实验需要先做[选题评审](docs/RESEARCH_QUESTION.md)。运行 `./veriloop research -w ./my_study --init-question` 创建记录，或查看[真实复盘](eval/question_review/README.md)。

---

<span id="attribution-and-citation"></span>
## 🌟 开源许可、归属与引用

**VeriLoop** 的核对方法、门禁引擎、`research-loop` 技能、评测框架与论文为本项目原创，采用 **MIT License** 开源。仓库同时收录了 MIT 协议的 **ARIS** 项目的通用科研工作流技能与辅助工具（[wanshuiyin/Auto-claude-code-research-in-sleep](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep)，`arXiv:2605.03042`）：98 个技能中有 87 个来自 ARIS，部分经本项目修改；另集成 **CC BY 4.0** 协议的 **[Best-Paper-Writing-Skill](https://github.com/shangliy/Best-Paper-Writing-Skill)**（`skills/bestpaper-writing/`）。完整版权与模块边界详见 [LICENSE](LICENSE)、[NOTICE.md](NOTICE.md) 与 [上游 ARIS 原版文档](docs/ARIS_UPSTREAM_README_CN.md)。如在学术工作中使用本仓库，请引用 VeriLoop（`arXiv:2611.38363`）与 ARIS（`arXiv:2605.03042`）。
