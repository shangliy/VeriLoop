#!/usr/bin/env bash
# Run from the repository root. Never overwrite an existing handoff.
set -euo pipefail
ws=studies/agent-failure-memory
if [[ -f "$ws/recovery/results.json" && -f "$ws/passport.json" ]]; then
  exec ./veriloop passport export-rw -w "$ws" --project-id agent-failure-memory \
    --title '失败记忆与主动检查' --stage analysis --to-stage design --out rw-recovery.json "$@"
fi
if [[ ! -e "$ws/passport.json" && "${1:-}" != --check ]]; then
  inputs=()
  for file in "$ws"/{README.md,referee.md,plan.md,plan.sha256,outputs.sha256,cases.json,collect.py,analyze.py,followup.py,rows.jsonl,followup.jsonl,result.json,sensitivity.json,audit_paper.py,paperdoctor/reports/check_*.json,screening/{protocol.md,search.json,pool.csv,seeds.csv}}; do
    inputs+=(--material "${file#"$ws"/}")
  done
  ./veriloop passport record -w "$ws" "${inputs[@]}" \
    --doctor paperdoctor/review/review.json --screen screening/round1.json \
    --question '失败经验是否让智能体错过主动检查和纠错的机会？' \
    --decision '保留单步描述，重新设计有真实反馈的多轮工具实验。' \
    --unknown '主动查询是否减少，是否延迟恢复，策略改写有无额外收益？' \
    --next '核查剩余候选文献，再冻结自动展示和自主查询的配对实验。' \
    --stop '若主动查询机会缺失，停止反馈机制主张。若定期检查追平，停止复杂策略增益主张。'
fi
./veriloop passport export-rw -w "$ws" --project-id agent-failure-memory \
  --title '失败记忆与主动检查' --stage review --to-stage design "$@"
