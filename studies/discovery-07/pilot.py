"""Offline snapshots. No personal records are written."""

from collections import Counter, defaultdict
import gzip
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def snapshot(events):
    counts = Counter((u, v) for u, v, t in events)
    return {
        (u, v): n + counts[v, u]
        for (u, v), n in counts.items()
        if u < v and counts[v, u]
    }


def curve(edges, order):
    # Reverse the removal order. An absent link consumes a slot but adds nothing.
    parent = {}
    size = defaultdict(lambda: 1)
    peak = 1

    def root(v):
        while v in parent:
            v = parent[v]
        return v

    def add(edge):
        nonlocal peak
        u, v = map(root, edge)
        if u != v:
            if size[u] < size[v]:
                u, v = v, u
            parent[v] = u
            size[u] += size[v]
            peak = max(peak, size[u])

    for e in edges.difference(order):
        add(e)
    n = len(order)
    values = {n: peak}
    grid = [i * n // 10 for i in range(11)]
    checkpoints = set(grid)
    for j in reversed(range(n)):
        if order[j] in edges:
            add(order[j])
        if j in checkpoints:
            values[j] = peak
    return [values[k] for k in grid]


def check_bfs(edges, order, values):
    for i, expected in enumerate(values):
        adj = defaultdict(set)
        for u, v in edges.difference(order[: i * len(order) // 10]):
            adj[u].add(v)
            adj[v].add(u)
        remaining = set(adj)
        peak = 1
        while remaining:
            stack = [remaining.pop()]
            count = 0
            while stack:
                u = stack.pop()
                count += 1
                new = adj[u] & remaining
                remaining -= new
                stack.extend(new)
            peak = max(count, peak)
        if peak != expected:
            raise ValueError("BFS disagreement")


def assess(late, weights, universe):
    curves = defaultdict(list)
    realized = defaultdict(list)
    for seed in range(701, 721):
        order = sorted(universe)
        random.Random(seed).shuffle(order)
        for label, rank in [
            ("random", order),
            ("weak", sorted(order, key=weights.get)),
            ("strong", sorted(order, key=weights.get, reverse=True)),
        ]:
            y = curve(late, rank)
            if seed == 701:
                check_bfs(late, rank, y)
            curves[label].append([n / y[0] for n in y])
            half = rank[: len(rank) // 2]
            realized[label].append(len(late.intersection(half)) / len(half))
    avg = statistics.mean
    means = {k: [avg(z) for z in zip(*v)] for k, v in curves.items()}
    gaps = [
        avg(s[1:-1]) - avg(w[1:-1]) for s, w in zip(curves["strong"], curves["weak"])
    ]
    return dict(
        n=len(universe),
        initial=y[0],
        delta=avg(gaps),
        seed_range=[min(gaps), max(gaps)],
        random_minus_weak=avg(means["random"][1:-1]) - avg(means["weak"][1:-1]),
        realized_half={k: avg(v) for k, v in realized.items()},
        curves=means,
    )


def split(rows, p):
    lo = min(t for u, v, t in rows)
    hi = max(t for u, v, t in rows)
    mid = lo + (hi - lo) * p / 100
    early = snapshot(r for r in rows if r[2] < mid)
    late = snapshot(r for r in rows if r[2] >= mid)
    common = set(early) & set(late)
    return {
        k: assess(set(late), weights, universe)
        for k, weights, universe in [
            ("reference", late, late),
            ("history", early, early),
            ("surviving", early, common),
            ("reranked", late, common),
        ]
    }


def run(folder):
    results = {}
    for line in (ROOT / "inputs.sha256").read_text().splitlines():
        digest, name = line.split()
        path = folder / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
        with gzip.open(path) as f:
            events = [tuple(map(int, line.split())) for line in f if line.strip()]
        rows = [r for r in events if r[0] != r[1]]
        results[name] = dict(
            events=len(events),
            loops=len(events) - len(rows),
            primary=split(rows, 50),
            sensitivity=split(rows, 40),
        )
    primary = [r["primary"] for r in results.values()]
    results["premise"] = all(s["reference"]["delta"] >= 0.02 for s in primary)
    results["advance"] = results["premise"] and all(
        s["reference"]["delta"] - s["history"]["delta"] >= 0.02 for s in primary
    )
    return results


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
