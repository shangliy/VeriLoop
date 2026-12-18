# H05 correction after the frozen evaluation

The historical ID, ground truth rationale and manifest describe a global denominator error. That explanation is wrong. The frozen files remain unchanged for replay.

In [analyze_flame.py](workspaces/H05_DEF_09a_DenomBug/code/analyze_flame.py#L25-L32), RMSE and AIC use the length of the supplied response vector. Lines 79–88 pass each segment separately. Allowing for rounding, the reported segment sizes and RMSEs imply total SSE between 2.05805 and 2.06041 using segment sizes, or 4.26676 and 4.27157 using the full size twice. Only the former agrees with the logged 2.0594.

We retain the workspace-level defect label on a **post-hoc** basis. Lines 60–70 minimize error over breakpoints using all outcomes. Lines 97–116 reuse the selected breakpoint in every leave-one-out fold. Each held-out outcome participates in model selection, undermining the [out-of-sample interpretation](workspaces/H05_DEF_09a_DenomBug/report/report.md#L20-L22). A fresh estimate would require repeating selection inside each training fold. We did not estimate the size or direction of bias.

[Recomputed counts and arithmetic](../phase8/recheck.json) include a sensitivity analysis dropping H05. A workspace referral does not establish that a reviewer identified the cause. Run `python eval/phase8/recheck.py` from the project root.
