# Discovery 07 工作记录

> 已归档。此研究超出[当前选题范围](../README.md)，后续计划仅保留作历史记录。

[选题与结果](idea-stage/IDEA_REPORT.md) · [协议](plan.md) · [下一轮](refine-logs/EXPERIMENT_PLAN.md)

在本目录使用 Python 3.10+。数据说明见 [CollegeMsg](https://snap.stanford.edu/data/CollegeMsg.html) 与 [email-Eu-core](https://snap.stanford.edu/data/email-Eu-core-temporal.html)。输入只在本地临时目录。主程序在首个种子用直接遍历复核每个删边点。

~~~bash
set -eo pipefail
d=$(mktemp -d)
curl -fsSL https://snap.stanford.edu/data/CollegeMsg.txt.gz -o "$d/vl07college.gz"
curl -fsSL https://snap.stanford.edu/data/email-Eu-core-temporal.txt.gz -o "$d/vl07mail.gz"
sha256sum -c plan.sha256
python pilot.py "$d" | cmp - result.json
python identity.py "$d" | cmp - identity.json
python null.py "$d" | cmp - null.json
~~~
