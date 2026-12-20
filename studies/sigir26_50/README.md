# SIGIR 2026 50-Paper 多家族双序盲评与 VeriLoop Ideation Workflow (`workflow_v4`) 实证报告

## 1. 研究背景：2026 X/Twitter 与 arXiv 科研 Idea 生成工作流共识

在构建并验证新一代 `./veriloop ideate workflow`（`tools/idea_workflow.py`）之前，我们系统调研了 2026 年 X/Twitter 与 arXiv 上关于自主科研构思（Agentic Ideation）的核心前沿工作，并将其可复现机制提炼为 5 条工程支柱：

| 前沿工作 / 信号源 | 核心机制 | 在 VeriLoop `workflow_v4` 中的落地 |
|---|---|---|
| **InsightPro** (`arXiv:2611.40962`, `Einsia/InsightPro`) | 主动跨领域提炼真实的 `problem` + `insight` 结构化原料，避免闭门造车 | Stage 1：`./veriloop ideate workflow prepare` 调用只读 InsightPro 公开 API，强制剔除目标域（IR/Rec）与 `year > 2025` 论文以防止时间泄露，并写入 SHA-256 锁定包 |
| **AgentIdeaBench** (`2609.07611`) & **IdeaScientist** (`2610.04074`) | 显式分离“问题边界/先例检索 → 机制推导 → 结构化审查”阶段 | `workflow_bundle.json` 固定输入边界与 pre-2025 先例邻居（`<= 2024-12-31`），防止生成阶段信息污染 |
| **RCI** (`2611.32606`) | 异质上下文多样性（跨领域类比 + 目标域瓶颈）比同质多次采样更能提升机制深度 | 将目标域 pre-2025 邻居与严格跨域（非 IR/Rec）InsightPro 洞见并行供给 `derive_v2` |
| **IdeaTrail** (2026) & **AlphaIdeaBench** (`2610.33644`) & `@Xudong07452910` | **瘦生成提示词 + 硬确定性后置门控 + 有界 Generator–Advisor 局部修复**（防止提示词堆叠导致退化） | Stage 2：`./veriloop ideate workflow audit` 运行 `97cef50` 红队加固后的确定性门控（词干完整匹配、防被动词外挂绕过、混合/未指明算子拦截、否定句解析、权限强制校验、InsightPro 密码学溯源核验），对 `inspect` 样本生成外科手术式 `repair_brief.md` 并执行严格 **1 轮** 修复 |
| **Cogentic** (`2609.40324`) & **`@deliprao`** (位置偏差 10.5%–41.2%) & **`@QingQ77`** (盲审锚定排序) | 编排与对抗验证角色解耦；双序跨家族盲评消除位置偏差与同族自偏好 | 评测阶段：采用 **Gemini 正序** + **Claude 逆序**（全部 $\binom{5}{2}=10$ 组两两对比在两评委间 100% 反转 A/B 槽位）+ **Claude 机制与防泄露审计**，要求双家族双序一致才记为有效胜出（`aggregate_dual_order_judgments`） |

---

## 2. 基准构建与防泄露控制（50 篇真实 SIGIR 2026 主会录用论文）

1. **真实主会语料（0 重叠）**：从 arXiv 实时抓取 165 篇标注 `SIGIR 2026` 的论文，严格剔除 Workshop / Challenge / Survey / Resource / Reproducibility Track，并确保与既有 300 篇基准（SIGIR 2025 开发集 200 篇 + `unseen50` 50 篇 + `unseen50_r2` 50 篇）**0 重叠**；在剩余 125 篇主会方法论文中按 `sha256(arxiv_id)` 确定性抽取 **50 篇**（[sources.json](sources.json)）：`recommendation: 22`、`rag_llm_ir: 20`、`agentic_conv_ir: 4`、`ranking_efficiency: 2`、`dense_neural_retrieval: 2`。
2. **显式部署权限分布（[tasks.tsv](tasks.tsv)）**：真实 SIGIR 2026 主会论文中近半数（24/50）并非标准可训练算法论文：
   - `trainable`: **26**
   - `empirical_evaluation`: **13**
   - `training_free_blackbox`: **7**
   - `training_free_whitebox`: **4**
3. **严格时间截止与跨域防泄露**：
   - 历史先例（[neighbors.json](neighbors.json)）仅检索 287,471 条 `publicationDate <= 2024-12-31` 的 arXiv 元数据；
   - InsightPro 跨域原料（[insightpro_cross.json](insightpro_cross.json) + 50 份本地验真包 `insightpro_packets/S26_01..50.json`）严格排除 IR/Rec 目标域，并过滤仅保留 `year <= 2025` 支撑论文。
