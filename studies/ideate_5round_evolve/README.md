# VeriLoop 5-Round Cold-Start Cross-Domain Ideation Evolution Study (`agent` / `recommendation` / `GR`)

本实验完整记录了基于 Round-0 三模型对抗审稿反思后的 **VeriLoop 构思工具链全面升级**，以及升级后在 **`agent` / `recommendation` / `GR`（Generative Recommendation）** 三个领域连续执行 **5 轮「冷启动新 Idea 生成 → 严格门控 → 三模型干净冷启动评估 → 记忆沉淀与反思 → 下一轮优化」** 的全流程真实结果（零润色、全 SHA-256 存证）。

---

## 一、本次 VeriLoop 工具链升级清单

针对此前 Round-0（`studies/agent-swarm-evolution/multi_model_eval/`，三模型均分 `2.50/10`、`Clear Reject × 3`）暴露的 5 类根因，我们落地了以下确定性工程升级并全部通过单测（`tests/verifiable/test_idea_evolve.py`）：

1. **Stage 2 严格新颖性与反物理学包装门控（`tools/idea_mechanism.py`，`--strict-novelty`）**
   - 新增 `UNVERIFIED_LAW_CLAIM`：凡声称 `phase transition` / `scaling law` / `universal law` 却缺少 `extrapolation_prediction` 一律拦截；
   - 强制校验 `domain_physics_gap`（抽象模型假设 vs. 目标系统物理约束 vs. 机制为何必须依赖该物理约束）、双通道 `prior_art_audit`（经典根源 + 2025–2026 前沿 + 显式差异化）及 `matched_control_plan`。
2. **Stage 2.5 无状态三模型干净冷启动 Area Chair 评审面板（`tools/idea_panel.py`，`./veriloop ideate workflow panel`）**
   - 并行调用无记忆无工具的 `claude -p --tools ""`（`claude-opus-5.5`）与 `codex exec --skip-git-repo-check`（`openai-codex-gpt-6-luna`），并支持 `--extra-review` 聚合隔离的第三模型家族（Fresh Isolated Gemini Subagent）；
   - 严禁向评审模型泄露轮次号、历史反思或优化轨迹；每份面板输出均生成结构化分数、撞车风险 %、`failure_tags` 与 SHA-256 不可篡改回执（`panel_receipt.json`）。
3. **Stage 3 微先导实验三重加固（`tools/idea_evolve.py`）**
   - `sanity_null` 零基线/泄露门控：若无通信/随机基线已超阈值，直接判 `invalid_benchmark`（`SANITY_NULL_LEAKED`）并中止；
   - `matched_control` 同构对照组：击败 baseline 与 cheapest rival 但败给同预算对照组时，判 `KILL`（`lost_to_matched_control`）；
   - `loo_ablations` 留一消融必要性门控：删掉任一组件后分数不降反升，直接判 `REVISE_THEORY`（`redundant_component`）。
4. **Stage 4 失败记忆接入冷启动评审标签（`tools/idea_evolve.py`）**
   - `evolve-record --panel` 直接校验并写入 Stage-2.5 拒稿记录；`evolve-consolidate` 在 `evolution_priors.json` 与 `evolution_brief.md` 中自动统计并警示高频 `recurring_panel_failure_tags`。

---

## 二、Round-0 → Round-5 全量三模型冷启动轨迹（真实原始分）

> **评测协议**：每轮均从 Stage 1（真实 InsightPro API 采样 + 实时文献检索）冷启动生成**全新未见 Idea**，通过 Stage 2 `--strict-novelty --memory` 门控后，提交给完全隔离的三位冷启动顶级会议 Area Chair（Claude Opus 5.5 × OpenAI Codex `gpt-6-luna` × Isolated Gemini），随后记录进 `memory/evolution_ledger.jsonl` 并做下一轮优化。

