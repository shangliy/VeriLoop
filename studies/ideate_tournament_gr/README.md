# Diverge-Kill Tournament + `TropGR` Real-GPU & Cold-Start 3-Model Validation Study

本实验记录 **VeriLoop** 升级为 **「2025–2026 增量卡片蒸馏（`workflow distill`）+ Stage 1.5 四轴大逃杀淘汰（`workflow tournament`）+ 真实 GPU 验证 + 干净冷启动三模型面板」** 后的首轮完整端到端验证。

---

## 一、Stage 1.5 大逃杀锦标赛（80% 淘汰率）

基于 [frontier_cards_brief.md](stage1/frontier_cards_brief.md) 蒸馏出的 30 篇 2025–2026 最新 GR 论文隐含假设与冲突，我们在 [tournament_summary.md](tournament_summary.md) 中对 5 个异构候选执行 4 轴反拼装/反撞车/反平凡基线/反代数退化红队裁决：

- **4/5 被直接枪毙**：`S1_sc_msl`（拼装 + 代数冗余）、`S2_backtracking_beam`（撞 `BAD arXiv:2612.07775`）、`S3_adaptive_tree_sid`（撞 `AST arXiv:2611.11549` & `TopoSID arXiv:2612.20909`）、`S4_mem_gen_distill`（撞 `MemOPSD arXiv:2612.28748`）。
- **唯一幸存并进两轮重构**：**`S5_tropgr`**（单公式改动 $\tilde{z}_\ell = z_\ell - \max_{c'\in V} z_\ell(c')$ + item-level softmax，零额外参数与推理延迟）。

---

## 二、`TropGR` 真实 CUDA GPU 验证（`Amazon-Pet K=64`, 3 种子 + 4,500 次全目录穷举 Oracle 审计）

| 方法（同 Transformer 骨干，3 种子） | B=1 R@1 | B=5 R@5 | B=10 R@10 | B=10 NDCG@10 | B=50 R@10 (5× 成本) | Niche R@10 | B=1 精确一致率 | B=10 重合率 | B=10 剪枝目标率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `LML`（TIGER / LETTER / ZeroGR） | 0.0091 | 0.0317 | 0.0511 | 0.0277 | 0.0542 | 0.0209 | 0.3573 | 0.6619 | **20.02%** |
| `MSL`（`arXiv:2504.04178`） | 0.0088 | 0.0320 | 0.0522 | 0.0284 | **0.0565** | 0.0203 | 0.3591 | 0.6693 | **18.66%** |
| `LML_InfMax`（推理期仅改 `z - max`） | 0.0091 | 0.0287 | 0.0439 | 0.0237 | 0.0439 | 0.0154 | 1.0000 | 1.0000 | 0.00% |
| `TropGR_Hard`（无偏修正缺失消融） | 0.0043 | 0.0197 | 0.0357 | 0.0170 | 0.0357 | 0.0143 | 1.0000 | 1.0000 | 0.00% |
| **`TropGR_Unif`（Ours, `n_neg=63`）** | **0.0100** | **0.0336** | **0.0544** | **0.0285** | 0.0544 | **0.0302** | **1.0000** | **1.0000** | **0.00%** |

---

## 三、干净冷启动三模型面板真实评审（[panel_receipt.json](panel_receipt.json)）

- **均分 `3.33/10`**（`Novelty 3.67`, `Soundness 3.33`, `Significance 4.00`, `Scoop 67.3%`）：
  - **Gemini (Isolated)**: **`5.0/10 Borderline Reject`**（`Novelty 6/10`, `Soundness 5`, `Significance 5`, `Scoop 28%`）——**创下全部 9 次冷启动评审以来单评委最高总分（`5/10`）与最高新颖性（`6/10`）**；
  - **Claude Opus 5.5**: `3.0/10 Clear Reject`（`Soundness 4`, `Significance 4`, `Scoop 75%`）；
  - **OpenAI Codex `gpt-6-luna`**: `2.0/10 Clear Reject`（`Scoop 99%`）。
- **三模型冷启动抓出的两个硬级可修复缺陷（也是下一次冲击 `6.5+` 的直接抓手）**：
  1. **缺同损失对照 `LML_ItemCE`（Claude & Gemini 独立同时命中）**：`TropGR` 同时把 `log_softmax` 改成了 `z - max(z)`，且把训练损失从 token-level CE 改成了 item-level 负采样 softmax（`n_neg=63`、训练慢 `1.6×`）；没有跑“**同样用 item-level sampled softmax 训练传统 summed log-softmax 路径分**”的对照，因此还不能把 `+0.0033` 严格归因于热带最大归一化；
  2. **经典先例与叙事定位（Claude 命中）**：必须正面定位并对比 **OTM (Zhuo et al., ICML 2020: *Learning Optimal Tree Models under Beam Search*)** 与 **RIPOR (Zeng et al., WWW 2024)**，停止把按构造恒成立的 `1.0000` 精确一致率当作主结果，在 `K=256 / L=4` 多数据集补齐 `LML_ItemCE` 与 `OTM` 同损失对照及 `B=50` 胜出，才能打穿 `6.5+` Accept 线。

> 全量存证：[tournament_receipt.json](tournament_receipt.json) · [run_tropgr_pilot.py](run_tropgr_pilot.py) · [tropgr_results.json](tropgr_results.json) · [spec.json](spec.json) · [gate.json](gate.json) · [panel_receipt.json](panel_receipt.json)
