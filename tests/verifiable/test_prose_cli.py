"""The strict flag documented in paper-writing-fusion must reach the G10 gate."""

import json
from veriloop_write.gates.g10_prose_and_tex import main


def test_anti_defensive_opt_in(tmp_path):
    source = tmp_path / "draft.tex"
    report = tmp_path / "result.json"
    args = ["--tex", str(source), "--out-json", str(report)]
    source.write_text("Our method still lags behind BM25.")
    assert main(args) == 0
    assert main(args + ["--strict-anti-defensive"]) == 2
    assert (
        json.loads(report.read_text())["metrics"]["prose"]["defensive_writing_hits"]
        == 1
    )
    source.write_text("BM25 retrieves more complete sets on this sample.")
    assert main(args + ["--strict-anti-defensive"]) == 0
