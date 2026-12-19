# Experiment tracker

| Run | Split | Evidence | Outcome |
|---|---|---|---|
| R0 | Development | Phase 13 distance.json | Byte-identical replay of 26 pilot questions |
| R1 | Test, train | results.json, natural.tex | Lower aggregate completion and higher Multi completion on both splits |
| R2 | Test, train | controlled.tex | Test interval touches zero. Primary criterion unmet |
| R3 | Test, train | results.json, controlled.interaction | Negative point estimates. Test interval crosses zero |
| E1 | Test, train | sensitivity.json | First annotation and composition analysis added after scoring |

The local pre-analysis design digest is b574bb381a24cd861392a6fe94a4b6a70e2f0c1f880e8e9c343c2a278937dd9f. The first analysis and augmented replay produced byte-identical results.json. A fresh archive run matched all four digests in receipts.sha256.