4. **一次性冻结协议**：[plan.md](plan.md)、[sources.json](sources.json)、[neighbors.json](neighbors.json)、[tasks.tsv](tasks.tsv)、[ref.tsv](ref.tsv) 的 SHA-256 在解盲前写入 [design.sha256](design.sha256)，匿名展示与映射密钥哈希写入 [displays.sha256](displays.sha256)；全流程零解盲后调参或重跑。
5. **5 组对照臂（长度紧密匹配）**：
   - `plain`（Gemini 基线，均长 **78.48** 词）
   - `derive_v2`（Gemini 既有最优方法，无 InsightPro / 无 `97cef50` 门控修复，均长 **77.80** 词）
   - `workflow_v4`（Gemini 完整新工作流：InsightPro + `derive_v2` + `97cef50` 硬门控 + 1 轮外科修复，均长 **81.56** 词）
   - `claude_wf_v4`（**跨家族 Claude Opus 5.5** 运行完全相同的 `workflow_v4`，均长 **79.90** 词，消除过往“单家族生成”局限）
   - `ref`（真实 SIGIR 2026 论文剥离标题/方法名/实验数字后的核心机制摘要，均长 **77.70** 词）

> **透明记录（外部 API 限制，零静默替换）**：在 `claude_wf_v4` 生成阶段，Anthropic Opus 5.5 的 `[cyber]` 安全拦截器误判并拦截了 1 篇已录用的 SIGIR 2026 RAG 投毒鲁棒性论文 `S26_40`（返回 `API Error: Opus 5.5's safeguards flagged this session ... Details: [cyber]`）。按照零静默替换原则，我们未更换模型或改写题目，而是将该条透明记录为 `API_SAFEGUARD_BLOCKED`；因此 `claude_wf_v4` 在其余 **49/50** 篇上完整评测，其余 4 臂均在全部 **50/50** 篇上完整评测。

---

## 3. 核心实验结果（全部来自 [results.json](results.json)）

### 3.1 `97cef50` 确定性硬门控的跨家族实测拦截率（零评委主观性）

红队加固后的 `tools/idea_mechanism.py` 在**两个完全独立的前沿模型家族**的初稿上，呈现出高度对称的真实缺陷拦截率（合计拦截 **44/99 = 44.4%**）：

| 生成臂 | 初稿数 | 修复前门控通过 | 拦截的真实缺陷分布（修复前） | 严格 1 轮外科修复后通过 | InsightPro 密码学验真 |
|---|---:|---:|---|---:|---:|
| `workflow_v4` (Gemini) | 50 | **27/50 (54.0%)** | `HYBRID_WRAPPER_REQUIRES_JUSTIFICATION: 15`, `UNSPECIFIED_INTERNAL_OPERATOR: 5`, `EXTERNAL_WRAPPER_ONLY: 3` | **50/50 (100.0%)** | **50/50 (100%)** |
| `claude_wf_v4` (Claude Opus 5.5) | 49 | **28/49 (57.1%)** | `HYBRID_WRAPPER_REQUIRES_JUSTIFICATION: 9`, `MISSING_COST_JUSTIFICATION: 9`, `UNSPECIFIED_INTERNAL_OPERATOR: 4`, `EXTERNAL_WRAPPER_ONLY: 3`, `COUNTEREXAMPLE_UNBROKEN: 1`, `CHEAPER_INTERNAL_REWRITE_AVAILABLE: 1` | **43/49 (87.8%)**（余 6 条诚实保留 `inspect`） | **49/49 (100%)** |

> **关键证据**：Gemini 初稿被拦截的 23 条缺陷中，有 **20 条（15 混合外挂 + 5 未指明算子）属于旧版门控漏放的红队缺陷类**；Claude 初稿中同样有 **13 条** 属于这两类。这在真实 SIGIR 2026 任务上直接证明 `97cef50` 红队修复具备跨家族普遍价值。

### 3.2 机制深度（`OP / WR / MS`）与越权漂移（`C`）审计

跨家族 Claude 审计器（[mech_audit_claude.jsonl](mech_audit_claude.jsonl)）在全部 50 篇上的盲审分类：

