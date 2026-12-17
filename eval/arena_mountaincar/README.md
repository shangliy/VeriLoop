# MountainCar checkpoint compatibility

[Hosted run 50136017694](https://github.com/shangliy/VeriLoop/actions/runs/50136017694) at e8e8c19 trained the upstream PPO starter twice. [Receipt](receipt.json) includes the input revision, training means, selected configuration hash and the five checkpoint hashes. The official evaluator returned Reward Mean −11.1787 and Reward Std 1.3862. The training rule selected width 32 before scoring.

This checks the same artifact validator used by VeriLoop and the official isolated Arena scorer. It used the scorer image for training. No agent selected experiments, no framework trace was fabricated, and no leaderboard entry was submitted. An end-to-end run with the Arena adapter and a research agent remains separate.

Use Linux, Docker and a fresh output directory. The pinned Arena revision is 904f58b093a744f79be52980e19ac3c00067d13d. The [workflow](../../.github/workflows/mountaincar.yml) includes the dataset preparation command.

```sh
python eval/arena_mountaincar/replay.py --arena /path/to/arena --data /path/to/mountaincar_continuous --output ./new-trial
```
