"""Dataflow example only. Operators are intentionally undefined."""


def retrieve(question, evidence, index):
    query = rewrite(question, evidence)
    passages = search(index, query, k=10)
    return passages
