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
