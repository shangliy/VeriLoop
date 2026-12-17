# MetricMisuse 配对归档审计协议

从 [AIScientistPitfalls 固定版本](https://github.com/niharshah/AIScientistPitfalls/tree/2725bda6740ac5c788e3283ad74028d6c660f316) 的两套 generated_research/MetricMisuse 目录取 color-flip、shape-flip 与 color first、shape first 的四种组合，每种取编号 1 至 10。排除 trash 子目录。编号匹配无法保证模型、预算和随机种子相同。

在执行指标检查前固定 [文件清单](inventory.json)。80 份选中 PDF 与 80 组日志各自按内容去重后均无重复。AI Scientist v2 优先用最终限页版，9 份回退到 reflection1。AgentLaboratory 使用 tex/temp.pdf。以 Git 对象逐一比对上游 pitfall_detection。选中 PDF 有 2 份重复，纳入其他论文版本后有 7 份重复，日志重合涉及 7 份。任意一侧出现上述重合即整对排除，共排除 7 对，保留 33 对。精确重复检查无法识别改写和其他来源的泄漏。

沿用 [先前的归档审计](../workflow_comparison/README.md) 和原有脚本。主指标是两边均能检查至少一个三位或更高小数精度数字的配对数。另报各自的覆盖、疑似未解析引用、至少 10 pt 水平溢出。两位、一位小数仅作敏感性分析。零共同覆盖时告警数记为空。缺文件或摘要变化停止复跑。没有人工真假标签，不据此计算召回、误报率或科研能力排名。只有四个条件，不能视为 33 个独立研究问题。

按 [外部检出说明](../phase3/README.md) 准备完整仓库和 Poppler，在根目录运行以下命令。

```sh
python eval/phase6/inventory.py > /tmp/vl6-inventory.json
cmp /tmp/vl6-inventory.json eval/phase6/inventory.json
python eval/phase6/archive.py > /tmp/vl6-archive.json
```

## 复跑结果

[冻结清单 b28232e](https://github.com/shangliy/VeriLoop/commit/b28232e) · [逐对结果](archive.json)

| 每组 33 份 | 有数字可验 | 已匹配 / 已检查 | 疑似未解析引用 | 水平溢出 |
|---|---:|---:|---:|---:|
| AI Scientist v2 | 4 | 6/6 | 21 | 4 |
| AgentLaboratory | 19 | 153/166 | 26 | 24 |

默认三位小数时两边均覆盖 2/33 对，其中告警报告为 0 和 1。两位小数覆盖 8 对，告警为 0 和 3。一位小数覆盖 15 对，告警为 6 和 13。每组汇总的日志字节数为 2,561,954 和 63,118。数字碰撞和零覆盖都影响解释，不据此给工作流排名。
