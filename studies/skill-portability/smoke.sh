#!/usr/bin/env bash
# Run only this trusted, local command task. No container isolation.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
work=$(mktemp -d)
echo "Private replay workspace: $work"
python3 prepare.py "$1" "$work/run"
cd "$work/run"
export NACRA_HOME="$work/home" NACRA_HOST=127.0.0.1
NACRA_PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
export NACRA_PORT NACRA_URL="http://127.0.0.1:$NACRA_PORT"
nacra init --token-file "$NACRA_HOME/owner.token" > "$work/init.log"
printf 'client: {token_file: owner.token}\nworker: {command_allow: [python3]}\n' > "$NACRA_HOME/config.yaml"
nacra serve > "$work/serve.log" 2>&1 &
server=$!
cleanup() {
    if [[ -n "${worker:-}" ]]; then kill "$worker" 2>/dev/null || true; fi
    kill "$server" 2>/dev/null || true
    wait || true
}
trap cleanup EXIT
for attempt in {1..10}; do
    kill -0 "$server"
    if nacra brief > "$work/brief.log" 2>&1; then break; fi
    if [[ $attempt == 10 ]]; then exit 1; fi
done
nacra token create --role worker --token-file "$NACRA_HOME/worker.token" > "$work/token.log"
nacra worker --token-file "$NACRA_HOME/worker.token" > "$work/worker.log" 2>&1 &
worker=$!
nacra task import task --name skill-replay
nacra campaign apply campaign.yaml
nacra campaign apply campaign.yaml --apply
python3 - <<'PY'
import json, os, time, importlib.metadata
from pathlib import Path
from nacra.control.client import HttpControlClient
token = (Path(os.environ["NACRA_HOME"]) / "owner.token").read_text().strip()
client = HttpControlClient(os.environ["NACRA_URL"], token)
cursor = count = 0
deadline = time.monotonic() + 60
while count < 3:
    if time.monotonic() >= deadline:
        raise TimeoutError(f"Only {count} committed")
    page = client.events_wait(cursor, kinds=["trial.committed"], timeout_s=5)
    cursor = page.next_seq
    count += len(page.events)
sql = """
    SELECT t.arm,t.trial_id,t.state,t.verdict,g.passed,g.metrics
    FROM trials t JOIN grades g USING (trial_id) WHERE t.state='committed' ORDER BY t.arm
"""
expected = json.loads(Path("task/tests/expected.json").read_text())
# Parquet ingestion may lag the event log.
while True:
    result = client.results_query(sql)
    if len(result.rows) >= len(expected) or time.monotonic() >= deadline:
        break
    cursor = client.events_wait(cursor, timeout_s=1).next_seq
if result.truncated or [row[0] for row in result.rows] != sorted(expected):
    raise ValueError(f"Incomplete or duplicate trial records: {[row[0] for row in result.rows]}")
receipt = dict(nacra=importlib.metadata.version("nacra"), mode="offline_replay", arms={})
for arm, trial, state, verdict, passed, metrics in result.rows:
    if state != "committed" or passed is not True or json.loads(metrics) != expected[arm]:
        raise ValueError(f"Invalid replay for {arm} {state=} {passed=} {metrics=}")
    receipt["arms"][arm] = dict(trial=trial, state=state, verdict=verdict, passed=passed,
                                 metrics=json.loads(metrics))
Path("receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
PY
nacra events verify
cat receipt.json