| 臂 | 有效数 `n` | `OP` 内部算子（Wilson 95% CI） | `WR` 外挂 | `MS` 空泛 | `Align A`（贴近原论文） | `Align B`（有效替代） | `Align C`（越权/偏离） |
|---|---:|---:|---:|---:|---:|---:|---:|
| `plain` (Gemini) | 50 | 49/50 (98.0%, [89.5%, 99.6%]) | 1 | 0 | 40 | 10 | **0** |
| `derive_v2` (Gemini) | 50 | 47/50 (94.0%, [83.8%, 97.9%]) | 1 | 2 | 38 | 12 | **0** |
| `workflow_v4` (Gemini) | 50 | **50/50 (100.0%, [92.9%, 100.0%])** | **0** | **0** | 39 | 11 | **0** |
| `claude_wf_v4` (Claude) | 49 | **49/49 (100.0%, [92.7%, 100.0%])** | **0** | **0** | 32 | 17 | **0** |

> **对假设 H2 的客观解读**：在前期两轮盲测（`unseen50` / `unseen50_r2`）未向生成器显式传入 `deployment_regime` 时，`derive_v2` 的偏离率 `C` 曾达 `17/100`。本轮在任务协议中强制注入 `deployment_regime` 后，全部 4 臂的越权漂移 `C` 均降至 **0/50**；而 `workflow_v4` 与 `claude_wf_v4` 借助 `97cef50` 硬门控进一步清除了全部外挂（`WR=0`）与空泛方案（`MS=0`），实现 **100% `OP`**。

### 3.3 双序跨家族两两盲评（Gemini 正序 × Claude 逆序，含位置偏差与防泄露敏感性分层）

位置对称性诊断（共 496 个两两对）：
- Gemini 正序（[judge_gemini_fwd.jsonl](judge_gemini_fwd.jsonl)）：首槽位 `A = 234`、次槽位 `B = 258`、平局 `T = 4`；
- Claude 逆序（[judge_claude_rev.jsonl](judge_claude_rev.jsonl)）：首槽位 `A = 233`、次槽位 `B = 245`、平局 `T = 18`；
两评委均无显著槽位偏差，且所有 10 组对比在两评委间呈严格逆序，仅双评委意见完全一致时计为 Unanimous 胜出：

| 对比组（A vs B） | 全集一致胜负（`n` / Split / 精确 McNemar $p$） | 分评委明细（Gem 正序 / Cla 逆序） | `hint!=yes & faithful=yes`（`n=30/29`） | 严格无提示子集 `hint=no & faithful=yes`（`n=11`） |
|---|---|---|---|---|
| **`workflow_v4` vs `plain`**（同家族 Gemini） | **40–1** (`n=50`, Split=9, **$p < 10^{-10}$**) | 43–6 / 44–3 | **23–0** ($p < 10^{-6}$) | **9–0** (**$p = 0.0039$**) |
| **`workflow_v4` vs `derive_v2`**（同家族消融） | **39–2** (`n=50`, Split=9, **$p < 10^{-9}$**) | 43–7 / 43–3 | **24–2** ($p = 1.0 \times 10^{-5}$) | **8–1** (**$p = 0.0391$**) |
| **`claude_wf_v4` vs `plain`**（跨家族验证） | **47–0** (`n=49`, Split=2, $p < 10^{-13}$) | 49–0 / 47–2 | **29–0** ($p < 10^{-8}$) | **11–0** ($p = 0.0010$) |
| **`claude_wf_v4` vs `derive_v2`**（跨家族验证） | **49–0** (`n=49`, Split=0, $p < 10^{-14}$) | 49–0 / 49–0 | **29–0** ($p < 10^{-8}$) | **11–0** ($p = 0.0010$) |
| **`claude_wf_v4` vs `workflow_v4`**（模型家族对比） | **48–0** (`n=49`, Split=1, $p < 10^{-13}$) | **48–1** / 49–0 | **28–0** ($p < 10^{-8}$) | **10–0** ($p = 0.0020$) |
| `derive_v2` vs `plain`（旧冠军基线） | 10–16 (`n=50`, Split=24, $p = 0.3269$) | 14–33 / 22–19 | 6–12 ($p = 0.2379$) | 3–4 ($p = 1.0000$) |
| `workflow_v4` vs `ref`（*见第 4 节混杂诊断*） | 44–1 (`n=50`, Split=5, $p < 10^{-11}$) | 49–1 / 44–6 | 24–1 ($p = 2.0 \times 10^{-6}$) | 7–1 ($p = 0.0703$) |
| `claude_wf_v4` vs `ref`（*见第 4 节混杂诊断*） | 49–0 (`n=49`, Split=0, $p < 10^{-14}$) | 49–0 / 49–0 | 29–0 ($p < 10^{-8}$) | 11–0 ($p = 0.0010$) |
| `derive_v2` vs `ref`（*见第 4 节混杂诊断*） | 38–3 (`n=50`, Split=9, $p < 10^{-8}$) | 46–4 / 39–11 | 20–3 ($p = 0.0005$) | 6–1 ($p = 0.1250$) |
| `plain` vs `ref`（*见第 4 节混杂诊断*） | 38–1 (`n=50`, Split=11, $p < 10^{-9}$) | 49–1 / 38–10 | 20–1 ($p = 2.1 \times 10^{-5}$) | 6–1 ($p = 0.1250$) |

