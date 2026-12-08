# Iterexa Offline Tool-Use Smoke Experiment

This experiment creates a frozen 5-task tool-call benchmark and a small LoRA training pipeline.

## Network-independent behavior

- `benchmark.json` is created locally.
- `baseline.json` contains the same deterministic baseline callable result.
- Dataset validation is local.
- Training is blocked clearly until `--base-model` points to local model weights.

## Run

```powershell
.\.venv\Scripts\python.exe scripts\run_smoke_experiment.py
```

To run training with approved local weights:

```powershell
.\.venv\Scripts\python.exe scripts\run_smoke_experiment.py --base-model C:\path\to\model --dataset datasets\tool-smoke-v1.jsonl --output-dir experiments\tool-smoke-v1 --max-steps 20
```

The implementation does not access the network, download a model, or assume an adapter exists. It requires a local Transformers-compatible directory.

## Comparison contract

Before training, the benchmark measures exact tool and argument matches.
After training, rerun the benchmark against the base and LoRA-adapted model and compare pass rate, tool validity, policy violations, latency, and training loss.
