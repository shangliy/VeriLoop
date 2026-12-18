# Held-back prompt comparison

Freeze this code before inference. Evaluate the remaining ten sci_token rows from Phase 3 in file order, disjoint by task ID from the [pilot](../phase6/README.md). The earlier pilot motivated the shorter prompt. These are constructed claims with new wording on development data. They do not measure independent scientific validity.

Run both prompts once on the same source and claim, alternating order. Fix the Phase 6 Qwen model digest, CPU settings, seed, output schema and context limit. Primary outcome is unnecessary referrals on five clean claims. Also report referrals on three swapped splits and two unsupported causal claims. Count invalid or truncated answers separately. No retries or prompt selection on these ten tasks. Keep model responses advisory even if they appear accurate.

Run `python eval/phase7/compare.py --run /tmp/opinions.jsonl` with local Ollama. Score with `python eval/phase7/compare.py --summary /tmp/opinions.jsonl`.

## First run

The code was committed locally as 16adf5c before the 20 requests. The [receipts](opinions.jsonl) and [summary](summary.json) are local observations. No remote model attestation was performed.

| Prompt | Unnecessary review / 5 clean | Split swaps referred / 3 | Causal overclaims referred / 2 | Unresolved / 10 |
|---|---:|---:|---:|---:|
| Extended | 5 | 3 | 2 | 0 |
| Direct | 0 | 3 | 2 | 0 |

The longer instruction referred every example. The short prompt separated the ten cases on this model. Five clean cases leave considerable uncertainty about the false referral rate. This single template family and seed do not establish reliability on natural defects or other models. Neither prompt can authorize release.

## Manuscript label checks

Both the [single-column manuscript](main-labels.json) and the [ICML draft](icml-labels.json) contain 257 matched Lexend text spans across four figures. See the [replay command](../../docs/PAPERDRAW.md#check-for-stale-figure-labels). Substitute paper/main.pdf for the single-column manuscript and use a new output directory. The PNG preview filenames in each report refer to the local replay directory.