| 轮次 | 领域 | 提案核心 | 均分 (Overall) | Novelty | Soundness | Significance | 撞车风险 | 分模型得分 (Claude / Codex / Gemini) | 裁决分布 (BR / CR) | 核心共识缺陷标签 |
|---|---|---|---:|---:|---:|---:|---:|---|---|---|
| **R0 (升级前基线)** | `agent` | *Less Connection, More Collective Intelligence* | **2.50** | 2.00 | 3.00 | 3.67 | — | 2.5 / 2.0 / 3.0 | 0 BR / 3 CR | `SCOOPED_CLASSIC`, `PHYSICS_WASHING`, `MISSING_MATCHED_CONTROL`, `TOY_TO_LLM_GAP`, `REDUNDANT_COMPONENTS` |
| **R1** | `agent` | *Shared-Prior Diversity Ceilings* | **3.33** | **4.00** | 3.33 | 5.00 | **48.3%** | 4.0 / 3.0 / 3.0 | 1 BR / 2 CR | `SCOOPED_CLASSIC`, `UNFALSIFIABLE_CLAIM`, `MISSING_MATCHED_CONTROL`, `WEAK_BENCHMARK_PLAN`, `PHYSICS_WASHING` |
| **R2** | `recommendation` | *GradCV-DR: Gradient-Space Control-Variate Shrinkage* | **2.67** | 3.33 | 3.00 | 3.67 | 78.3% | 3.0 / 2.0 / 3.0 | 0 BR / 3 CR | `SCOOPED_CLASSIC`, `PHYSICS_WASHING`, `COST_OR_SCALING_FLAW`, `WEAK_BENCHMARK_PLAN`, `MISSING_MATCHED_CONTROL` |
| **R3** | `GR` | *SurvBeam: Exact Leaf-Consistent Subtree-Survival Decoding* | **3.33** | 3.00 | **4.00** | 4.00 | 75.0% | 4.0 / 2.0 / 4.0 | **2 BR** / 1 CR | `SCOOPED_CLASSIC`, `SCOOPED_2025_2026`, `MISSING_MATCHED_CONTROL` |
| **R4** | `agent` | *PSDA-GRPO: Oracle-Free Patch-Support Differential Auditing* | **3.67** | 3.67 | 3.33 | **5.33** | 71.7% | 4.0 / 3.0 / 4.0 | **2 BR** / 1 CR | `SCOOPED_CLASSIC`, `MISSING_MATCHED_CONTROL`, `WEAK_BENCHMARK_PLAN` |
| **R5** | `GR` | *ResLeaf-GR: Quantization-Residual Leaf Anchoring*（含真实 RQ-VAE 预诊断） | **3.33** | 3.67 | 3.67 | 4.33 | 73.3% | 3.0 / 3.0 / 4.0 | 1 BR / 2 CR | `SCOOPED_CLASSIC`, `SCOOPED_2025_2026`, `MISSING_MATCHED_CONTROL`, `PHYSICS_WASHING` |

> *缩写说明*：`BR` = Borderline Reject（4分），`CR` = Clear Reject（2–3分）。全部原始 SHA-256 存证见 [trajectory.json](trajectory.json)、[evolution_priors.json](memory/evolution_priors.json) 及各轮目录 `round_*/panel_receipt.json`。

---

## 三、诚实诊断：什么真的变好了？什么撞上了硬天花板？

### 1. 可验证的正向提升（R0 → R1–R5）
- **整体质量中枢上移**：升级后 5 轮平均分 `3.27/10`（最高 R4 **`3.67/10`**，较 R0 基线 `2.50` 提升 **`+1.17`**）；`Borderline Reject` 票数从 R0 的 `0/3 (0%)` 提升至 R1–R5 的 `6/15 (40%)`（R3/R4 均拿到 **2/3 Borderline Reject**）。
- **分维度均有突破**：`Novelty` 峰值 `2.00 → 4.00`（R1）；`Soundness` 峰值 `3.00 → 4.00`（R3，且 R5 Gemini 给出单评委最高 `5/10`）；`Significance` 峰值 `3.67 → 5.33`（R4，Gemini 给出 `6/10`）；R3/R4 的 Claude 与 Gemini 均实现了 **零 `PHYSICS_WASHING`**。
- **Stage 2 确定性防线 100% 生效**：所有 5 轮均通过了 InsightPro SHA-256 真实溯源校验与 `--strict-novelty` 校验，成功消除了早期的空壳引用、无外推预测的“伪定律”和无对照组提案。

### 2. 本次实验发现的最关键科学洞察：**「单次冷启动文本提案 3.7/10 天花板」**
尽管每一轮都根据上一轮三模型审稿做了扎实的反思与优化，但 **5 轮全新冷启动 Idea 全部停留在 `2.67–3.67/10`（Clear/Borderline Reject）**。合并 5 轮 15 份冷启动审稿的 `recurring_panel_failure_tags` 后，根因惊人一致：

