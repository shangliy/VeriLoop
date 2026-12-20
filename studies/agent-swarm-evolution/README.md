# 大规模 Agent 群体演化与涌现行为：VeriLoop 4 阶段自进化构思与 LOO 证伪实证档案

本档案完整记录如何用 **VeriLoop 4 阶段自进化构思流水线**（`prepare` → `derive_v2` + 跨模型挑刺 + `audit` → 100-Agent 五种子代码快筛 `pilot` → `evolve` 记忆回流 + Leave-One-Out 组件必要性证伪）针对 **「大规模 Agent 群体演化与涌现行为」** 产出候选 Idea，并在真实代码中**推翻复杂的三组件直觉方案，发现真正干净、可发顶会的核心涌现规律**。

---

## 1. Stage 1：跨域采源与先例防撞（密码学锁定）

- **InsightPro 跨域采样包**：[insightpro_packet.json](stage1_prepare/insightpro_packet.json)（SHA-256: `221f7a57748db5e814755343b2cebf5c04881ca6a92cdf7096ccfc6f06403927`）
  - 目标域 `multi-agent-coordination` 核心痛点：`P0027`（过早共识/群体偏见抑制探索，44 篇）、`P0146`（多智能体贡献归因失真，15 篇）、`P0101`（静态交互拓扑耦合，49 篇）。
  - 跨域洞见：`cooperation-norms-I0005`（模仿与协调反馈锁死旧范式并压制探索）、`cooperation-norms-I0062`（局部网络结构保护合作者免遭搭便车入侵）、`fl-data-heterogeneity-I0238`（边际贡献激励与防搭便车，28 篇）、`fl-data-heterogeneity-I0070`（零成本复制/伪造更新入侵）、`learning-to-equilibrium-I0024`（离散动力学混沌与不收敛，17 篇）。
- **两阶段先例查重（`<= 2024-12-31`）**：
  - Phase 1 主题邻居（[topic_neighbors.json](stage1_prepare/topic_neighbors.json)）：`2410.19718`、`2410.08948`（*Emergent social conventions and collective bias in LLM populations*）、`2403.13433`。
  - Phase 2 机制邻居（[mechanism_neighbors.json](stage1_prepare/mechanism_neighbors.json)）：`2412.02282`、`2312.06646`、`2301.04849`（零直接撞车）。

---

## 2. Stage 2 & Stage 3：3 路正交候选推导、跨模型挑刺与 100-Agent 五种子快筛

核心问题场景（[swarm_sim.py](swarm_sim.py)）：$N=100$ 个自进化 Agent（策略 $\theta_i \in \mathbb{R}^{16}$，可遗传探索倾向 $p_i$）在**周期性环境剧变**（每 $K=15$ 代切换正交最优峰）与**探索昂贵 / 复制廉价**（$c_e=0.14 \gg c_c=0.01$，且 $t=25$ 注入 15 个纯复制搭便车者）下演化 60–150 代。

Claude Opus 5.5 跨模型推导并挑刺（[claude_stage2_critique.txt](claude_stage2_critique.txt)）产出 3 路正交内部算子，全部通过 Stage 2 `97cef50` 硬门控（`status=draft`, `packet_verified=True`），随后进入 Stage 3 五种子配对快筛（[pilot_summary.md](stage3_pilot/pilot_summary.md)）：

| 候选 | 算子轴 | `T=60` 剧变后群体福利 (`post_shift_welfare`) | 相对 `baseline` (`0.3433`) | 相对 `cheapest_rival` (`0.3056`) | 配对胜率 (B/R) | 机制探针 `probe_coop_div` | Stage-3 裁决 |
|---|---|---:|---:|---:|---:|---|---|
| `C1_FS_Niche`（全局生态位共享） | `supervision_loss_rewrite` | `0.3546` | `+0.0113` | `+0.0490` | 3/5 / 4/5 | PASS | **REVISE_THEORY** (`probe_decoupled`) |
| `C2_SOCU`（谱正交补空间探索） | `representation_transform` | `0.3243` | `-0.0191` | `+0.0187` | 1/5 / 3/5 | FAIL | **KILL** (`lost_to_baseline`) |
| `C3_RoLLA`（谱系版税 + 环面局部图 + 锁死退火） | `problem_reduction_isomorphism` | **`0.4535`** | **`+0.1102`** | **`+0.1479`** | **5/5 / 5/5** | **PASS** | **PROMOTE** |

