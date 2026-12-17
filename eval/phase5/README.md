# Phase 5 第一步 · 固定分类基线重训

[运行入口](replay.py) · [训练与推理代码](worker.py) · [固定输入](protocol.json) · [运行回执](receipts.json)

从 Phase 3 的 20 个 Sci 01a 和 20 个 SPR BenchmarkIssue 训练集重新拟合首符号多数类模型。两轮本机执行的回执逐字节相同。每轮均重新拟合 40 次、推理 40 次。全部 24,000 行预测所在的 40 份 CSV 摘要均与 Phase 4 的记录相符。比较覆盖 ID、分类结果、12 位排序分数和顺序。Phase 4 保存的是重建基线的输出摘要，无法据此追认任意历史训练命令。

## 运行

按 [Phase 3 复现说明](../phase3/README.md) 准备外部数据。使用 Linux、/usr/bin/python3、/usr/bin/bwrap 和可用的用户及网络命名空间。本版使用本机的 /usr/lib 和 /usr/lib64 布局。选择新的输出路径，已有文件不会被覆盖。

```sh
out=$(mktemp -d)
python eval/phase5/replay.py --output "$out/run1.json"
python eval/phase5/replay.py --output "$out/run2.json"
cmp "$out/run1.json" "$out/run2.json"
python -m pytest -q tests/verifiable/test_phase5.py
```

父进程检查代码和基准记录的 SHA-256，按固定摘要读取训练及测试 CSV。每次拟合与推理分别启动新的 Bubblewrap 进程。子进程断网、清空继承环境，不挂载工作区，仅挂载只读解释器与系统库。拟合只接收首符号和训练标签。推理只接收拟合结果、测试 ID 和首符号，Sci 的 ID 取原始行序号。历史预测不传给子进程。摘要不符、任务缺失、运行超时或隔离不可用时退出码为 2，不切换为普通本地执行。

## 边界

本地 T0。父进程读取测试标签和历史参考，运行用户仍能更改协议和回执。记录了 Python 和 Bubblewrap 可执行文件摘要，没有固定整个操作系统镜像。回执无独立签名。可移植单元测试不执行真实的隔离运行。仅用于此处的可信固定基线，不支持任意工作区代码。训练与测试之间的输入重复仍需参照 [Phase 4 分组结果](../phase4/README.md) 解释。

## 第二步 · 固定运行快照与回执签名

[签名程序](attest.py) · [环境清单](environment.json) · [演示公钥](demo.pub) · [分离签名](demo.signature.json)

本次执行把 CPython 3.12、所需库和 Python 源文件复制成 593 个文件的快照，按相对路径与文件字节摘要计算树哈希。只读挂载这份快照作为子进程根目录。锁另含 Bubblewrap 摘要、此目录下全部 Python 源码树、第一步协议及回执摘要。启动前和完成后核对本机依赖，重训结果须与第一步回执逐项相同。签名覆盖协议版本、信任等级、环境清单和原始回执的 SHA-256。写入后重新读取并验签。

使用安装了 cryptography 的 Python 运行。下列第一条命令可以离线检查签名、回执、代码、协议和本地评测参考文件。第二条另外要求当前机器的工作进程依赖与快照匹配。验签不会重新读取外部 CSV，重训时才核对原始训练集和测试集。

```sh
python eval/phase5/attest.py verify --public eval/phase5/demo.pub --signature eval/phase5/demo.signature.json
python eval/phase5/attest.py verify --public eval/phase5/demo.pub --signature eval/phase5/demo.signature.json --check-runtime
python -m pytest -q tests/verifiable/test_attest.py tests/verifiable/test_phase5.py
```

在匹配本次清单的 Linux x86-64 主机上重新演示，使用新的输出目录。

```sh
out=$(mktemp -d)
python eval/phase5/attest.py run --demo-public "$out/demo.pub" --output "$out/signature.json"
python eval/phase5/attest.py verify --public "$out/demo.pub" --signature "$out/signature.json" --check-runtime
```

首次创建独立评测版本时使用 freeze。已有清单不会被覆盖。其他运行版本需保留各自的代码、清单、回执和签名。run 也接受 --key 指向本地 Ed25519 PEM 私钥，替换 --demo-public 选项。公钥应由验证方通过独立渠道预先确定。不要将私钥提交到仓库。

### 信任与交接

演示公钥随示例分发，只用于复核一致性。签名由同一用户的一次性密钥生成，私钥不落盘。没有单独的签发者、外部时间证明或完整主机镜像。签名不证明科学结论，也不能证明新鲜性。主机内核、父进程环境和依赖仍属于信任假设。环境漂移会阻止复跑，已存签名仍可在原版本上核验。签名流程没有自动接入发布门禁。

参考 [rw-research-passport](https://github.com/ozrwayne/rw-research-skill/blob/main/skills/rw-research-passport/SKILL.md) 的交接思路，将原始材料、摘要登记和回读校验分别记录。对论文结论仍需按 [rw-claim-audit](https://github.com/ozrwayne/rw-research-skill/blob/main/skills/rw-claim-audit/SKILL.md) 的逐条定位思路审查原文。这里没有安装上游技能，也没有导入其代码。
