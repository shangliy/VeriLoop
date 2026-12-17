# Phase 6 · 主张核验先导试验

这份协议在首次模型推理之前提交。只比较共享来源下的主张核验组件。未执行整套 RW 或 VeriLoop 科研流程，不能据此给科研系统排名。

固定 [Phase 3](../phase3/results.json) 的 sci_token 前十行，按文件顺序取值。五份原样准确率、三份把验证集当作测试集的替换、两份在正确数字上追加无证据的因果推断。试验标签由构造方式决定，模型看不到标签。数据已用于开发，正式确认集须隔离。

| 条件 | 流程 |
|---|---|
| direct | 直接判断 |
| rw_method | 只加入 [RW 核验方法原文](https://github.com/ozrwayne/rw-research-skill/blob/d9222371749d3785e22d3d2784316f15f1914c74/skills/rw-claim-audit/references/method.md) |
| combined | VeriLoop 指标按键绑定与独立语义判断取并集 |
| semantic | 去掉绑定，保留相同语义判断 |
| binding | 去掉模型，只核验第一句的测试集准确率 |

每个模型条件使用同一台机器、Ollama、同一模型摘要、上下文 2048、最多 64 个输出 token、温度 0、种子 42、单次请求、无外部工具。combined 复用 semantic 的逐例回执，避免第二次采样造成差异。输入长度随方法变化，按实际用量报告。无模型的 binding 计零 token。模型输出只允许 PASS 或 BLOCK。无效响应计为未决，准确率分母保留全部任务。无重试挑选。按行轮换方法顺序，不按延迟排名。

主要指标是十例判对数。另报五个构造缺陷的命中数和五个干净对照的误拦数。分开报告数值错误和无依据因果推断。样本很小，不做优越性检验。保留逐例输出及耗时，禁止按结果选择展示子集。

使用指定版本 RW 的本地副本和预装的 qwen2.5:3b，运行以下命令。仅访问本机 Ollama。

```sh
python eval/phase6/pilot.py --rw /path/to/rw-research-skill --out /tmp/vl-pilot.jsonl
python eval/phase6/pilot.py --summarize /tmp/vl-pilot.jsonl
```

## 首次运行结果

[冻结协议 9f1491a](https://github.com/shangliy/VeriLoop/commit/9f1491a448eb12e61579d5d2c5d824956b504203) · [逐例回执](pilot.jsonl) · [汇总](summary.json) · [归档复核](ARCHIVE.md)

| 方法 | 判对 / 10 | 切分错误命中 / 3 | 因果错误命中 / 2 | 误拦 / 5 | 输入 / 输出 token |
|---|---:|---:|---:|---:|---:|
| direct | 10 | 3 | 2 | 0 | 988 / 98 |
| rw_method | 5 | 3 | 2 | 5 | 3108 / 110 |
| combined | 5 | 3 | 2 | 5 | 1228 / 110 |
| semantic | 5 | 3 | 2 | 5 | 1228 / 110 |
| binding | 8 | 3 | 0 | 0 | 0 / 0 |

本机 Ollama 的 Qwen2.5 3B 完成 30 次推理，无未决。两种扩展提示均把全部样本判为 BLOCK。联合规则继承了全部误拦。按键绑定只覆盖数值，无法判断追加的因果句。这次试验不支持自动硬拦语义告警。直接判断在十例上全对，提示语言、长度和具体措辞可能影响结果。保留此结果，后续另取未见任务评估，避免在这十例上挑提示。回执是本地记录，无法独立证明模型身份。