| 高频缺陷标签 | 出现轮次 | 为什么「单次文本反思 + 换新题」打不穿？ |
|---|---:|---|
| **`SCOOPED_CLASSIC` / `SCOOPED_2025_2026`** | **5/5 轮** | 关键词检索只能避开**同名**论文，抓不到相邻社区里**不同名字、数学同构**的经典/前沿工作（R1 撞 Kish 1965 / Breiman 2001；R2 撞 Tan 2006 / Peters & Schaal 2008 / Gupta RecSys 2024；R3 撞 Mohri 2002 WFST weight pushing / Park NeurIPS 2024 GAD / Loula ICLR 2025 SMC；R4 撞 AlphaCode 2022 / MBR-EXEC 2022 / PATCH-SIM 2018；R5 撞 IVF-PQ 2011 / COBRA 2025 / LIGER 2024 / LETTER）。 |
| **`MISSING_MATCHED_CONTROL`** | **5/5 轮** | 单次撰写时作者总会遗漏某一个“最便宜但数学等价”的强对照（例如 R5 中 Claude 与 Gemini 均指出缺少无归一化全维 `DenseLeaf` + Sinkhorn `LETTER` + `COBRA/LIGER`）。 |
| **隐蔽代数退化 / 符号漏洞** | **R4 & R5 实锤** | 单次生成几乎必然留下隐蔽数学漏洞，但冷启动强模型 20 秒就能击穿：R4 存在 GRPO 组内相对优势符号反转问题；**R5 中 Claude 与 Gemini 独立抓到同一个致命代数 bug**——在同一冲突桶 $B(p)$ 内，前缀重构 $\sum_\ell q_\ell(c_\ell)$ 是常数，因此无归一化 softmax 下 $r(y)^\top U h = e(y)^\top U h - \text{const}(p)$ 与 `RawLeaf` **数学恒等**；而且减去桶均值在纯随机噪声上也会由代数恒等式强行压低余弦到 $-1/(|B|-1) \approx -0.24$，再做 L2 归一化反而把近中心样本放大成随机噪声！ |
| **零实证对比分数（Pitch-Only Ceiling）** | **5/5 轮** | 哪怕像 R5 跑了真实 RQ-VAE 数据集预诊断，只要还没有真跑出**与最硬前沿对照组的实证涨点**，严苛的顶会 Area Chair 就绝不会给单页 Idea 文本打出 `>= 6/10`（Accept）。 |

---

## 四、下一步架构演进：如何从 `3.7/10` 突破到 `7.0+/10`（Accept）？

5 轮实验清晰证明了一件事：**「每轮换全新题的 1-shot 构思进化」只能验证跨领域记忆迁移（已验证从 `2.50` 抬升至 `3.67`），但无法单靠改 prompt 跨过 `6/10` 接收线**。要把一个真实 Idea 推到顶会接收水平，下一步必须切换为 **「同题多轮对抗修复 + 真实对照组微先导实证」** 闭环：

1. **把 Stage-2.5 `workflow panel` 前置为「定稿前代数与跨学科撞车杀手门控」**：对同一个候选核做 2–3 轮「三模型挑刺 → 修掉代数退化与撞车点 → 补齐最强同构对照」，直到冷启动面板给到 `>= 5.5/10` 再动工写大规模实验。
2. **从本轮 5 个候选里挑 1 个最有救的核心真跑对比实验**：
   - 候选 A（**R4 `PSDA-GRPO` 升级版**，本轮最高分 `3.67` / 最高重要性 `5.33`）：放弃 `HumanEval+`，聚焦真实仓库级修复（SWE-bench）与**跨 checkpoint / 真实失败补丁对偶审计**，修正 GRPO 负优势惩罚机制并实测 reward hacking 压降。
   - 候选 B（**R5 `ResLeaf-GR` 修正版**）：彻底丢弃 shift-invariant 减均值叙事，改为 **K=256 / 100k+ 商品规模下的桶条件化协同+内容混合门控叶打分**，直面 **LETTER (Sinkhorn) + LIGER + COBRA** 跑出真实冷启动与长尾桶 NDCG 帕累托胜出。

---

## 五、全量存证索引

- 汇总轨迹：[trajectory.json](trajectory.json)
- 演进记忆账本：[memory/evolution_ledger.jsonl](memory/evolution_ledger.jsonl) · [memory/evolution_priors.json](memory/evolution_priors.json) · [memory/evolution_brief.md](memory/evolution_brief.md)
- Round 1 (`agent`): [pitch.md](round_1_agent/pitch.md) · [panel_receipt.json](round_1_agent/panel_receipt.json) · [reflection.md](round_1_agent/reflection.md)
- Round 2 (`recommendation`): [pitch.md](round_2_rec/pitch.md) · [panel_receipt.json](round_2_rec/panel_receipt.json) · [reflection.md](round_2_rec/reflection.md)
- Round 3 (`GR`): [pitch.md](round_3_gr/pitch.md) · [panel_receipt.json](round_3_gr/panel_receipt.json) · [reflection.md](round_3_gr/reflection.md)
- Round 4 (`agent`): [pitch.md](round_4_agent/pitch.md) · [panel_receipt.json](round_4_agent/panel_receipt.json) · [reflection.md](round_4_agent/reflection.md)
- Round 5 (`GR`): [pitch.md](round_5_gr/pitch.md) · [real_sid_diagnostic.json](round_5_gr/real_sid_diagnostic.json) · [panel_receipt.json](round_5_gr/panel_receipt.json) · [reflection.md](round_5_gr/reflection.md)
