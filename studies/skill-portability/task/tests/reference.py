"""Independently derive expected counts from the registry via SQLite."""

import json
import sqlite3
import sys

SQL = """
WITH pairs AS (
 SELECT task, modelShort, harness, family,
 max(passCount) FILTER (WHERE condition='With Skills') AS y,
 max(passCount) FILTER (WHERE condition='No Skills') AS n
 FROM observations GROUP BY task,modelShort,harness,family
), selected AS (
 SELECT t.task,t.y,t.n,s.y-s.n AS d,
 CASE WHEN s.y<s.n THEN t.n ELSE t.y END AS a,
 CASE WHEN sum(p.y-p.n)<0 THEN t.n ELSE t.y END AS b,count(*) AS peers
 FROM pairs t JOIN pairs s ON t.task=s.task AND s.modelShort=t.modelShort
 JOIN pairs p ON p.task=t.task AND p.family<>t.family
 WHERE t.harness='OpenHands' AND t.modelShort=? AND s.harness<>'OpenHands'
 AND p.harness='OpenHands' GROUP BY t.task
)
SELECT sum(y) AS "on",sum(n) AS off,sum(a) AS A,sum(b) AS B,sum(max(y,n)) AS ceiling,
sum(max(a-y,0)) AS A_gain,sum(max(y-a,0)) AS A_loss,
sum(max(b-y,0)) AS B_gain,sum(max(y-b,0)) AS B_loss,
sum(d*(y-n)<0) AS opposite,sum(d*(y-n)<>0) AS nonzero,max(peers) AS peers,
3*count(*) AS trials FROM selected
"""


def reference(path):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE observations(task,modelShort,harness,family,condition,passCount)"
    )
    with open(path) as f:
        db.executemany(
            "INSERT INTO observations VALUES (:task,:modelShort,:harness,:family,:condition,:passCount)",
            json.load(f),
        )
    result = {}
    for key, name in zip(
        ("gpt", "opus", "gemini"), ("GPT-5.5", "Opus 4.7", "Gemini 3.1 Pro")
    ):
        row = dict(db.execute(SQL, (name,)).fetchone())
        row["advance"] = all(
            (row["A"] - row[k]) / row["trials"] >= 0.01 for k in ("on", "off", "B")
        )
        result[key] = row
    db.close()
    return result


if __name__ == "__main__":
    print(json.dumps(reference(sys.argv[1]), indent=2))