---

## 4. 证伪自检与方法论边界（必须诚实披露的 3 条混杂因素）

遵循“越令人兴奋的结论越要拼命证伪”的科研规范，我们对上述结果做了主动拆解，披露 3 条关键边界：

1. **文本盲审对“公式/算子密度”的偏好混杂（不可将 `arm vs ref` 过度解读为“超越真实 SIGIR 论文”）**：
   - 虽然 5 臂均词数严格控制在 `77.7–81.6` 词，但风格诊断显示数学/算子符号密度存在显著差异：`ref` 仅 `7.12` 符号/条（括号 `0.00`），`plain` `8.18`，`derive_v2` `8.44`，`workflow_v4` `10.96`，`claude_wf_v4` 高达 `14.53`（括号 `2.47`）。
   - 真实 SIGIR 2026 论文摘要在剥离方法名与实验数据后往往偏概念叙述，而 LLM 评审系统性奖励 80 词提案中的显式数学算子与损失定义——这也是为何连 `plain` 都以 `38–1` 击败了 `ref`。
   - **因此，本基准中最干净、混杂最小的因果证据是**：
     1. **同家族严格消融**：`workflow_v4` 相对同家族 `derive_v2`（`39–2`，严格无提示子集 `8–1, p=0.039`）与 `plain`（`40–1`，严格无提示子集 `9–0, p=0.0039`）的一致碾压；
     2. **反同族自偏好验证**：Gemini 评委自身以 `48–1` 判跨家族 `claude_wf_v4` 胜过同族 `workflow_v4`，说明评委依据的是算子形式化深度而非同家族偏袒；
     3. **零主观性确定性硬门控**：`97cef50` 门控在两个模型家族上分别拦截了 `46.0%` 与 `42.9%` 的真实结构缺陷。
2. **去盲严格度审计（`hint` 分布）**：
   - 真实 SIGIR 2026 论文的问题定义本身高度聚焦，Claude 严审将任务简述评为 `hint=no: 11`、`unclear: 19`、`yes: 20`（`faithful=yes: 49/50`）。我们已在表 3.3 中单独报告 `hint != yes`（`n=30/29`）与严格 `hint=no & faithful=yes`（`n=11`）子集：所有核心工作流胜率（`workflow_v4 > plain`、`workflow_v4 > derive_v2`、`claude_wf_v4 > all`）在严格子集上全部保持显著（$p \le 0.039$）。
3. **文本级构思评测 ≠ 下游真实验证**：
   - 本 50 篇基准衡量的是“上游构思与机制推导质量”；真正决定论文可发表性的仍是下游真实代码与 GPU 实证闭环（参考同仓 [SOGU 完整端到端论文实证](../sogu-sid-unlearning/paper/main.pdf)）。

---

## 5. 一键复现与日常使用

复现本 50 篇基准的哈希校验与全部统计指标：

~~~sh
python studies/sigir26_50/evaluate.py
~~~

在日常科研中直接调用本工作流：

~~~sh
out=./my_idea_run
./veriloop ideate workflow prepare \
  --query "你的核心研究问题关键词" \
  --cross-query "希望迁移的跨领域机制关键词" \
  --workspace "$out"

# 用 derive_v2 写出 $out/mechanism_spec.json 后运行红队加固门控 + 外科修复指令生成
./veriloop ideate workflow audit \
  --spec "$out/mechanism_spec.json" \
  --insightpro-packet "$out/insightpro_packet.json" \
  --output "$out/derived_gate.json" \
  --repair-brief "$out/repair_brief.md"
~~~
