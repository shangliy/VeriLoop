"""Retrospective transfer probes from dated excerpts. No access to an answer key."""

import hashlib
import json
import re
from datetime import date

if __package__:
    from . import research_question as rq
else:
    import research_question as rq


def fingerprint(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


# Each match is a suggestion for inspection, never a claim about the full paper.
DONORS = {
    "masked": (r"masked (?:items|tokens|steps)", r"left and right context"),
    "self_train": (r"self-generated (?:solutions|answers|labels)", r"fine-tun\w*"),
}
RECIPIENTS = {
    "agent": (r"reasoning traces", r"actions", r"interleav\w*"),
    "retrieval": (r"passage retrieval", r"dual.encoder"),
}
TASKS = {
    "agent": (
        "成功轨迹中的中间动作",
        "新任务上的成功率",
        "工具调用次数及上下文长度",
        "只允许使用当前动作之前的观察",
    ),
    "retrieval": (
        "多跳检索链中的桥接段落",
        "新问题的完整证据召回率",
        "候选池及每题检索篇数",
        "只允许使用当轮已有查询和已检索段落",
    ),
}


def transfer(method, task):
    unit, outcome, budget, restriction = TASKS[task]
    if method == "masked":
        question = f"训练时让模型利用后续信息补全{unit}，在只能看到过去的部署条件下，能否提高{outcome}？"
        rival = "双向上下文只提供训练时可见的捷径。"
        probe = f"对同一批序列遮住同一目标，比较双向补全和仅用前缀预测。固定更新量，按任务来源留出测试集。测试时{restriction}。"
        stop = "若收益只在允许看后续内容时出现，撤回可部署收益主张。"
    else:
        question = f"让模型为{unit}生成训练标签时，高置信筛选能否提高{outcome}？"
        rival = "筛选只保留了简单样本，重复训练就能得到相同收益。"
        probe = f"在相同起点、生成预算和训练量下，比较高置信筛选与按难度配平的随机筛选，另保留未更新模型。独立抽验标签，按任务来源留出测试集。测试时{restriction}。"
        stop = "若只超过未更新模型，撤回筛选有效的解释。"
    return dict(question=question, rival=rival, probe=probe, budget=budget, stop=stop)


def build(packet):
    if not isinstance(packet, dict) or set(packet) != {"cutoff", "sources"}:
        raise ValueError("expected cutoff and sources only")
    cutoff = date.fromisoformat(rq._text(packet, "cutoff"))
    rows = packet["sources"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("dated sources required")
    seen = set()
    matches = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "date", "locator", "text"}:
            raise ValueError("expected only versioned arXiv id, date, locator and text")
        key = rq._text(row, "id")
        rq._text(row, "locator")
        text = rq._text(row, "text")
        when = date.fromisoformat(rq._text(row, "date"))
        if not re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}v1", key) or key in seen:
            raise ValueError("require unique arXiv v1 sources")
        if when > cutoff or key[:4] != when.strftime("%y%m"):
            raise ValueError("check source date against cutoff and identifier month")
        seen.add(key)
        matches[key] = {}
        for role, patterns in (DONORS | RECIPIENTS).items():
            hits = [re.search(pattern, text, re.I) for pattern in patterns]
            if all(hits):
                matches[key][role] = [hit.group() for hit in hits]
    cards = {}
    provenance = {}
    for src, roles in sorted(matches.items()):
        for method in sorted(roles.keys() & DONORS.keys()):
            for dest, targets in sorted(matches.items()):
                if src == dest:
                    continue
                for task in sorted(targets.keys() & RECIPIENTS.keys()):
                    card = transfer(method, task)
                    cid = fingerprint(card)[:16]
                    cards[cid] = card
                    provenance.setdefault(cid, []).append(
                        dict(source=src, method=method, target=dest, task=task)
                    )
    return dict(
        status="draft" if cards else "inspect",
        packet_sha256=fingerprint(packet),
        matches=matches,
        provenance=provenance,
        cards=dict(sorted(cards.items())),
    )


AXES = ("importance", "novelty", "mechanism", "discrimination")


def review_form(run):
    if not run["cards"]:
        raise ValueError("no transferable pair found")
    return dict(
        batch=fingerprint(run),
        reviewer="",
        items={
            k: dict(proposal=v, scores=dict.fromkeys(AXES), reason="")
            for k, v in run["cards"].items()
        },
    )


def assess(run, reviews):
    form = review_form(run)
    reviewers = set()
    scores = {k: {axis: [] for axis in AXES} for k in form["items"]}
    if len(reviews) < 2:
        raise ValueError("require two separate reviews")
    for review in reviews:
        reviewer = rq._text(review, "reviewer").casefold()
        if reviewer in reviewers or review.get("batch") != form["batch"]:
            raise ValueError("duplicate reviewer or changed batch")
        reviewers.add(reviewer)
        items = review.get("items")
        if not isinstance(items, dict) or items.keys() != form["items"].keys():
            raise ValueError("review all proposals")
        for cid, item in items.items():
            rq._text(item, "reason")
            if item.get("proposal") != run["cards"][cid]:
                raise ValueError("proposal changed during review")
            values = item.get("scores")
            if not isinstance(values, dict) or set(values) != set(AXES):
                raise ValueError("missing review axis")
            for axis, value in values.items():
                if type(value) is not int or value not in range(1, 6):
                    raise ValueError("integer ratings from 1 to 5 required")
                scores[cid][axis].append(value)
    return dict(
        status="inspect", batch=form["batch"], reviewers=len(reviewers), scores=scores
    )
