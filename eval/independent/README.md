# 独立复跑与签发

[本机复跑记录](local-replay.json) · [复跑程序](../../tools/ci_replay.py) · [手动工作流](../../.github/workflows/attest-replay.yml)

本机运行使用 Linux x86-64、系统 CPython 3.12、cryptography、Bubblewrap 和 [Phase 3 外部数据](../phase3/README.md)。命名空间内 UID/GID 为 65534，进程仅能读取挂载的运行快照。程序核对实际挂载文件树、训练和预测的逐任务摘要。宿主机可执行文件摘要另记，允许 CI 使用与本机不同的系统补丁版本。本机回执没有 GitHub 签名，命名空间 UID 不代表独立宿主用户。

```sh
out=$(mktemp -d)
/usr/bin/python3 tools/ci_replay.py --output "$out/replay.json"
```

## GitHub 托管复跑

[43f02d7 的已验签复跑](https://github.com/shangliy/VeriLoop/actions/runs/50008834463) 使用断网、只读、非特权 Docker 容器执行 40 个任务。其他提交需要分别验签。

工作流仅允许 shangliy/VeriLoop 的 main 手动触发。第一项任务只有读取权限，获取固定版本的两套输入，验证本地演示签名并重新训练。第二项任务使用单独的 GitHub 托管执行器，不检出仓库，也不执行产物，只下载本次 replay.json 并通过 GitHub OIDC 生成来源证明。其验签命令限定了仓库、工作流、main、提交号和托管执行器。此证明的信任根仍包含仓库管理员及受信工作流版本。

签发后，在可信环境独立取得目标提交号和运行编号，并用支持 attestation 的新版 GitHub CLI 核验下载到的文件。

```sh
gh run download "$RUN_ID" -R shangliy/VeriLoop -n replay -D "$out"
gh attestation verify "$out/replay.json" -R shangliy/VeriLoop \
  --signer-workflow shangliy/VeriLoop/.github/workflows/attest-replay.yml \
  --source-ref refs/heads/main --source-digest "$EXPECTED_SHA" --deny-self-hosted-runners
```

使用独立空目录下载。只有远端工作流完成且文件验签通过后，才能声明对应提交已有托管来源证明。参考 [GitHub 官方配置](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations) 与 [验签参数](https://cli.github.com/manual/gh_attestation_verify)。