Stage 4 失败记忆压缩（[evolution_brief.md](stage4_evolve/evolution_brief.md)）同步自动拉黑失败的 `supervision_loss_rewrite`、`representation_transform` 与 `learning-to-equilibrium-I0024`。

---

## 3. 决定性转折：LOO 组件必要性消融直接击穿 `C3_RoLLA` 假说，逼出真正因果定律

如果只做到上一步就写论文，就会写出一篇**核心归因错误的三组件凑数论文**。执行 Claude 预注册的 **Leave-One-Out（LOO）组件必要性消融**与 **Gen-2 成本封顶修正版 `RoLLA-v2`**（[gen2_v2_loo.json](stage3_pilot/gen2_v2_loo.json)，5 种子，$N=100, T=150$ 共 10 次环境剧变）后，真相一目了然：

| 消融臂（$N=100, T=150, 5$ 种子） | 剧变后福利 (`mean ± std`) | 恢复代数 | 探索者比例 `exp` | 群体多样性 `div` | 科学结论 |
|---|---:|---:|---:|---:|---|
| `baseline`（全连接全局 Softmax） | `0.2169 ± 0.0386` | `13.8g` | `0.092` | `0.138` | 同质化锁死崩塌 |
| `cheapest_rival`（全连接锦标赛 + $\epsilon$ 变异） | `0.2389 ± 0.0823` | `14.8g` | `0.094` | `0.140` | 同质化崩塌 |
| `RoLLA-v1`（无上限版税 A+B+C） | `0.4882 ± 0.0354` | `10.7g` | `0.148` | `0.483` | 版税过重拖慢突破扩散 |
| `RoLLA-v2 FULL`（成本封顶 A+B+C） | `0.5257 ± 0.0254` | `10.7g` | `0.107` | `0.431` | 优于 v1（`+0.0375`），仍不如去 A |
| `RoLLA-v2 -B`（去掉局部图，仅保留版税） | `0.3053 ± 0.0832` | `10.1g` | `0.147` | `0.167` | **去掉局部图即崩塌（`-0.2204`）** |
| `RoLLA-v2 rand_graph`（9-正则随机图，零聚类） | `0.5262 ± 0.0280` | `10.7g` | `0.089` | `0.380` | **与 2D 环面完全持平（不需要空间聚类！）** |
| **`RoLLA-v2 -A`（纯稀疏有界度图，零版税！）** | **`0.5636 ± 0.0262`** | **`9.2g`** | `0.080` | `0.408` | **全场最高！证伪版税组件必要性** |

---

## 4. 最终提炼出的顶会级核心 Idea：交互度信息瓶颈相变定律

在 LOO 证伪之后，我们进一步做了 **随机 $d$-正则图交互度相变扫描** 与 **探索者吸收灭绝测试**（[verify_phase_transition.py](verify_phase_transition.py) · [phase_and_extinction.json](stage3_pilot/phase_and_extinction.json)）：

### 4.1 实测倒 U 型相变曲线（$N=100, T=150, 5$ 种子，随机 $d$-正则图，零版税、零聚类、零额外算力）

