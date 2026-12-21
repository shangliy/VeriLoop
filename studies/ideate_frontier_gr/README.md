# Frontier-Grounded GR Validation Study (Live 2025–2026 Radar + GPU Falsification + Cold-Start 3-Model Panel)

本实验验证为 VeriLoop 接入 **实时 2025–2026 文献雷达（`tools/idea_frontier.py`：arXiv + OpenAlex）与密码学引用门控** 后，在 **Generative Recommendation (`GR`)** 方向上从“构思前先读真实 2025–2026 论文 → 起草前实时跨学科撞车扫描 → 真实 CUDA GPU 多随机种子先导证伪 → 三模型干净冷启动评估”的完整闭环效果，并与此前盲测阶段未看 2026 论文的 GR 轮次（`R3: 3.33`, `R5: 3.33`）做诚实同口径对比。

---

## 一、实时文献雷达带来的直接收益（构思前即避坑）

1. **真实近两年覆盖从 `0` 跃升至 `30` 篇（其中 `25` 篇 2026 + `5` 篇 2025）**：
   - Stage 1 `./veriloop ideate workflow prepare --frontier-query ...` 从 arXiv + OpenAlex 实时抓取并 SHA-256 封存 [frontier_papers.json](stage1/frontier_papers.json) 与 [frontier_brief.md](stage1/frontier_brief.md)，覆盖 `arXiv:2607.21101`（Cold-SID）、`arXiv:2610.12977`（CQG）、`arXiv:2610.15864`（AR vs. MTP）、`arXiv:2611.04715`（ZeroGR）、`arXiv:2611.10357`（LEGIT）、`arXiv:2612.28748`（MemOPSD）、`arXiv:2612.07775`（BAD）等最新 2026 主力工作。
2. **起草前即拦截致命 2025 撞车**：
   - `./veriloop ideate workflow scoop`（[scoop_scan.json](scoop_scan.json)）在尚未写 `spec.json` 前即抓出 **`MSL` (`arXiv:2504.04178`, 2025-04)** 已提出训练期 Masked Softmax，避免了直接撞车，转而深挖 **`MSL (2025)` × `Cold-SID (arXiv:2607.21101, 2026)`** 的未解矛盾。
3. **Stage 2 密码学门控强绑定正文与代数自检**：
   - `./veriloop ideate workflow audit --strict-novelty --frontier-packet --pitch`（[gate.json](gate.json)）校验 `frontier_papers.json` SHA-256，确保 `spec.json` 与 `pitch.md` 均正面引用并对比了真实 `>=2025` 论文（彻底消除 R2/R3/R5 正文 0 篇 2025–2026 引用的问题），同时强制校验 `algebraic_invariance_check`。

---

## 二、真实 CUDA GPU 先导实验与诚实证伪（`Amazon-Pet K=64`）

在把提案送审前，我们在真实 RQ-VAE 语义 ID 数据集 `amazon_pet_k64`（`15,203` 商品，`183,056` 纯净暖训练样本，冷商品完全移出训练目标与历史；`10,455` 暖测试 + `2,637` 未支持 SID 路径冷测试，Level-3 空槽率 `94.04%`）上跑完 **10 组真实 GPU 对照**（[pilot_results.json](pilot_results.json)、[geomsl_factorial.json](geomsl_factorial.json)）：

