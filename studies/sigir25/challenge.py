"""Generate a challenge for a new proposal, with optional worked counterexamples."""

import argparse
import json
from math import dist
from statistics import mean


def coordinates():
    # A sign reversal is an orthogonal change of basis.
    a = [1, 2, -1]
    b = [-v for v in a]
    pooled = [mean(pair) for pair in zip(a, b, strict=True)]

    def scores(user, items):
        return [user * x for x in items]

    def gram(items):
        return [[x * y for y in items] for x in items]

    return dict(
        local=[scores(1, a), scores(-1, b)],
        pooled=scores(1, pooled),
        relations_equal=gram(a) == gram(b),
    )


def assignment():
    # Same composition per arm. Timing shifts some purchases within the horizon.
    arms = {
        "early": [(1, 1), (0, 1), (0, 0), (0, 0)],
        "late": [(0, 1), (0, 1), (0, 0), (0, 0)],
    }
    return {
        name: dict(
            all_assigned=mean(end for _, end in rows),
            selected=mean(end for now, end in rows if not now),
        )
        for name, rows in arms.items()
    }


def margin():
    keep = [(1.0, 0.0), (-1.0, 0.0)]
    removed = (0.0, 1.0)
    docs = keep + [removed]

    def maximum(q, items):
        return max(sum(x * y for x, y in zip(q, v, strict=True)) for v in items)

    def loss(q):
        return maximum(q, docs) - maximum(q, keep)

    # The midpoint of retained vectors reproduces the removed vector on the x axis.
    midpoint = [mean(pair) for pair in zip(*keep, strict=True)]
    residual = dist(midpoint, removed)
    return [
        dict(q=q, loss=loss(q), bound=abs(q[1]) * residual)
        for q in [*keep, (0.8, 0.6), (0.6, 0.8), removed]
    ]


def cost():
    # Two slots, exposure weights 1 and 0. Same initial group gap in both lists.
    return [
        dict(scores=[1, s], exposure_transferred=1, utility_loss=1 - s)
        for s in (0.99, 0.1)
    ]


def setup():
    # Number of actions, first visits, and return visits on the same workload.
    plans = {"single": (6, 4, 2), "prefix": (7, 2, 1), "whole": (9, 2, 0)}
    return [
        dict(
            opening=c,
            revisit=r,
            costs={
                name: actions + c * opened + r * returns
                for name, (actions, opened, returns) in plans.items()
            },
        )
        for c, r in [(0, 0), (4, 0), (4, 3)]
    ]


DRILLS = {
    "setup": (
        36,
        setup,
        "两种流程达到相同决策时，减少单次操作数会在哪些条件下反而增加总成本？",
        "把成本拆成操作、首次加载和回访。示例中逐条、按前缀和整组处理各在一个场景最省。找出策略切换的代价比，再实测该比值。示例数字为构造值，短文第36题的真实标签回放另见 transfer/pilot。",
    ),
    "coordinates": (
        6,
        coordinates,
        "哪些变化不影响各方本地决策，却会改变合并结果？",
        "给一方的用户和物品同时变号。本地打分不变，平均物品向量却全部归零。比较传关系与先对齐再传向量，计入锚点、通信和物品重叠率。若共享坐标始终稳定，优先简单聚合。",
    ),
    "assignment": (
        15,
        assignment,
        "比较人群是否由干预后的变量筛选？构造总体效果为零的例子。",
        "每组四人，最终各有两人购买。提前展示使一人提前购买，剔除当下购买者后两组构成不同。按最初分组比较固定窗口累计购买，单独估计购买时间。该设计只能识别分配策略的效果。",
    ),
    "margin": (
        28,
        margin,
        "什么操作在已见输入上始终无效？换一个合法输入能否使它决定胜负？",
        "训练查询只沿横轴，纵轴词元从未胜出。对任意查询，删去它的最大内积分数损失至多为查询纵坐标绝对值，因为保留项最大分至少为两者均值零。用损失上界与排序间隔决定是否回读，并计入回读成本。",
    ),
    "cost": (
        42,
        cost,
        "在离目标同样远的两个系统上，做同样大小的修正，代价一定相同吗？",
        "两组各一项，仅首位获得曝光。交换两项转移同样的曝光，损失取决于分差。报告多种预算下的最小代价，并用小列表穷举检验贪心交换的误差。",
    ),
}


def challenge(topic, reveal=False):
    case, run, question, explanation = DRILLS[topic]
    result = dict(
        question=question,
        task="保留首稿。写出最小输入、首稿和替代方法各自的预测、保持不变的量、额外开销和放弃替代方法的条件。预测相同时先找区分实验，证据不足时保留首稿并标记未决。",
    )
    if reveal:
        result.update(case=case, example=run(), interpretation=explanation)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic", choices=DRILLS)
    parser.add_argument("--reveal", action="store_true")
    args = parser.parse_args()
    print(json.dumps(challenge(args.topic, args.reveal), ensure_ascii=False, indent=2))
