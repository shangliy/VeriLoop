# VeriLoop 写作技能与检查入口

## 写作时先选任务

| 要解决的问题 | 仓库技能 | 本轮使用情况 |
|---|---|---|
| 论文为何值得读，怎样定位前人工作 | [novelty-check](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/novelty-check/SKILL.md)、[research-lit](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/research-lit/SKILL.md)、[kill-argument](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/kill-argument/SKILL.md) | 手动查阅相关论文，未执行这三套完整流程 |
| 全文立论、逐段安排、反向大纲 | [paper-writing-fusion](../skills/paper-writing-fusion/SKILL.md) | 采用论证矩阵、反向大纲、G10 和版面检查，未执行外部多模型评审 |
| 标题、摘要、引言、方法、实验与图表的最佳论文写法 | [bestpaper-writing](../skills/bestpaper-writing/SKILL.md) | 按动机、已有发现、具体差异、证据重写并运行专项检查 |
| 端到端写作、大纲、分节起草 | [paper-writing](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/paper-writing/SKILL.md)、[paper-plan](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/paper-plan/SKILL.md)、[paper-write](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/paper-write/SKILL.md) | 可用，本轮没有启动完整流水线 |
| 去 AI 腔、风格卡、锁定事实 | [venue-polish](../skills/venue-polish/SKILL.md)、[G10](../veriloop_write/gates/g10_prose_and_tex.py) | 跑了 G10。完整 venue-polish 需要事实清单和风格卡 |
| 系统论文段落结构 | [writing-systems-papers](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/writing-systems-papers/SKILL.md) | 本文为检索评测，未套用系统论文模板 |
| 从结果写主张，检查引用与主张 | [result-to-claim](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/result-to-claim/SKILL.md)、[paper-claim-audit](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/paper-claim-audit/SKILL.md)、[citation-audit](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/citation-audit/SKILL.md)、[citation-crosscheck](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/citation-crosscheck/SKILL.md) | 人工核对新增文献和论点，未执行独立盲审 |
| 架构图、数据图与编译 | [figure-spec](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/figure-spec/SKILL.md)、[paper-figure](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/paper-figure/SKILL.md)、[paper-compile](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/paper-compile/SKILL.md) | 生成可编辑框架图，检查数据图、字体、版面和编译 |
| 按读者顺序检查全文 | [PaperDraw 读图工作流](PAPERDRAW.md#read-the-paper-through-its-figures) | 运行摘要、图表与结论串读。借鉴 ZLab 两份指南 |

## 本机单独安装的技能

- 本机的 `~/.claude/skills/ai-tone-edit/SKILL.md` 专门做中英文去 AI 腔。检查套话、机械节奏、虚饰、格式和读者错位。默认先报告，确认后才替换。依据其 references/sources.md，借鉴了 humanizer、humanizer-zh、unslop 和 lieflat-less-ai-tone。它们是方法来源，不能据此认定四套都独立安装了。
- 本机的 `~/.claude/skills/paper/SKILL.md` 指向 PaperSkill，提供从研究想法到论文的分阶段流程。本轮没有执行该流水线。
- 上述两项不随此仓库分发。没有作者样文时，措辞检查无法判断作者个人语气。

## 审阅这篇论文

在仓库根目录运行以下命令。Best Paper 的专项检查按文件判定章节，应分别传入摘要和引言。传入整篇 main.tex 会把全文当成一段摘要。

~~~sh
study=studies/evidence-distance
scratch=$(mktemp -d)
sed -n '/^\\begin{abstract}/,/^\\end{abstract}/p' "$study/main.tex" > "$scratch/abstract.tex"
sed -n '/^\\section{Introduction}/,/^\\clearpage/p' "$study/main.tex" > "$scratch/intro.tex"
python veriloop lint-paper --draft "$scratch/abstract.tex" "$scratch/intro.tex" --tex "$study/main.tex" --layout one
python veriloop reverse-outline "$study/main.tex" --strict
python veriloop_write/gates/g10_prose_and_tex.py --tex "$study/main.tex" --strict-anti-defensive
python veriloop paperdraw review "$study/main.tex" --out "$scratch/reader"
~~~

本稿摘要与引言专项检查有 6 项统计提示，集中在数字数量、短句比例与平均句长。保留了两组原始比分，让读者可以在摘要中直接判断排名是否反转。各项工具都不能判定研究新颖性。