| 方法（同 Transformer 骨干） | Seeds | Warm R@10 | Warm NDCG@10 | Cold Unsup R@10 | Cold L3_R@1 | Cold L3 Rank (/9.3) | Cold-Warm Logit Gap |
|---|---:|---:|---:|---:|---:|---:|---:|
| `LML`（TIGER / LETTER / ZeroGR） | 3 | 0.0581 ± 0.0003 | 0.0320 | **0.0000** | 0.0115 | 7.63 | **-3.36** |
| `LML + MSL`（50/50 混合对照） | 3 | 0.0579 ± 0.0010 | 0.0319 | **0.0000** | 0.0279 | — | **-2.34** |
| `GeoLML`（暖码本几何 + LML） | 2 | 0.0525 | 0.0290 | **0.0000** | 0.0330 | 7.04 | **-2.39** |
| `MSL`（`arXiv:2504.04178`） | 3 | **0.0590 ± 0.0016** | **0.0326** | **0.0035 ± 0.0002** | 0.1421 | 5.04 | **+0.06** |
| `MTP-Only`（`arXiv:2610.15864`） | 3 | 0.0193 ± 0.0009 | 0.0099 | 0.0032 ± 0.0007 | **0.1700** | 4.97 | +0.02 |
| `OpenTrie_SID`（v1 假设——**被证伪**） | 3 | 0.0591 ± 0.0023 | 0.0328 | 0.0009 ± 0.0005 | 0.1120 | — | +0.02 |
| `RandQ_MSL`（随机高斯码本对照） | 2 | 0.0552 | 0.0299 | 0.0019 | 0.1265 | 4.91 | +0.04 |
| `GeoMSL`（暖码本几何 + MSL——**被证伪**） | 2 | 0.0538 | 0.0294 | 0.0017 | 0.1648 | 4.86 | +0.09 |

- **实证拆解出两道墙**：Wall 1 为 `LML` 对 `94.04%` 空槽的主动抑制（`-3.36` logit、`Cold R@10 = 0.0000`），`MSL` 零成本破除 Wall 1；但 Wall 2 上所有纯离散码本（含 `MSL` `5.04`、`MTP` `4.97`、`GeoMSL` `4.86` vs 随机码本 `RandQ_MSL` `4.91`）全部卡在近似随机排名，且跨前缀束搜索因暖叶尖锐（`-1.49` nat）vs 冷叶平坦（`-2.47` nat）损失了 `93%` 已到达 Level-2 前缀（`P2@10 = 5.12%`）的冷商品。

---

## 三、干净冷启动三模型评审对比（同协议、零历史泄露）

| 轮次 | 2026 文献雷达 | GPU 对比实证 | 均分 (Overall) | Novelty | Soundness | Significance | 分模型 (Claude / Codex / Gemini) | 裁决 (BR/CR) |
|---|---|---|---:|---:|---:|---:|---|---|
| `R3 GR` (*SurvBeam*) | 无（2026: 0篇） | 无 | 3.33 | 3.00 | 4.00 | 4.00 | 4.0 / 2.0 / 4.0 | 2 BR / 1 CR |
| `R5 GR` (*ResLeaf-GR*) | 无（2026: 0篇） | 仅几何统计 | 3.33 | 3.67 | 3.67 | 4.33 | 3.0 / 3.0 / 4.0 | 1 BR / 2 CR |
| **`Frontier-GR`（本轮）** | **有（2026: 25篇）** | **10 组 GPU 实测** | **3.67** | **3.67** | **4.00（三模型全4）** | **5.00（三模型全5）** | **4.0 / 3.0 / 4.0** | **2 BR / 1 CR** |

- **显著进步**：Codex `Soundness` 首次从 `2.0–3.0` 跃升至 **`4.0`**，三模型在 `Soundness (4.0/4.0/4.0)` 与 `Significance (5.0/5.0/5.0)` 上全部给出一致高评价，且充分肯定了按层级定位失败与 `RandQ_MSL` 对照设计。
- **诚实遗留缺口（为何仍停在 `3.67` 未跨过 `6.0`）**：
  1. 提案第 3 节新提出的 `SC-MSL` **尚未实际跑出实验结果**，而三模型准确指出若在冷叶上直接用 $s_{\text{cont}}$ 覆盖 $z_L^{\text{AR}}$，则缺 `SC-LML` 对照（验证 Level-L 的 `MSL` 是否多余）与 **Warm-AR + Direct Cold Two-Tower Merge（GZSL Calibrated Stacking）** 对照；
  2. `Amazon-Pet K=64` 上冷命中绝对值较小（`0.0035 ≈ 9/2,637`），需补齐 `K=256` 多数据集 + 5 种子 + bootstrap CI。

> 全量存证：[pitch.md](pitch.md) · [spec.json](spec.json) · [gate.json](gate.json) · [panel_receipt.json](panel_receipt.json) · [pilot_results.json](pilot_results.json) · [geomsl_factorial.json](geomsl_factorial.json)
