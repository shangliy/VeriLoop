# VeriLoop 自进化构思闭环两代实证（Stage 2 硬门控 → Stage 3 微型代码快筛 → Stage 4 失败记忆反哺）

本目录通过一个完全可离线复现的真实数值检索基准（[hybrid_retrieval.py](hybrid_retrieval.py)：每随机种子 300 条异质头/尾查询 × 50 篇候选文档，5 组配对种子 `[42, 102, 202, 302, 402]`），端到端验证 VeriLoop 的 **4 阶段自进化构思工作流**（`./veriloop ideate workflow`）：

## 1. 两代演进全过程（全部来自真实 CLI 子进程运行日志 [run_evolve_demo.py](run_evolve_demo.py)）

| 代次 | 候选 | 算子轴 (`selected_axis`) | Stage 2 门控（含记忆防复错） | Stage 3 五种子配对快筛 (`NDCG@10`) | 相对 `baseline` (`0.6920`) | 相对 `cheapest_rival` (`0.8682`) | 探针 `worst_slice_ndcg10` | 裁决 / 失败模式 |
|---|---|---|---|---:|---:|---:|---|---|
| Gen-1 | `G1_wrapper` | `representation_transform` | **拦截** (`EXTERNAL_WRAPPER_ONLY`) | 未执行（被 Stage 2 拦下） | — | — | — | **KILL** (`wrapper_rejected`) |
| Gen-1 | `G1_global_temp` | `representation_transform` | 通过 (`draft`) | `0.6833` (`1/5` / `0/5`) | `-0.0088` | `-0.1849` | FAIL | **KILL** (`lost_to_baseline`) |
| Gen-1 | `G1_l2_clip` | `representation_transform` | 通过 (`draft`) | `0.7592` (`5/5` / `0/5`) | `+0.0672` | `-0.1090` | FAIL | **KILL** (`lost_to_cheapest_rival`) |
| Gen-2 | `G2_repeat`（盲目重试） | `representation_transform` | **记忆门控拦截** (`MEMORY_REPEATED_FAILURE_AXIS`) | 未执行（强制转向正交轴） | — | — | — | **INSPECT**（需转向或提供结构性覆盖） |
| **Gen-2** | **`G2_snr_precision_fusion`** | **`decoding_index_rewrite`** | **通过 (`draft`)** | **`0.9340` (`5/5` / `5/5`, `1.23x` 耗时)** | **`+0.2420`** | **`+0.0658`** | **PASS** (`0.9013` vs `0.8439`) | **PROMOTE** |

## 2. 关键验证点
1. **反稻草人基线**：`G1_l2_clip` 在 5/5 种子上都赢了弱基线（`+0.0672`），但强制对照 `cheapest_rival`（单查询 z-score + 固定均权融合）后直接暴露出 `-0.1090` 劣势，被 Stage 3 确定性击杀（退出码 `2`）。
2. **密码学溯源入账与防膨胀压缩**：所有 Stage 2/3 回执均经 SHA-256 验真后写入 [evolution_ledger.jsonl](artifacts/evolution_ledger.jsonl)，再由 `evolve-consolidate` 压缩为固定上限的 [evolution_priors_final.json](artifacts/evolution_priors_final.json) 与瘦身简报 [evolution_brief_final.md](artifacts/evolution_brief_final.md)。
3. **跨代失败记忆真拦截、真转向**：第 2 代 `audit --memory` 确定性拦截了重复尝试死胡同轴 `representation_transform` 的草稿，并生成外科修复指令 [g2_repeat_repair_brief.md](artifacts/g2_repeat_repair_brief.md)，促使方案转向未尝试的正交轴 `decoding_index_rewrite`，最终 5/5 种子全面胜出并晋级。

## 3. 一键复现
~~~sh
python studies/ideate_evolve_demo/run_evolve_demo.py
~~~
