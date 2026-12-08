---
name: theory-exp-loop
description: Closed-loop Theory <-> Experiment Diagnosis, Optimization, and Theory-Revision workflow (`./veriloop refine`). Use whenever experimental results are poor or fail to beat the baseline — never merely disclose weak results and stop; escalate systematically across L1 (implementation/hyperparameter audit) -> L2 (intermediate mechanism verification probe) -> L3 (theoretical assumption diagnosis & revision) with monotonic code checkpoints and claims.py synchronization until the revised theory beats the baseline or rigorously isolates the broken assumption.
argument-hint: "[workspace-path] [--metric acc --direction higher --baseline-value 0.80]"
---

# Theory ↔ Experiment Closed-Loop Refinement Workflow (`./veriloop refine`)

> **Core Scientific Rule:** Honesty means never fabricating or hiding bad results—it **never** means passively disclosing a sub-baseline result and moving on to write a paper. **If your theory is right, the experiment should work; if it does not work after verifying the implementation, the theory itself has a flaw or missing assumption that must be diagnosed, revised, and re-tested.**

## Pipeline Architecture

```
Round 0: Anchor Baseline + Initial Method on Validation
   │
   ├── Beats Baseline (> min_gain)? ──▶ YES ──▶ Sync G4b evidence ──▶ Proceed to bind / draft
   │
   └── NO (Sub-baseline / Poor Result) ──▶ BLOCK paper drafting, enter L1 → L2 → L3 loop:
         │
         ├─ Phase L1 (Rounds 1–2): Implementation & Protocol Audit
         │    • Check bugs, loss scale, gradient flow, numerical stability, train/eval parity, LR/schedule
         │    • Snapshot best `code/`; auto-rollback regressions; log `claims.py diagnose --level impl_bug|hyperparam`
         │
         ├─ Phase L2 (Round 3): Intermediate Mechanism Verification (`--probe-cmd`)
         │    • Directly measure the intermediate quantity your theory predicts (variance, alignment, rank, calibration, convergence rate)
         │    • Does the predicted mechanism actually happen in code? Log `claims.py diagnose --level mechanism_check`
         │
         └─ Phase L3 (Rounds 4–N): Theory Diagnosis & Structural Revision
              • If L1 is clean and L2 fails—or moves without lifting the primary metric—the theory has a flaw
              • Write explicit assumption revision in `wiki/THEORY_REVISION.md` + `claims.py diagnose --level theory_flaw --theory-revised`
              • Implement revised mechanism in `code/` and re-run until `BEAT_BASELINE` (exit 0)
              • If exhausted across L1–L3: exit 2 (`THEORY_FALSIFIED_AFTER_L1_L3`) and emit `wiki/THEORY_EXP_DIAGNOSIS.md`
```

## Executable CLI Usage

```bash
# Standalone closed-loop refinement pipeline
./veriloop refine \
  -w ./workspace \
  --metric-name val_acc --direction higher \
  --baseline-cmd "python3 code/run_baseline.py" \
  --method-cmd "python3 code/run_method.py" \
  --probe-cmd "python3 code/probe_mechanism.py" \
  --max-rounds 6 \
  --provider claude-cli

# Integrated inside the 8-stage end-to-end research pipeline (`./veriloop research`)
./veriloop research -w ./workspace --level 1 \
  --idea "Spectral-normalized routing improves OOD generalization" \
  --train-cmd "python3 code/run_method.py" \
  --baseline-cmd "python3 code/run_baseline.py" \
  --probe-cmd "python3 code/probe_mechanism.py" \
  --metric-name val_acc --direction higher \
  --refine-rounds 6 --provider claude-cli
```

## Required Outputs & Artifacts
1. **`.veriloop_refine/loop_history.jsonl`** — Immutable round-by-round metrics, diagnostics, rollback decisions, and theory revisions.
2. **`.veriloop_refine/checkpoints/best/`** — Monotonic best verified snapshot of `code/`.
3. **`wiki/THEORY_EXP_DIAGNOSIS.md`** — Human-readable L1→L2→L3 diagnostic table showing every hypothesis, intermediate probe, and theoretical revision.
4. **`claims.json` sync** — Automatically records `claims.py diagnose` entries on sub-baseline rounds and `claims.py evidence --metric-value` on improving rounds so Gate `G4b` (`beats pre-registered baselines`) is enforced mechanically.

## Handoff Rule
- **`BEAT_BASELINE` (`rc=0`)** → Advance to `paper_bind.py`, `/paper-writing-fusion`, and `/verifiable-gate`.
- **`THEORY_FALSIFIED_AFTER_L1_L3` (`rc=2`)** → **STOP method-paper drafting.** Present `wiki/THEORY_EXP_DIAGNOSIS.md` to the user to decide between (a) a deeper theoretical pivot or (b) reframing around the rigorously proven theoretical counterexample/boundary.
