# Gradient-Space Control-Variate Shrinkage for Doubly Robust Neural Recommendation

## 1. Problem & Domain-Physics Gap
Doubly Robust (DR) learning is the standard framework for debiasing neural recommenders trained on Missing-Not-At-Random (MNAR) user feedback (Wang et al. ICML 2019; Saito 2020; Guo et al. SIGIR 2021 MRDR; Li et al. ICML 2023 StableDR). In pseudo-label DR training, the risk over the full user-item matrix $\mathcal{D}$ with observation indicators $o_{u,i} \in \{0, 1\}$, estimated propensities $\hat{p}_{u,i}$, and imputed labels $\hat{y}_\phi(u,i)$ is:
$$\mathcal{L}_{\mathrm{DR}}(\theta) = \frac{1}{|\mathcal{D}|} \sum_{(u,i)\in\mathcal{D}} \left[ \ell(\hat{r}_\theta(u,i), \hat{y}_\phi(u,i)) + \frac{o_{u,i}}{\hat{p}_{u,i}}\Bigl(\ell(\hat{r}_\theta(u,i), y_{u,i}) - \ell(\hat{r}_\theta(u,i), \hat{y}_\phi(u,i))\Bigr) \right].$$

Prior variance-reduction methods—such as DRos weight shrinkage (Su et al. ICML 2020) and MRDR (Guo et al. SIGIR 2021)—operate on **1D scalar loss/value estimation** and implicitly assume a uniform unit control-variate coefficient ($\alpha = 1$) across all parameters during backpropagation. However, deep neural recommenders (MF, LightGCN, SASRec) optimize high-dimensional sparse embedding tables under extreme power-law popularity skew where $>99\%$ of pairs are unobserved: an imputation model $\hat{y}_\phi$ can be accurate for frequent head items yet noisy and popularity-biased for sparse tail items.

## 2. Exact First-Principles Derivation (Zero Free Black-Box Symbols)
For any parameter group $\theta^{(g)}$ (e.g., an item-popularity stratum of the embedding table or a network layer), rewrite the generalized DR parameter gradient with scalar control-variate coefficient $\alpha_g \in \mathbb{R}$ as:
$$g_{\alpha}^{(g)} = \underbrace{\frac{1}{|\mathcal{D}|}\sum_{(u,i)\in\mathcal{D}} \frac{o_{u,i}}{\hat{p}_{u,i}} \nabla_{\theta^{(g)}} \ell(\hat{r}_\theta, y_{u,i})}_{g_{\mathrm{IPS}}^{(g)}} + \alpha_g \underbrace{\frac{1}{|\mathcal{D}|}\sum_{(u,i)\in\mathcal{D}} \left(1 - \frac{o_{u,i}}{\hat{p}_{u,i}}\right) \nabla_{\theta^{(g)}} \ell(\hat{r}_\theta, \hat{y}_\phi)}_{g_{\mathrm{CV}}^{(g)}}.$$

**Proposition 1 (Unbiasedness & Exact Gradient Variance Condition).**
1. Whenever propensities are unbiased ($\hat{p}_{u,i} = p_{u,i}$), $\mathbb{E}[g_{\mathrm{CV}}^{(g)}] = 0$, so $g_{\alpha}^{(g)}$ is **strictly unbiased for EVERY $\alpha_g \in \mathbb{R}$**—including group-specific $\alpha_g$.
2. The exact trace variance of the parameter-group gradient is the quadratic:
   $$\mathrm{Tr}\bigl(\mathrm{Cov}(g_\alpha^{(g)})\bigr) = \mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)})\bigr) + 2\alpha_g\,\mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}, g_{\mathrm{CV}}^{(g)})\bigr) + \alpha_g^2\,\mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)})\bigr).$$
3. Consequently, **standard DR ($\alpha_g = 1$) STRICTLY INCREASES parameter-group gradient variance over pure IPS ($\alpha_g = 0$)** whenever:
   $$\rho_g := \frac{\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}, g_{\mathrm{CV}}^{(g)}))}{\sqrt{\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}))\,\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)}))}} > -\frac{1}{2}\sqrt{\frac{\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)}))}{\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}))}}.$$
4. The **exact variance-minimizing group-wise control-variate coefficient** is:
   $$\alpha_g^* = -\frac{\mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}, g_{\mathrm{CV}}^{(g)})\bigr)}{\mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)})\bigr)}.$$