| 交互度 $d$ | 剧变后群体福利 (`mean ± std`) | 群体多样性 `div` | 解读 |
|---:|---:|---:|---|
| $d=3$ | `0.5663 ± 0.0334` | `0.439` | 过稀疏：好策略跨群扩散偏慢 |
| **$d^*=5$** | **`0.5933 ± 0.0199`** | **`0.378`** | **相变最优点：较全连接 $d=100$ 提升 `+123.5%`！** |
| $d=9$ | `0.5488 ± 0.0477` | `0.360` | 稳定次优区 |
| $d=16$ | `0.5229 ± 0.0376` | `0.341` | 多样性开始衰减 |
| $d=32$ | `0.4930 ± 0.0277` | `0.314` | 模仿波加速扫平局部生态位 |
| $d=64$ | `0.4016 ± 0.0448` | `0.219` | 逼近全局同质化临界区 |
| $d=100$（全局榜单/全连接） | `0.2655 ± 0.0534` | `0.141` | **全局模仿 1 代扫平多样性，剧变后崩塌** |

- **即使在探索者 100% 吸收灭绝的极端设定下**（关闭 $p_i$ 变异，`extinct = 5/5`），稀疏度图（$d=9$, `0.5744`）依然将群体福利提升至全连接（$d=100$, `0.2337`）的 **2.46 倍**，因为有限图直径（$\tau_{\text{diff}} \sim \log_d N$）天然维持了多子群并行探索的策略组合（`div = 0.328` vs `0.090`）。

### 4.2 临界切换值（Switching Values，[switching_values.json](stage3_pilot/switching_values.json)）
- **探索成本临界线**：当探索近乎免费（$c_e = 0.03$）时，全连接 `cheapest_rival` 略胜（`0.5786` vs `0.5480`，`-0.0306`）；一旦探索/验证具备真实成本（$c_e \ge 0.08$，这正是所有调用 LLM/工具/验证器的大规模 Agent 系统的现实区间），有界稀疏拓扑在全部 $c_e \in \{0.08, 0.14, 0.22\}$、全部剧变周期 $K \in \{8, 15, 30, 60\}$、全部规模 $N \in \{25, 100, 225\}$ 上稳定领先 **`+0.11` 至 `+0.25`**。

### 4.3 可直接立项投稿的论文蓝图（NeurIPS / ICML / ICLR / AAMAS）
- **暂定标题**：*Less Connection, More Collective Intelligence: The Degree-Bounded Information-Bottleneck Phase Transition in Self-Evolving Agent Populations*（《少即是多：大规模自进化 Agent 群体中的交互度信息瓶颈相变定律》）
- **核心理论与方法**：
  1. **问题重塑**：现有 LLM 多智能体自进化/经验池框架（全局 Leaderboard、共享 Experience Pool、全员 Debate）默认全连接（$d=N$），在非平稳环境/任务分布漂移下会触发**“1 步模仿扫平”导致的群体同质化崩塌**；
  2. **时间尺度匹配定律**：推导出最优交互度 $d^*(N, K, c_e)$ 由**图扩散时间 $\tau_{\text{diff}}(N, d) = \Theta(\log N / \log d)$** 与 **任务分布漂移/突破发现周期 $K$** 匹配决定——只需把全局榜单替换为**动态 $d^*$-正则稀疏同行继承图**（$d^* \approx 4\text{--}6$ + 5% 低频随机重连），**零额外 LLM Token、零额外归因预言机、天然免疫搭便车与伪造复制攻击**，反而把跨 Agent 通信/上下文成本从 $O(N)$ 压到 $O(d^*)$；
  3. **真实 LLM Agent 群体落地验证路线**：将 $N=50\text{--}100$ 个开源/轻量 LLM Agent（演进 Prompt / Skill / 工具策略）部署在周期性切换子领域的真实任务流（如多领域代码修复 / 推理基准 / 仿真市场交易）上，直接对照 **Global Top-K Experience Pool ($d=N$)**、**Global Niche Sharing**、**All-to-All Debate** 与 **Sparse $d^*$-Regular Peer Evolution ($d^* \in \{3, 5, 9, 16, N\}$)**，实测倒 U 型相变曲线与 Token 成本双降。

---

## 5. 一键复现本档案全部实验
~~~sh
python studies/agent-swarm-evolution/run_study.py
python studies/agent-swarm-evolution/run_gen2_v2.py
python studies/agent-swarm-evolution/verify_phase_transition.py
~~~
