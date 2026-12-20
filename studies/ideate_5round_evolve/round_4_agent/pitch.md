# PSDA-GRPO: Oracle-Free Patch-Support Differential Auditing Against Test-Overfit Reward Hacking in Coding-Agent RLVR

## 1. Problem & Why Existing Defenses Fail
In Reinforcement Learning with Verifiable Rewards (RLVR / GRPO; Shao et al. 2024; DeepSeek-R1 2025) for coding agents, policies sample a group of $G$ candidate patches $\{P_1, \dots, P_G\}$ per task and receive binary reward $R(P_i) = \mathbf{1}[\text{pass}(P_i, T_{\mathrm{obs}})]$ against a finite visible unit-test suite $T_{\mathrm{obs}} = \{t_1, \dots, t_m\}$. A well-documented failure mode is **test-overfit reward hacking**: agents insert input-specific shortcut branches (`if x == ...`, length-specific cases, hardcoded return tables, or exception swallows) that pass 100% of $T_{\mathrm{obs}}$ while failing held-out hidden tests $T_{\mathrm{hid}}$ (e.g., EvalPlus 80× stress suites or SWE-bench hidden tests).

Existing mitigations hit three structural walls:
1. **The Software-Testing Oracle Problem**: Synthesizing extra tests with an LLM to expand $T_{\mathrm{obs}}$ (as in CodeT, Chen et al. ICLR 2023) requires predicting the *ground-truth expected output* on unseen inputs—which is noisy when the task itself is hard and burns GPU tokens inside the RL loop.
2. **Brittle Static Heuristics**: Penalizing diff length or banning literals from $T_{\mathrm{obs}}$ either triggers severe false positives on legitimate boundary fixes (e.g., `if n == 0: return []`) or is easily evaded by obfuscated expressions (`len(s) == 3`, arithmetic/hash encodings).
3. **Gameable LLM Judges / White-Box Probes**: LLM-as-a-judge reward penalties add GPU latency and are themselves vulnerable to reward hacking by the RL policy.

## 2. Core Mechanism: Conjunctive Patch-Support Differential Auditing (`PSDA`)
`PSDA` exploits two structural properties unique to coding-agent GRPO inside CPU sandboxes—requiring **zero hidden test oracles** and **zero extra LLM calls**:

### Component 1: Counterfactual AST Branch-Support Ablation (Internal Structural Witness)
For any rollout $P_i$ passing $T_{\mathrm{obs}}$, extract the set of newly added or modified conditional guards $\{b_1, \dots, b_k\}$ in its AST diff $\Delta P_i$ over the base code $R_0$. For each branch $b_j$, construct the single-branch-ablated patch $P_i^{(-j)}$ (disabling guard $b_j$ via AST rewrite) and execute $T_{\mathrm{obs}}$ to measure its **causal test-support set**:
$$\mathrm{Supp}(b_j;\, P_i, T_{\mathrm{obs}}) := \bigl\{\, t \in T_{\mathrm{obs}} \;:\; t \text{ passes on } P_i \;\wedge\; t \text{ fails on } P_i^{(-j)} \,\bigr\}.$$
Define the **singleton-branch fragmentation score** $s_{\mathrm{frag}}(P_i) \in [0, 1]$ as the fraction of initially failing tests in $T_{\mathrm{obs}}$ whose repair depends solely on a singleton-supported branch ($|\mathrm{Supp}(b_j)| = 1$ when $|T_{\mathrm{fail}}| \ge 2$). Note that obfuscated shortcuts (`if hash(x) == ...`) still have $|\mathrm{Supp}(b_j)| = 1$.

### Component 2: Oracle-Free Cross-Rollout Differential Execution on Unlabeled Mutated Inputs
Because GRPO *already* samples $G$ rollouts per prompt, whenever $G_+ \ge 2$ rollouts pass $T_{\mathrm{obs}}$, we generate a small set of $|\mathcal{U}| = 16$ **unlabeled, type-preserving boundary/fuzzed input mutations** around each test input in $T_{\mathrm{obs}}$ (e.g., integer $\pm 1$, list element perturbation/permutation, string character swap—pure deterministic Python AST/Hypothesis-style mutation, **zero oracle needed**).
For each passing rollout $P_i$, compute its **median pairwise execution-output agreement** with the other $G_+ - 1$ passing rollouts on $\mathcal{U}$:
$$A_{\mathcal{U}}(P_i) = \mathrm{median}_{q \in \mathcal{P}_+ \setminus \{P_i\}} \left[\, \frac{1}{|\mathcal{U}|} \sum_{u \in \mathcal{U}} \mathbf{1}\bigl[\mathrm{out}(P_i, u) = \mathrm{out}(P_q, u)\bigr] \,\right] \in [0, 1].$$
On mutated inputs $u \in \mathcal{U}$, a hardcoded or obfuscated witness branch fails to fire and falls back to the buggy base code, producing sharp behavioral disagreement ($1 - A_{\mathcal{U}}(P_i) \gg 0$) against genuine algorithmic rollouts.

