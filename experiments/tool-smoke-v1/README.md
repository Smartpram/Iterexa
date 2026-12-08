# Tool-Use Smoke Experiment Result

Status: **blocked**

## Baseline

- Benchmark: `iterexa-tool-smoke-v1`
- Seed: 42
- Tasks: 5
- Passed: 1
- Pass rate: 20%

The baseline used a deterministic stub, not a downloaded model. It is a harness placeholder and must not be interpreted as a real model baseline.

## Dataset

- Validation: passed
- Records: 5
- License/source fields: present

## Training

Training did not run because no local approved model weights are available and corporate network restrictions block model downloads.

## Comparison

Before/after comparison is not meaningful until the same benchmark is run against:

1. The original local model checkpoint.
2. The LoRA adapter trained from that checkpoint.

Once model weights are available, run:

```powershell
.\.venv\Scripts\python.exe scripts\run_smoke_experiment.py --base-model C:\approved\model --dataset datasets\tool-smoke-v1.jsonl --output-dir experiments\tool-smoke-v1 --max-steps 20
```
