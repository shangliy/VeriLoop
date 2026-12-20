# Shared-Prior Diversity Ceilings: Why Optimal Interaction Degree Increases with Pretrained Correlation in Self-Evolving LLM Agent Populations

## 1. Problem & Domain-Physics Gap
Self-evolving LLM agent populations (e.g., OpenEvolve / AlphaEvolve-style verifiable program and skill evolution) increasingly adopt sparse topologies or heuristic islands to avoid homogenization collapse in global top-K experience pools. This engineering intuition is borrowed directly from classic complex-systems theory (Lazer & Friedman 2007; Fang et al. 2010; Island-Model GAs), which assumes agents are **statistically independent unless linked** ($\rho_0 = 0$).

Real LLM populations violate this assumption fundamentally:
1. **Non-Zero Shared Pretrained Prior ($\rho_0 > 0$)**: Agents instantiated from the same base LLM family exhibit strong pairwise behavioral and error correlation even with *zero* inter-agent communication (e.g., correlated reasoning errors and canonical code templates).
2. **Multi-Parent Context Synthesis Cost ($O(d \cdot L)$)** & **Asymmetric Verification Cost ($c_e \gg c_c$)**: Reading $d$ peers burns context tokens and induces in-context modal contraction, while generating and unit-testing a fresh solution costs far more compute than inheriting a verified peer program.

## 2. Core Theoretical Mechanism & Counter-Intuitive Reversal
We model a population of $N$ agents evolving verifiable programs over a non-stationary stream of task regimes (shifting every $K$ generations) connected by a persistent interaction graph $G$ with spectral gap $\gamma = 1 - \lambda_2(G)$ and measurable zero-link proposal correlation $\rho_0 \in [0, 1)$.

Using Markov-mixing effective sample size reduction under correlated proposals, the population's effective independent explorer count is bounded by:
$$N_{\mathrm{eff}}(N, \rho_0, \gamma) = \frac{N}{1 + (N-1)\bigl[\rho_0 + (1-\rho_0)\,\rho_{\mathrm{int}}(\gamma, \beta)\bigr]}$$
where $\rho_{\mathrm{int}}(\gamma, \beta)$ is the interaction-induced correlation determined by graph spectral gap $\gamma$ and selection intensity $\beta$.

This simple identity yields **three sharp, falsifiable predictions that reverse naive Lazer & Friedman (2007) prescriptions**:
1. **Hard Diversity Ceiling for Homogeneous Swarms**: As $N \to \infty$, $N_{\mathrm{eff}} \le 1 / \rho_0$ regardless of how sparse $G$ is made. For a single-family LLM swarm with $\rho_0 = 0.40$, cutting degree from $d=N$ to $d=2$ can at most yield $2.5$ effective independent searchers—making extreme sparsity futile.
2. **Optimal Degree $d^*$ *Increases* with $\rho_0$ (Reversal of Naive Sparsity Advice)**: When $\rho_0$ is high, sparsity buys almost no extra $N_{\mathrm{eff}}$ while delaying post-shift breakthrough diffusion by $\tau(\gamma)$; therefore the optimal interaction degree $d^*(\rho_0, K)$ shifts *upward* as $\rho_0$ increases (exploit faster when intrinsic diversity is already capped).
3. **Quantifiable Model-Heterogeneity vs. Topology-Sparsity Substitution Rate**: Mixing $M$ distinct LLM model families reduces $\rho_0 \mapsto \bar{\rho}_0(M)$, unlocking strict super-additive gains from sparse persistent topology only when $\bar{\rho}_0(M)$ falls below a critical threshold $\rho_{\mathrm{crit}}(K, c_e/c_c)$.

## 3. Prior-Art Differentiation (Dual-Channel Audit)
- **Classic foundations** (Lazer & Friedman 2007 *ASQ*; Fang et al. 2010 *MS*; Cantú-Paz 1998; Giacobini et al. 2005 *IEEE TEVC*; Rogers 1988 / Rendell et al. 2010 *Evolution*): All assume $\rho_0 = 0$ (independent isolated agents) and single-parent noiseless cloning. None derive the $\rho_0$-driven diversity ceiling or the reversal that $d^*$ increases with $\rho_0$.
- **2024–2026 LLM MAS frontier** (FunSearch *Nature* 2024; AlphaEvolve 2025; Chen et al. `arXiv:2604.18005` ACL 2026 Findings; Patel `arXiv:2604.03809`; DySCo `arXiv:2606.01828`; TopoPrior `arXiv:2605.17359`): Study stationary ideation or static/heuristic island archives without separating persistent spectral-gap topology from dynamic selection-intensity throttling, and without characterizing the $(\rho_0, \gamma, K)$ trade-off in verifiable continual program evolution.

## 4. Falsifiable Experimental Protocol & Mandatory Controls
- **Real Verifiable LLM Program-Evolution Benchmark** (NOT a toy Gaussian simulator):
  - $N = 32$ LLM agents evolving executable Python solutions/heuristics across a rotating non-stationary benchmark stream (4 distinct verifiable coding/algorithmic domains—e.g., LiveCodeBench dynamic programming, graph optimization, SQL/table synthesis, and regex/parsing—rotating every $K \in \{8, 16\}$ generations, fixed token + verifier-call budget per generation).
  - **Direct Empirical Measurement of $\rho_0$**: Before linking agents, measure zero-link proposal correlation $\rho_0$ via pairwise execution-error correlation + AST/embedding similarity across 3 population mixes: **1-family** (Qwen-2.5-Coder-14B), **2-family** (+ Llama-3.1-8B/DeepSeek-Coder), and **3-family** (+ Mistral/Gemma/Claude-Haiku), holding total inference cost fixed.
- **Mandatory Anti-Confound Controls & Kill Criterion**:
  1. **Dynamic Random-$d$ Well-Mixed Tournament** (freshly sampling $d$ random peers from the global archive every generation, zero persistent graph edges, identical context tokens & selection pressure) — **Kill Test**: if dynamic random-$d$ matches persistent $d$-regular / modular graphs across all $(\rho_0, K)$ cells, persistent topology has zero causal effect beyond selection intensity.
  2. **Temperature-Matched Global Softmax** (matched to empirical takeover time).
  3. **FunSearch Fixed Islands**, **Chen et al. Subgroup/NGT**, and **Global Top-K Experience Pool ($d=N$)**.
- **Out-of-Sample Extrapolation Test**: Fit the $(\rho_0, \gamma)$ effective-sample-size model on $K=8$ and 1-family/2-family swarms, then predict the optimal degree shift $d^*$ on held-out $K=16$ and 3-family swarms before running them.
- **Metrics**: Post-shift pass@1 area-under-curve, generations to 80% recovery, unique passing solution count, empirical $N_{\mathrm{eff}}$ vs. theoretical bound, and total token + verifier-call Pareto frontier.
