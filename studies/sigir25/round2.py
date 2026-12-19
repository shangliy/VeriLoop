"""Additional set, with target abstracts used for problem context only."""

from pathlib import Path
import re
import sys
import json
from prepare import pool, sortkey, GROUPS


def choose(html, program):
    groups = pool(html, program)
    result = []
    for (group, _, n), count in zip(GROUPS, [1, 0, 10, 8, 14, 17], strict=True):
        opts = sorted(groups[group], key=sortkey)[n:]
        result.extend(opts[:count])
    assert len(result) == 50
    return sorted(result, key=sortkey)


def prefix(text):
    out = []
    for sentence in re.split(r"(?<=[.?!])\s+", " ".join(text.split()))[:3]:
        if re.search(
            r"\b(we|our|herein|this (work|study|research|paper|article)|propos\w*|introduc\w*|experiments?|results?|empirical|demonstrat\w*|in this|this paper|this approach|novel|new framework|present\w*|outperform\w*|to (address|tackle|solve|overcome|bridge|mitigate|alleviate)|solution)\b",
            sentence,
            re.I,
        ):
            break
        out.append(sentence)
    return " ".join(out)[:650]


if __name__ == "__main__":
    rows = choose(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes())
    Path(sys.argv[3]).write_text(json.dumps(rows))
    print(sum(bool(prefix(p["abstract"])) for p in rows))
