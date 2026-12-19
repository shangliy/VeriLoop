"""Compose target-specific research probes from annotated source mechanisms."""

import csv
import hashlib
import io
from pathlib import Path

if __package__:
    from . import research_question as rq
else:
    import research_question as rq

LIBRARY = Path(__file__).resolve().parents[1] / "studies/idea-origins"
# One manipulable condition per role. The caller identifies the concrete object.
ROLES = {
    "sequence": ("把「{}」提前到首次不可逆操作之前", "保持原时机，匹配操作次数"),
    "state": ("向决策点提供真实的「{}」", "在难度层内置换同型状态，另保留原系统"),
    "order": ("仅置换「{}」的顺序", "保持语义身份，另做原顺序重测"),
    "conflict": ("隔离「{}」中的冲突更新", "随机隔离等量更新"),
    "budget": ("按未决程度重新分配「{}」", "在相同总额下均分"),
    "compression": (
        "让「{}」在最后一次需要精度的计算之后才压缩",
        "保持原压缩时机和相同最终大小",
    ),
    "ranking": ("按对最终决策的边际贡献重排「{}」", "按原始分数排序，固定候选池"),
    "partition": ("按初始名次交错分配「{}」", "沿用原分组，保持组大小"),
    "reuse": ("仅在依赖版本变化时重算「{}」", "逐次重算并核对逐项输出"),
    "drift": ("将「{}」切换到后续版本", "保留旧版本，在同一批任务上重放"),
    "proxy": (
        "用最终使用结果复核「{}」选出的赢家",
        "保留原评分选出的全部候选及落选者作对照",
    ),
    "sampling": ("从原始机会集合均匀抽取「{}」", "按现有日志频率抽取同样数量"),
    "choice": ("直接为「{}」打分并选择", "生成完整解释再作选择，记录推理成本"),
    "transfer": ("留出「{}」中两个已见条件的新组合", "在各条件的已见组合上匹配难度"),
    "pruning": ("允许「{}」在下一步重新进入候选集", "用同样名额继续扩展存活项"),
    "credit": (
        "按移除「{}」后的独立开发集损失分配更新量",
        "同一批对象均分更新量，最终测试集不参与分配",
    ),
}


def library(root=LIBRARY):
    files = [(root / f).read_bytes() for f in ("taste.csv", "moves.tsv")]
    originals = {}
    for row in csv.DictReader(io.StringIO(files[0].decode())):
        key = (
            row["id"]
            .removeprefix("https://arxiv.org/abs/")
            .removeprefix("https://doi.org/")
        )
        if key in originals:
            raise ValueError("duplicate reference")
        originals[key] = row
    moves = []
    for row in csv.DictReader(io.StringIO(files[1].decode()), delimiter="\t"):
        if None in row:
            raise ValueError("extra field")
        fields = {
            k: rq._text(row, k)
            for k in (
                "source",
                "signals",
                "assumption",
                "principle",
                "question",
                "test",
            )
        }
        source = fields["source"]
        original = originals.pop(source, None)
        if not original:
            raise ValueError("unknown or repeated source")
        tags = fields["signals"].split(",")
        if len(set(tags)) != 2 or len(tags) != 2 or not set(tags) <= ROLES.keys():
            raise ValueError("expected two distinct roles")
        moves.append(
            dict(
                source=source,
                url=original["id"],
                background=original["why"],
                assumption=fields["assumption"],
                insight=original["how"],
                principle=fields["principle"],
                new_question=fields["question"],
                test=fields["test"],
                signals=tags,
            )
        )
    if originals or not moves:
        raise ValueError("incomplete transfer library")
    return moves, hashlib.sha256(b"\0".join(files)).hexdigest()


def propose(spec):
    data = {k: rq._text(spec, k) for k in ("decision", "baseline", "outcome", "budget")}
    roles = spec.get("roles")
    if (
        not isinstance(roles, dict)
        or len(roles) < 2
        or not roles.keys() <= ROLES.keys()
    ):
        raise ValueError("map at least two task roles from " + ", ".join(ROLES))
    objects = {key: rq._text(roles, key) for key in roles}
    if len(set(objects.values())) != len(objects):
        raise ValueError("use distinct interventions")
    cards, digest = library()
    blocked = spec.get("exclude", [])
    if (
        not isinstance(blocked, list)
        or any(not isinstance(k, str) for k in blocked)
        or not set(blocked) <= {c["source"] for c in cards}
    ):
        raise ValueError("exclude must list known source ids")
    # No free-text matching or popularity prior. Never silently relax missing roles.
    pairs = {}
    for card in cards:
        pair = tuple(sorted(card["signals"]))
        if set(pair) <= roles.keys() and card["source"] not in blocked:
            pairs.setdefault(pair, []).append(card)
    proposals = []
    for pair, examples in sorted(pairs.items()):
        factors = [
            dict(role=k, change=ROLES[k][0].format(objects[k]), control=ROLES[k][1])
            for k in pair
        ]
        a, b = factors
        proposals.append(
            dict(
                question=f"{b['change']}后，{a['change']}还能改善{data['outcome']}吗？",
                factors=factors,
                derivations=[
                    dict(
                        source=c["source"],
                        url=c["url"],
                        background=c["background"],
                        insight=c["insight"],
                        move=c["principle"],
                        challenge=c["assumption"],
                    )
                    for c in examples
                ],
                protocol="在同一批独立单位上交叉两项干预及各自对照，保留原基线。记录四格原始结果与两次配对差的差。",
                stop="若两项不能独立改变，先重设对照。若差的差在预设等效区间内，撤回交互假设。区间过宽则保留未决。",
            )
        )
    return dict(
        status="draft" if proposals else "inspect",
        task=data,
        roles=objects,
        library_sha256=digest,
        exclude=blocked,
        proposals=proposals,
        next="逐条核对迁移前提，构造两种解释会作出不同决定的最小输入，再推导可执行方法。"
        if proposals
        else "未找到完整匹配。保留原题，独立推导，不要虚构任务条件。",
    )
