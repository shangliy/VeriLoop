"""Rebuild a scoped PaperDoctor-format review from the local pilot evidence."""

import hashlib
import json
from pathlib import Path
from analyze import analyze
from followup import summarize

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "paperdoctor/reports"


def read(name):
    return (ROOT / name).read_text()


def require(value, label):
    if not value:
        raise ValueError(label)


def audit():
    for manifest in ["plan.sha256", "outputs.sha256"]:
        for line in read(manifest).splitlines():
            digest, name = line.split()
            require(
                hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
            )
    text = read("README.md")
    raw = list(map(json.loads, read("rows.jsonl").splitlines()))
    extra = list(map(json.loads, read("followup.jsonl").splitlines()))
    logs = {r["key"]: r for r in raw if r["arm"] == "log"}
    require(
        len(extra) == len(logs) == 64 and {r["key"] for r in extra} == logs.keys(),
        "follow-up keys",
    )
    for r in extra:
        original = logs[r["key"]]
        require(
            all(
                r[k] == original[k]
                for k in ["digest", "model", "case", "state", "fast"]
            ),
            "follow-up mapping",
        )
        before, after = original["prompt"].split(". Used ")
        require(
            r["prompt"] == before + "." + after.split(": succeeded.")[1],
            "follow-up prompt",
        )
    strict = analyze(ROOT / "rows.jsonl")
    relaxed = summarize(raw + extra)
    require(
        strict == json.loads(read("result.json")) and not strict["advance"], "primary"
    )
    require(relaxed == json.loads(read("sensitivity.json")), "sensitivity")
    models = ["qwen2.5:3b", "llama3.2:latest"]
    arms = ["none", "log", "rule"]
    expected = []
    for model in models:
        for arm in arms:
            v = strict[model][arm]
            expected.append(
                [
                    str(v[k])
                    for k in (
                        "blocked_wrong_fast",
                        "cleared_wrong_slow",
                        "invalid",
                        "paired_correct",
                    )
                ]
            )
    expected.extend(
        [
            [
                " / ".join(map(str, (relaxed[m][a][i] for i in (0, 1, 3))))
                for a in arms + ["failure_only"]
            ]
            for m in models
        ]
    )
    rows = [
        [s.strip() for s in line.strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("|")
        and line.rstrip().endswith("|")
        and line.split("|")[-2].strip()[0:1].isdigit()
    ]
    require(len(rows) == 8, "table length")
    for i, (cells, nums) in enumerate(zip(rows, expected, strict=True)):
        label = ["Qwen2.5 3B", "Llama 3.2"][i // 3 if i < 6 else i - 6]
        prefix = (
            [label if i % 3 == 0 else "", ["无", "原始日志", "自写规则"][i % 3]]
            if i < 6
            else [label]
        )
        require(cells == prefix + nums, f"table row {i + 1}")
    claims = []
    checks = {}

    def item(
        quote, claim, source, kind, skill, reason, reference, status="pass", suggest=""
    ):
        require(quote in text, quote)
        c = dict(
            id=len(claims) + 1,
            quote=quote,
            claim=claim,
            source=source,
            evidence_type=[kind],
        )
        claims.append(c)
        checks.setdefault(skill, []).append(
            dict(c, status=status, reason=reason, reference=reference, suggest=suggest)
        )

    item(
        "每个模型 8 次经验写入、96 次选择。",
        "两个模型的预设请求完整。",
        "冻结主试",
        "code",
        "code",
        "按模型、任务、记忆、状态和选项顺序检查了 208 条请求，表中 24 个主试计数与记录一致。",
        "analyze.py · rows.jsonl",
    )
    item(
        "两个模型均未满足限制解除后规则比另两组各多误选至少两次慢方案的门槛。",
        "自写规则增加错误的预设假设未通过。",
        "冻结主试",
        "experiment",
        "exp",
        "解除后无记忆、日志、规则的误选分别为 Qwen 1/8/1、Llama 0/4/4。",
        "plan.md · result.json",
    )
    item(
        "完整日志相对无记忆在限制未解除时分别少错 9 和 12 次，在解除后分别多错 7 和 5 次。",
        "完整日志对两种错误有相反方向的影响。",
        "事后检查",
        "experiment",
        "exp",
        "第二张表 24 个计数复算一致，但宽松评分是在观察输出后确定的。",
        "followup.py · sensitivity.json",
        "warning",
        "下一轮提前锁定解析规则，按任务而非选项顺序报告不确定性。",
    )
    for m, want in zip(models, ["56.25%", "70.59%"], strict=True):
        n, log_counts = relaxed[m]["none"], relaxed[m]["log"]
        gain, cost = n[0] - log_counts[0], log_counts[1] - n[1]
        require(f"{gain / (gain + cost):.2%}" == want, "crossing")
    item(
        "交点分别为 56.25% 与约 70.59%。",
        "相等错误成本下经验交点可复算。",
        "事后检查",
        "theoretical",
        "theory",
        "令收益与代价相等，得到 9/16 和 12/17。两个分数均来自宽松评分。",
        "sensitivity.json",
    )
    item(
        "已提出用前提、验证器和反证来筛选持久化规则。",
        "已有工作讨论以反证检验经验写入。",
        "问题与近邻",
        "related_work",
        "prior",
        "FGSE 摘要描述了应用前提、验证器和反证任务。此处只核对方法描述，未复现论文。",
        "https://arxiv.org/abs/2611.14326",
    )
    item(
        "失败记忆会不会让智能体停止检查条件，从而失去纠正错误经验的机会？",
        "待验证的多轮行为假设。",
        "下一项可证伪问题",
        "experiment",
        "exp",
        "所有输入均直接提供当前约束，没有自主查询、真实执行或下一轮学习的行为记录。",
        "collect.py · cases.json",
        "unverifiable",
        "保留为问题。比较自动展示状态与需要主动检查状态的可执行环境。",
    )
    checks["claim"] = claims
    REPORTS.mkdir(parents=True, exist_ok=True)
    for skill, items in checks.items():
        doc = {"results": items}
        if skill == "exp":
            doc["plan"] = [
                dict(
                    claims[-1],
                    priority="high",
                    feasibility="blocked",
                    mode="eval",
                    goal={
                        "metric": "首次恢复时间、未检查率及累计成功数",
                        "requires": "多轮工具环境与预先锁定的查询成本",
                    },
                )
            ]
        (REPORTS / f"check_{skill}.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
        )


if __name__ == "__main__":
    audit()
