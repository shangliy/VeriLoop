"""VeriLoop-Write (S8-S9 + G8-G10): Automated Top-Venue Academic Writing & Hard-Gate Loop.

Attaches downstream of VeriLoop G1-G7 verified workspaces via a SHA-256-locked
`verified_manifest.json` snapshot and runs:
  - S8: Venue exemplar harvesting (OpenAlex / Semantic Scholar / arXiv) & Style Card distillation
  - S9: Manifest-locked section drafting (Pass 1) & 3-in-1 venue polish (Pass 2)
  - G8: Deterministic fact, citation-key & claim-strength diff gate
  - G9: 4-layer citation verification (arXiv -> CrossRef/DataCite DOI -> S2 -> abstract relevance)
        with automatic quarantine into `quarantined.bib`
  - G10: Quantitative de-AI prose lint (EN/ZH) + LaTeX compilation self-check
"""

__version__ = "0.1.0"
