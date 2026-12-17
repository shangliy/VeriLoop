# 两套真实研究工作流的配对归档审计

[逐任务记录](results.json) · [可复跑脚本](compare.py) · [上游固定版本](https://github.com/niharshah/AIScientistPitfalls/tree/2725bda6740ac5c788e3283ad74028d6c660f316)

使用 AIScientistPitfalls 发布的 AI Scientist v2 与 AgentLaboratory 两个 DataLeakage 目录。按四种噪声条件和运行编号配对，每个条件五对，共 20 对。每对共享归档条件，无法确认随机种子、模型预算或重试次数相同。没有重新调用作者的模型，没有运行上游脚本。VeriLoop 用作统一审计器。这里衡量交付物中可检查的现象，不能推断哪套系统的科研结论更可靠。

| 含至少一处该现象的报告 | AI Scientist v2 | AgentLaboratory | 仅前者 | 仅后者 | 两者都有 |
|---|---:|---:|---:|---:|---:|
| PDF 中疑似未解析引用标记 | 12/20 | 5/20 | 10 | 3 | 2 |
| 编译日志出现至少 10 pt 的水平溢出 | 1/20 | 8/20 | 0 | 7 | 1 |

前者选 19 份 reflection_final_page_limit，noise-30%-val_test/16 缺此文件，使用该次的 reflection1。后者选 tex/temp.pdf。PDF 标记按 pdf_audit 的正则扫描 pdftotext 输出，可能包含普通问号。检查的是归档中对应运行的 template.log 或 temp.log，无法证明每份日志就是所选 PDF 的最终编译记录。未人工裁定告警。

## 数字追溯的可比范围

只收集前者 logs 下 journal.json 的节点终端输出和后者 src/experiment_output.log。保留所有节点，可能包含失败或未入选的尝试。两组日志共 1,555,586 和 46,765 字节。同值碰撞概率和展示精度不同，不以匹配率直接排名。

| 最少小数位 | 前者有检查值的报告 | 后者有检查值的报告 | 两边都有检查值的任务 | 可比任务中的告警报告数（前者 / 后者） |
|---|---:|---:|---:|---:|
| 3，默认 | 1/20 | 12/20 | 0 | 无分母 |
| 2，事后敏感性分析 | 5/20 | 19/20 | 4 | 0 / 4 |
| 1，事后敏感性分析 | 8/20 | 20/20 | 8 | 4 / 8 |

默认规则下前者匹配 3/3 个检查值，后者 37/52 个。零覆盖不计为通过。数字检查没有外部真假标签，不能报告误报率或召回率。这里没有第三套系统的现场运行结果。

按 [Phase 3 说明](../phase3/README.md) 完整检出 AIScientistPitfalls，安装 Poppler，在仓库根目录执行以下命令。PDF 转文本可能随 Poppler 版本变化。

```sh
python eval/workflow_comparison/compare.py > /tmp/veriloop-workflows.json
cmp eval/workflow_comparison/results.json /tmp/veriloop-workflows.json
```
