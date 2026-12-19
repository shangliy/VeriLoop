# Decision audit

[中文筛选报告](idea-stage/IDEA_REPORT.md) · [离线阅读](idea-stage/IDEA_REPORT.html) · [后续问题](refine-logs/FINAL_PROPOSAL.md)

This is a stopped screen. The prior [backup](refine-logs/EXPERIMENT_PLAN.md) and [retest](refine-logs/RELEASE_PLAN.md) rules both failed their local criteria. The next question is under revision. The review gate has no positive independent receipt.

## Reproduce

Run the commands here with Python 3.11 or newer. The inputs are the published AMLB tables from [Gijsbers et al.](https://www.jmlr.org/papers/v25/22-0493.html). We replay recorded outcomes, without rerunning any framework. Both scripts verify SHA-256 before analysis. Output directories below use scratch storage.

~~~bash
set -e
scratch=$(mktemp -d)
base=https://raw.githubusercontent.com/PGijsbers/amlb-results/43a87ff4c44f847f5c785ca1c8714c8e9ddfb7f0/data
curl -fsSL "$base/amlb_2021Q3.csv" -o "$scratch/old.csv"
curl -fsSL "$base/amlb_2023Q2.csv" -o "$scratch/new.csv"
python replay.py "$scratch/old.csv" "$scratch/decisions.json" > "$scratch/pilot.json"
python release.py "$scratch/old.csv" "$scratch/new.csv" "$scratch/suites.json" > "$scratch/release.json"
for name in decisions pilot suites release; do cmp "$name.json" "$scratch/$name.json"; done
python verify.py "$scratch/old.csv"
~~~

Each entry in decisions.json covers ten matched folds and counts the failures of one primary and its alternative backups. Each entry in suites.json contains historical ranking signals and the subsequent binary failure outcome. The [question decision](question.json) is intentionally non-advancing. The results are descriptive of the recorded versions and environments.
