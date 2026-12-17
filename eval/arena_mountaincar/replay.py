"""Offline compatibility test using only hash-checked Arena starter code."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

REV = "904f58b093a744f79be52980e19ac3c00067d13d"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("arena", "data", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    arena, data, out = (p.resolve() for p in (args.arena, args.data, args.output))
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=arena).decode().strip() != REV:
        raise ValueError("wrong Arena revision")
    for name in ("prepare_public_topic_data.py", "run_mountaincar_continuous_score.py",
                 "mountaincar_continuous.Dockerfile"):
        expected = subprocess.check_output(["git", "show", REV + ":scoring/" + name], cwd=arena)
        if (arena / "scoring" / name).read_bytes() != expected:
            raise ValueError("modified Arena file " + name)
    sys.path.insert(0, str(arena / "scoring"))
    import run_mountaincar_continuous_score as scorer
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.arena_agent import mountaincar_artifact_errors
    starter = {}
    for name, digest in scorer.MOUNTAINCAR_FILES.items():
        contents = (data / name).read_bytes()
        if hashlib.sha256(contents).hexdigest() != digest:
            raise ValueError("wrong starter digest " + name)
        if name.startswith("src/"):
            starter[name] = contents
    out.mkdir(parents=True, exist_ok=False)
    plan = dict(arena=REV, scope="checkpoint compatibility only", widths=[32, 64],
                hypothesis="Width affects short-run PPO returns.",
                selection="highest final mean training rollout reward, ties prefer 32",
                num_train_steps=262144, evaluate_every_epochs=512, seed=42)
    idea = out / "plan.json"
    idea.write_text(json.dumps(plan, indent=2) + "\n")
    idea.chmod(0o444)
    image = scorer.evaluator_image()
    cpus = ",".join(map(str, sorted(os.sched_getaffinity(0))[:2]))
    results = {}
    for width in plan["widths"]:
        work = out / str(width)
        (work / "src").mkdir(parents=True)
        for name, contents in starter.items():
            (work / name).write_bytes(contents)
        config = starter["src/config.yaml"].decode()
        for key, value in (("num_train_steps: 20000000", "num_train_steps: 262144"),
                           ("evaluate_every_epochs: 1000", "evaluate_every_epochs: 512"),
                           ("num_hidden_units: 256", f"num_hidden_units: {width}")):
            if config.count(key) != 1:
                raise ValueError(key)
            config = config.replace(key, value)
        (work / "config.yaml").write_text(config)
        cmd = ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only",
               "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=512",
               "--cpuset-cpus", cpus, "--memory=8g", "--user", f"{os.getuid()}:{os.getgid()}",
               "--tmpfs", "/tmp:rw,nosuid,nodev,size=512m", "-e", "HOME=/tmp",
               "-e", "JAX_PLATFORMS=cpu", "-e", "OPENBLAS_NUM_THREADS=1",
               "--mount", f"type=bind,source={work},target=/workspace", "-w", "/workspace",
               image, "python", "-B", "src/train.py", "--config_fname", "config.yaml"]
        log = out / f"{width}.log"
        with log.open("wb") as stream:
            subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=1800)
        score = float(log.read_text().split("average reward:")[-1].strip())
        if not math.isfinite(score):
            raise ValueError("non-finite reward")
        errors = mountaincar_artifact_errors(work)
        if errors:
            raise ValueError(errors)
        scorer.checkpoint_inventory(work)
        results[width] = score
    best = max(results, key=results.get)
    workspace = out / str(best)
    report = dict(plan=plan, training_means=results, selected_width=best, image=image,
                  config_sha256=scorer.sha256_file(workspace / "config.yaml"))
    (out / "selection.json").write_text(json.dumps(report, indent=2) + "\n")
    subprocess.run([sys.executable, scorer.__file__, "--workspace", workspace,
                    "--dataset-root", data, "--output-score", out / "score.json"],
                   env={**os.environ, "TMPDIR": str(out)}, check=True)
    report["evaluation"] = json.loads((out / "score.json").read_text())
    if report["evaluation"]["checkpoint_inventory"] != scorer.checkpoint_inventory(workspace):
        raise ValueError("checkpoint inventory drift")
    (out / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
