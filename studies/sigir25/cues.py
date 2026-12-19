"""Coarse application nouns only. Applied after the ten-case development round."""

import json
import re
import sys
from pathlib import Path

VOCAB = """text generation|personalization|personalized|image|video|audio|multimedia|multimodal|text-to-video|text-to-image|documents|web pages|queries|products|e-commerce|shopping|news|food|music|fashion|points of interest|location|spatial|scientific|papers|citation|patents|legal|health|financial|educational|users|user behavior|user preferences|feedback|social|session|long sequences|short videos|dialogue|conversation|question answering|answers|passages|knowledge graphs|entities|tables|code|software|search engines|advertising|clicks|click-through rate|cold-start|cross-domain|long-tail|reasoning|tools|web agents|multi-agent|llms|large language models|recommender systems|search results|ranked lists|time series|real-world|mobile|online reviews|user reviews|events|trajectories|privacy|fairness|bias|efficiency|accuracy|evaluation|benchmarks|retrieval-augmented generation|retrieval augmented generation|rag|rag systems|recommendation|information retrieval|data sparsity|robustness|safety|multi-hop|temporal|sequential|aspect-based|conversational|explanations|collaborative filtering|item identifiers|search intent|ads|item descriptions|human judgments|training data|human preferences|summarization|relevance judgments|retrieval systems|retrievers|user simulators|user interactions|behavior sequences""".split(
    "|"
)


if __name__ == "__main__":
    rows = json.loads(Path(sys.argv[1]).read_text())
    prior = json.loads(Path("background.json").read_text())
    extra = json.loads((Path(sys.argv[2]) / "resolved").read_text())
    for row, p in zip(prior[10:], rows[10:], strict=True):
        text = p["title"] + " " + re.split(r"(?<=[.?!])\s", p["abstract"])[0]
        row["cues"] = [
            w for w in VOCAB if re.search(r"\b" + re.escape(w) + r"\b", text, re.I)
        ]
        if row["case"] == 27:
            row["prior"] = row["prior"][:3] + [
                dict(
                    year=2023,
                    key="e_1_3_2_1_19_1",
                    title="Query Rewriting in Retrieval-Augmented Large Language Models",
                ),
                dict(
                    year=2023,
                    key="e_1_3_2_1_33_1",
                    title="Learning to Filter Context for Retrieval-Augmented Generation",
                ),
            ]
        if row["case"] == 49:
            row["prior"] = [
                row["prior"][0],
                row["prior"][-1],
                dict(
                    year=2023,
                    key="e_1_3_2_1_7_1",
                    title="Bianque-1.0: Improving the question ability of medical chat model",
                ),
                dict(
                    year=2023,
                    key="e_1_3_2_1_29_1",
                    title="Huatuo-26m, a large-scale Chinese medical QA dataset",
                ),
            ]
        if not row["prior"]:
            data = json.loads((Path(sys.argv[2]) / p["doi"].split("/")[-1]).read_text())
            for r in data:
                meta = extra.get(r.get("DOI"))
                if meta and meta["year"] <= 2023:
                    row["prior"].append(
                        dict(
                            year=meta["year"], key=r["key"], title=meta["article-title"]
                        )
                    )
                if len(row["prior"]) == 5:
                    break
    print(json.dumps(prior[10:], ensure_ascii=False, indent=2))
