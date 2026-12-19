"""Separate the effect of a prompt, differences in length, and grade instability."""

import json
from collections import Counter
from compare import scoring, drafts
from limited import stats as short
from revision import stats as alternate
from method_only import score


def summarize():
    orig = scoring()["cases"]
    alt = alternate()["cases"]
    brief = short()["cases"]
    stripped = score()["by_case"]
    d = drafts()
    pairs = list(zip(orig, alt, brief, stripped, d["plain"], d["guided"], strict=True))

    def more(b, a):
        return len(b["method"]) + len(b["control"]) > len(a["method"]) + len(
            a["control"]
        )

    counts = Counter(
        ("longer" if more(b, a) else "same_or_shorter") + "_" + o["better"]
        for o, _, _, _, a, b in pairs
    )
    agree = {
        name: sum(o["plain"] == x["plain"] for o, x in zip(orig, items, strict=True))
        for name, items in (("second_pass", alt), ("concise", brief))
    }
    return dict(
        length_by_preference=counts,
        plain_grade_agreement=agree,
        plain_A_all_three=[
            o["case"]
            for o, x, y, _, _, _ in pairs
            if o["plain"] == x["plain"] == y["plain"] == "A"
        ],
        guided_A_only=[
            o["case"] for o in orig if o["guided"] == "A" and o["plain"] != "A"
        ],
        guided_value_with_and_without_control=[
            o["case"] for o, _, _, s, _, _ in pairs if o["better"] == s == "guided"
        ],
        guided_and_concise_win=[
            o["case"]
            for o, _, y, _, _, _ in pairs
            if o["better"] == "guided" and y["better"] == "concise"
        ],
    )


if __name__ == "__main__":
    print(json.dumps(summarize(), indent=2))