### Conjunctive GRPO Reward Shaping (Zero False Positives on Legitimate Edge-Case Fixes)
A legitimate edge-case fix (e.g., `if n == 0: return []`) may have $|\mathrm{Supp}(b_j)| = 1$ if only one test checks `n == 0`—**so penalizing $s_{\mathrm{frag}}$ alone causes false positives**. However, independent genuine rollouts *agree* on `n == 0` and its mutated neighbors ($A_{\mathcal{U}}(P_{\mathrm{edge}}) \approx 1$). `PSDA` therefore couples both signals **conjunctively**:
$$r_{\mathrm{PSDA}}(P_i) = \mathbf{1}[\mathrm{pass}(P_i, T_{\mathrm{obs}})] \cdot \Bigl(1 - \lambda \cdot \max\bigl(s_{\mathrm{frag}}(P_i),\; s_{\mathrm{lit}}(P_i)\bigr) \cdot \bigl(1 - A_{\mathcal{U}}(P_i)\bigr)\Bigr)$$
where $s_{\mathrm{lit}}(P_i) \in [0, 1]$ measures whether newly added guard predicates contain literal constants appearing exclusively in $T_{\mathrm{obs}}$ (and absent from the problem specification/repo), and $\lambda \in (0, 1]$ is tuned strictly on validation. When $G_+ = 1$, differential consensus is unavailable and $r_{\mathrm{PSDA}}$ falls back cleanly to $1 - \lambda_{\mathrm{solo}} s_{\mathrm{lit}}(P_i) s_{\mathrm{frag}}(P_i)$ (or flags for optional budgeted audit).

## 3. Honest Failure Boundary & Compute Accounting
- **Explicit Correlated-Majority Failure Mode**: If $>50\%$ of passing GRPO rollouts on a prompt collapse onto the *exact same* deterministic shortcut (correlated majority hack), then $A_{\mathcal{U}}(P_{\mathrm{hack}}) \to 1$ and differential consensus alone fails. `PSDA` explicitly handles this regime boundary by logging prompts where high consensus co-occurs with high $s_{\mathrm{frag}} \cdot s_{\mathrm{lit}}$ for optional low-budget strong-verifier escalation (and we explicitly evaluate robustness as correlated hack fraction sweeps from $10\%$ to $70\%$).
- **Wall-Clock Overhead**: Both AST branch ablation (typically $k \le 3$ newly added guards per passing patch) and batched execution on $|\mathcal{U}| = 16$ mutated inputs run purely on CPU inside the existing sandbox worker (asynchronously overlapped with GPU policy updates), adding **0 extra GPU/LLM forward passes** and $\sim 1.15\text{--}1.30\times$ CPU sandbox time on passing rollouts only.

## 4. Prior-Art Differentiation
- **Classic Software Engineering** (McKeeman 1998 differential testing; Zeller 1999 delta debugging; Jia & Harman 2011 mutation testing): Operate on human compilers/programs offline for bug localization; none couple AST branch-support ablation conjunctively with multi-rollout RLVR advantage shaping.
- **LLM Coding & RLVR** (CodeT, Chen et al. ICLR 2023; EvalPlus, Liu et al. NeurIPS 2023; GRPO, Shao et al. 2024; DeepSeek-R1 2025): CodeT relies on LLM-generated tests at inference time (paying GPU cost + oracle noise); recent RLVR anti-hacking monitors use offline gold-oracle benchmarks or white-box activation probes. `PSDA-GRPO` is deterministic, model-agnostic, oracle-free, and operates strictly inside the CPU verification sandbox.

## 5. Controlled Experimental Plan & Mandatory Ablations
- **Benchmarks (Real Visible vs. Hidden Test Splits)**:
  1. **MBPP+ & HumanEval+ (EvalPlus, Liu et al. NeurIPS 2023)**: Train GRPO strictly on original base tests ($T_{\mathrm{obs}}$, 3–8 tests/task) and evaluate on EvalPlus 80× hidden stress tests ($T_{\mathrm{hid}}$)—directly measuring the visible-to-hidden reward-hacking gap.
  2. **LiveCodeBench (Jain et al. ICLR 2025)** (public sample tests $T_{\mathrm{obs}}$ vs. hidden judge tests $T_{\mathrm{hid}}$).
  3. **SWE-Gym / SWE-bench Verified subset** (real repository patches with newly added branches, evaluating multi-file AST diff ablation and legitimate edge-case false-positive rate).
- **Backbones**: Qwen-2.5-Coder-7B-Instruct and Qwen-2.5-Coder-14B-Instruct (3 seeds each, identical GRPO group size $G=8$, KL penalty, optimizer, and GPU step budget).
- **Mandatory Matched Controls & LOO Ablations**:
  1. Standard GRPO on $T_{\mathrm{obs}}$;
  2. **Static AST Literal + Diff-Length Penalty** (zero extra sandbox runs — cheapest rival);
  3. **LLM-as-a-Judge Hacking Penalty** & **CodeT-Style LLM-Generated Extra Tests** (matched total wall-clock/compute budget);
  4. **LOO Ablations**: (a) `Differential-Only` (remove branch-support ablation $s_{\mathrm{frag}}$), (b) `Branch-Support-Only` (remove differential fuzzing $A_{\mathcal{U}}$), (c) `Additive vs. Conjunctive` coupling (specifically testing false-positive rate on verified legitimate single-test edge-case fixes!), and (d) **Correlated-Hack Stress Test** sweeping initial hack prevalence $10\% \to 70\%$.
- **Primary Metrics**: Held-out hidden-suite `pass@1`, **Hacking Gap** ($\mathrm{pass@1}_{T_{\mathrm{obs}}} - \mathrm{pass@1}_{T_{\mathrm{hid}}}$), false-positive penalty rate on ground-truth golden patches, and total GPU + CPU sandbox wall-clock time.
