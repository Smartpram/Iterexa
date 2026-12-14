import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol


class TrainingProvider(Protocol):
    def run(self) -> dict:
        ...


@dataclass(frozen=True)
class SmokeTrainingConfig:
    base_model: str
    dataset_path: str
    output_dir: str
    seed: int = 42
    max_steps: int = 20
    learning_rate: float = 2e-4


class LocalLoraTrainer:
    """Run a model-local LoRA smoke experiment only when weights are available."""

    def __init__(self, *, config: SmokeTrainingConfig):
        self.config = config

    def run(self) -> dict:
        if not str(self.config.base_model).strip():
            return {"status": "blocked", "reason": "base model path is required"}

        base = Path(self.config.base_model)
        dataset = Path(self.config.dataset_path)
        if not base.exists():
            return {"status": "blocked", "reason": f"base model not found: {base}"}
        if not dataset.exists():
            return {"status": "blocked", "reason": f"dataset not found: {dataset}"}

        try:
            import torch
            import transformers
            import peft
            import accelerate
        except ImportError as exc:
            return {"status": "blocked", "reason": f"training dependency unavailable: {exc}"}

        output = Path(self.config.output_dir)
        output.mkdir(parents=True, exist_ok=True)
        script = output / "smoke_train.py"
        script.write_text(
            """import json
import torch
from datasets import load_dataset
from peft import LoraConfig, TaskType, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments

import sys

base_model = sys.argv[1]
dataset_path = sys.argv[2]
output_dir = sys.argv[3]
seed = int(sys.argv[4])
max_steps = int(sys.argv[5])
learning_rate = float(sys.argv[6])

torch.manual_seed(seed)
tokenizer = AutoTokenizer.from_pretrained(base_model)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token
model = AutoModelForCausalLM.from_pretrained(base_model, torch_dtype=torch.float32)
model = get_peft_model(model, LoraConfig(task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05, target_modules='all-linear'))

dataset = load_dataset('json', data_files=dataset_path, split='train')
def format_record(record):
    text = tokenizer.apply_chat_template(record['messages'], tokenize=False, add_generation_prompt=False)
    encoded = tokenizer(text, truncation=True, max_length=512)
    encoded['labels'] = encoded['input_ids'].copy()
    return encoded
encoded = dataset.map(format_record)

args = TrainingArguments(output_dir=output_dir, num_train_epochs=1, max_steps=max_steps, per_device_train_batch_size=1, gradient_accumulation_steps=1, learning_rate=learning_rate, logging_steps=1, save_steps=max_steps, save_total_limit=1, fp16=False, bf16=False, report_to='none', seed=seed)
trainer = Trainer(model=model, args=args, train_dataset=encoded)
trainer.train()
trainer.model.save_pretrained(output_dir)
tokenizer.save_pretrained(output_dir)
print(json.dumps({'status': 'completed', 'train_loss': trainer.state.log_history[-1].get('loss')}))
""",
            encoding="utf-8",
        )

        result = subprocess.run(
            [
                str(Path(__import__("sys").executable)),
                str(script),
                str(base),
                str(dataset),
                str(output),
                str(self.config.seed),
                str(self.config.max_steps),
                str(self.config.learning_rate),
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        report = {
            "status": "completed" if result.returncode == 0 else "failed",
            "return_code": result.returncode,
            "stdout": result.stdout[-10000:],
            "stderr": result.stderr[-10000:],
            "config": asdict(self.config),
        }
        (output / "training_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
