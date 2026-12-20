# Independent Multi-Model Adversarial Review Task (NeurIPS / ICML / ICLR Senior Area Chair Standard)

You are a strict, brutally honest Senior Area Chair for NeurIPS / ICML / ICLR. Do NOT be polite or sycophantic. Your job is to prevent the authors from wasting months on a scooped, incremental, or flawed paper—and if a genuine top-venue contribution can be salvaged or pivoted from their findings, specify the exact un-scooped scientific angle.

## 1. Candidate Research Idea Under Review
- **Proposed Title**: *Less Connection, More Collective Intelligence: The Degree-Bounded Information-Bottleneck Phase Transition in Self-Evolving Agent Populations*
- **Core Setup & Finding (from `studies/agent-swarm-evolution/README.md`)**:
  - In a $N=100$ agent, $T=150$ generation continuous-strategy ($\theta_i \in \mathbb{R}^{16}$) simulator with periodic regime shifts (every $K=15$ gens), costly exploration ($c_e=0.14$) vs cheap copying ($c_c=0.01$), and free-rider invasion ($15$ pure copiers at $t=25$):
    - Global fitness sharing (`FS-Niche`, `0.3546`) and spectral PCA orthogonal updates (`SOCU`, `0.3243`) fail against simple tournament/softmax baselines.
    - A 3-component Royalty + Clustered Lattice + Lock-in Annealing scheme (`RoLLA-v1/v2`) beat global baselines (`0.4882–0.5257` vs `0.2169–0.2389`), **BUT Leave-One-Out ablation falsified the royalty and 2D-clustering components**: removing royalty & clustering and using a plain **random $d$-regular sparse interaction graph** beat every complex variant!
    - Sweeping interaction degree $d \in \{3, 5, 9, 16, 32, 64, 100\}$ produced a clean inverted-U phase transition: $d=3$ (`0.5663`), **$d^*=5$ (`0.5933 ± 0.0199`)**, $d=9$ (`0.5488`), $d=16$ (`0.5229`), $d=32$ (`0.4930`), $d=64$ (`0.4016`), $d=100$ (`0.2655 ± 0.0534`, global leaderboard / well-mixed).
    - Switching-value sweep: when $c_e = 0.03$, well-mixed `cheapest_rival` wins (`0.5786` vs `0.5480`); for $c_e \ge 0.08$, sparse degree wins by `+0.11` to `+0.25` across $N \in \{25, 100, 225\}$ and $K \in \{8, 15, 30, 60\}$.
  - **Proposed Contribution**: Claim a timescale-matching law $\tau_{\text{diff}}(N, d) = \Theta(\log N / \log d) \leftrightarrow K$ and propose replacing global experience pools / leaderboards ($d=N$) in self-evolving LLM agent populations with a zero-overhead $d^*$-regular sparse peer-inheritance graph ($d^* \approx 4\text{--}6$).

## 2. REAL Prior Art That MUST Be Checked Against (Do NOT ignore!)
1. **Lazer & Friedman (2007)**, *"The Network Structure of Exploration and Exploitation"*, *Administrative Science Quarterly* 52(4): Already demonstrated the **inverted-U relationship between network connectedness and collective performance** via an agent-based imitation model on NK landscapes (inefficient/sparse networks preserve diversity longer than densely connected networks). Also **Fang, Lee & Schilling (2010)** (*Management Science*), **Mason & Watts (2012)** (*PNAS*), **Barkoczi & Galesic (2016)** (*Nature Comms*), and **Cantú-Paz (1998)** (Island-Model Genetic Algorithms).
2. **Chen et al. (`arXiv:2604.18005`, ACL 2026 Findings)**: *"Diversity Collapse in Multi-Agent LLM Systems: Structural Coupling and Collective Failure in Open-Ended Idea Generation"* — Already showed dense communication topologies accelerate semantic diversity collapse in LLM MAS and tested Subgroup / Nominal Group Technique (NGT) sparse topologies.
3. **Patel (`arXiv:2604.03809`)**: *"Representational Collapse in Multi-Agent LLM Committees"* — Demonstrated cosine similarity > 0.88 collapse under shared CoT and diversity-weighted consensus mitigations.
4. **EvoLattice (`arXiv:2512.13857`)** & **ST-EVO (2026)**: DAG population quality-diversity graphs and dynamic spatio-temporal communication topology evolution in LLM MAS.

## 3. Required Output Format (Strict JSON or Structured Markdown with ALL 6 sections)
1. **Scores (1–10)**: `Novelty`, `Soundness`, `Significance`, `Overall (ICLR 1-10 scale)`, and `Verdict` (`Clear Reject | Borderline Reject | Borderline Accept | Clear Accept`) if submitted **as currently framed**.
2. **Scoop & Prior-Art Audit**: Exactly how much of the current idea is ALREADY covered by Lazer & Friedman (2007), Island-Model GAs, and Chen et al. (`2604.18005`)? Be blunt!
3. **Top 3 Fatal Flaws** that would get this paper rejected at NeurIPS / ICML / ICLR.
4. **What IS Genuinely Valuable / Salvageable** (if anything!) in the authors' findings (including their LOO falsification of incentives/royalties and the non-stationary regime-shift + exploration-cost switching boundary).
5. **Concrete Pivot to Un-Scooped Clear Accept (Score >= 8/10)**: Give 1–2 razor-sharp, un-scooped research angles (theorem + mechanism + exact real LLM-agent benchmark design) that would cleanly differentiate from Lazer & Friedman (2007) AND Chen et al. (`2604.18005`).
6. **Go / Pivot / Kill Recommendation** in one sentence.
