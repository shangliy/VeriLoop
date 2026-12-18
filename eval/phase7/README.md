# Held-back prompt comparison

Freeze this code before inference. Evaluate the remaining ten sci_token rows from Phase 3 in file order, disjoint by task ID from the [pilot](../phase6/README.md). The earlier pilot motivated the shorter prompt. These are constructed claims with new wording on development data. They do not measure independent scientific validity.

Run both prompts once on the same source and claim, alternating order. Fix the Phase 6 Qwen model digest, CPU settings, seed, output schema and context limit. Primary outcome is unnecessary referrals on five clean claims. Also report referrals on three swapped splits and two unsupported causal claims. Count invalid or truncated answers separately. No retries or prompt selection on these ten tasks. Keep model responses advisory even if they appear accurate.

Run `python eval/phase7/compare.py --run /tmp/opinions.jsonl` with local Ollama. Score with `python eval/phase7/compare.py --summary /tmp/opinions.jsonl`.