**Proposition 2 (Bias-Aware MSE Shrinkage Under Miscalibrated Propensities).**
When $\hat{p}_{u,i} \ne p_{u,i}$, $\mathbb{E}[g_{\mathrm{CV}}^{(g)}] = b_{\mathrm{imp}}^{(g)} \ne 0$ (imputation bias leaking into group $g$) while $\mathbb{E}[g_{\mathrm{IPS}}^{(g)}] - g_{\mathrm{true}}^{(g)} = b_{\mathrm{IPS}}^{(g)}$. Minimizing exact gradient MSE $\mathbb{E}\|g_\alpha^{(g)} - g_{\mathrm{true}}^{(g)}\|_2^2$ yields:
$$\alpha_g^{\mathrm{MSE}} = \frac{-\mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}, g_{\mathrm{CV}}^{(g)})\bigr) - \langle b_{\mathrm{IPS}}^{(g)}, b_{\mathrm{imp}}^{(g)} \rangle}{\mathrm{Tr}\bigl(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)})\bigr) + \|b_{\mathrm{imp}}^{(g)}\|_2^2}.$$
Notice the double protection: whenever imputation is noisy (large $\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)}))$) OR biased (large $\|b_{\mathrm{imp}}^{(g)}\|_2^2$) on tail items, $\alpha_g^{\mathrm{MSE}}$ automatically shrinks toward $0$, whereas when imputation is accurate on head items, $\alpha_g^* \to 1$ recovers full DR variance reduction.

## 3. Practical Zero-Serving-Overhead Algorithm (`GradCV-DR`)
- **Partitioning**: Partition parameters into $G$ groups: scoring head + $M=4$ item-frequency quantile strata of the item embedding table + user embedding table.
- **Unbiased Cross-Fitted Estimation (Preventing Own-Batch Bias)**: Split each training step's minibatch into two disjoint halves $(B_1, B_2)$; compute EMA covariance estimates of $\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{IPS}}^{(g)}, g_{\mathrm{CV}}^{(g)}))$ and $\mathrm{Tr}(\mathrm{Cov}(g_{\mathrm{CV}}^{(g)}))$ using half $B_1$ (via Hutchinson-free exact inner products over $K=4$ micro-subbatches) to set $\hat{\alpha}_g \in [0, 1]$ applied to the gradient computed on half $B_2$ (and vice versa). Because $\hat{\alpha}_g$ is independent of the minibatch it multiplies, **unbiasedness under exact propensities is preserved strictly in finite samples**.
- **Overhead**: Zero extra inference latency, zero extra model parameters; training cost increases by $\le 1.15\times$ (computing $g_{\mathrm{IPS}}$ and $g_{\mathrm{CV}}$ from two backward passes on the same cached forward activations, or 1-step EMA update every 10 steps).

## 4. Prior-Art Differentiation
- **DR-JL (Wang et al. ICML 2019), MRDR (Guo et al. SIGIR 2021), StableDR (Li et al. ICML 2023), TDR**: All hard-code $\alpha = 1$ across all parameter groups; MRDR optimizes the imputation network for scalar loss variance rather than adapting parameter-group gradient shrinkage.
- **DRos (Su et al. ICML 2020) & Slate OPE Control Variates (Kiyohara et al. WSDM 2022)**: Shrink scalar propensity weights for 1D policy-value estimation, not multi-layer / popularity-stratified neural gradients.
- **Classic Monte Carlo Control Variates (Owen 2013)**: Provides the scalar formula; our contribution is proving how power-law imputation heterogeneity induces opposite-sign gradient variance regimes across embedding strata in MNAR neural recommendation and deriving a finite-sample unbiased cross-fitted gradient operator.

## 5. Controlled Experimental Plan, Matched Controls & Failure Boundary
- **Benchmarks**: Standard unbiased MCAR-test recommendation datasets—**Coat**, **Yahoo! R3**, and **KuaiRec** (fully observed dense test matrix)—plus controlled semi-synthetic MNAR sweep varying imputation error asymmetry between head and tail items.
- **Backbones**: MF, LightGCN, and SASRec; strictly identical propensity model $\hat{p}$, imputation model $\hat{y}_\phi$, hidden dimension, optimizer, and 5 random seeds across ALL arms.
- **Mandatory Controls & Ablations**:
  1. Pure IPS ($\alpha=0$), Standard Pseudo-Label DR ($\alpha=1$), DRos (Su et al. 2020), MRDR (Guo et al. 2021), StableDR (Li et al. 2023).
  2. **Global Validation-Tuned Scalar $\alpha \in [0, 1]$ Control** (tests whether per-stratum/layer $\alpha_g^*$ genuinely beats one shared global shrinkage scalar).
  3. **Random-Stratum Control** (partitions item embeddings into 4 *random* groups instead of popularity quantiles—isolates whether popularity-aligned imputation heterogeneity drives the gain).
  4. **LOO Ablations**: `w/o cross-fitting` (same-batch $\hat{\alpha}_g$, testing own-batch correlation bias), `layer-only` (no popularity strata), and `stratum-only` (no layer split).
- **Explicit Switching / Failure Boundary**: When imputation accuracy is uniform across all item strata ($\delta_{\mathrm{tail}} \approx \delta_{\mathrm{head}} \approx 0$), $\hat{\alpha}_g \to 1$ globally and `GradCV-DR` reduces cleanly to standard DR (zero gain expected, zero degradation). Gains should scale monotonically with head-vs-tail imputation error disparity and be largest on **Tail-Item NDCG@10** and **gradient trace variance reduction**.
