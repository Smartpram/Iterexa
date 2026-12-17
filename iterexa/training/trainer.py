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
    python_executable: str = ""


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
            '''import json
import sys
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, TaskType, get_peft_model
from transformers import GPT2LMHeadModel, GPT2Tokenizer, Trainer, TrainingArguments

base_model = sys.argv[1]
dataset_path = sys.argv[2]
output_dir = sys.argv[3]
seed = int(sys.argv[4])
max_steps = int(sys.argv[5])
learning_rate = float(sys.argv[6])

IGNORE_INDEX = -100
torch.manual_seed(seed)
source_dir = str(Path(base_model).parent / "gpt2-124m-original")
separator = chr(92)
tokenizer = GPT2Tokenizer(
    vocab_file=source_dir + separator + "encoder.json",
    merges_file=source_dir + separator + "vocab.bpe",
)
tokenizer.pad_token = tokenizer.eos_token
model = GPT2LMHeadModel.from_pretrained(base_model, torch_dtype=torch.float32)
model = get_peft_model(
    model,
    LoraConfig(task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05, target_modules=["c_attn", "c_proj", "c_fc"]),
)

raw = load_dataset("json", data_files=dataset_path, split="train")


def format_record(record):
    prompt_messages = []
    assistant_text = ""
    for message in record["messages"]:
        role = message["role"]
        content = message["content"]
        if role == "assistant":
            assistant_text = content
            break
        prompt_messages.append((role, content))

    prompt = "".join(role + ": " + content + chr(10) for role, content in prompt_messages)
    prompt += "assistant: "
    full = prompt + assistant_text
    prompt_ids = tokenizer(prompt, add_special_tokens=False, truncation=False)["input_ids"]
    full_ids = tokenizer(full, add_special_tokens=False, truncation=True, max_length=512)["input_ids"]
    if len(full_ids) == 0:
        raise ValueError("tokenized record is empty")
    if len(prompt_ids) > len(full_ids):
        raise ValueError("assistant prompt prefix was truncated or is not a tokenizer prefix")
    labels = [IGNORE_INDEX] * len(prompt_ids) + full_ids[len(prompt_ids):]
    supervised_count = sum(label != IGNORE_INDEX for label in labels)
    if supervised_count == 0:
        raise ValueError("training record has no supervised assistant tokens")
    attention_mask = [1] * len(full_ids)
    return {"input_ids": full_ids, "attention_mask": attention_mask, "labels": labels, "supervised_tokens": supervised_count}


encoded = raw.map(format_record, remove_columns=raw.column_names)
supervised_total = sum(int(row["supervised_tokens"]) for row in encoded)
if supervised_total == 0:
    raise RuntimeError("dataset has zero supervised tokens")


class CausalLMCollator:
    def __init__(self, pad_id):
        self.pad_id = pad_id

    def __call__(self, features):
        input_ids = [feature["input_ids"] for feature in features]
        labels = [feature["labels"] for feature in features]
        attention = [feature["attention_mask"] for feature in features]
        width = max(len(ids) for ids in input_ids)
        padded_ids = []
        padded_labels = []
        padded_attention = []
        supervised = 0
        for ids, label, mask in zip(input_ids, labels, attention):
            padding = width - len(ids)
            padded_ids.append(ids + [self.pad_id] * padding)
            padded_labels.append(label + [IGNORE_INDEX] * padding)
            padded_attention.append(mask + [0] * padding)
            supervised += sum(value != IGNORE_INDEX for value in label)
        if supervised == 0:
            raise RuntimeError("training batch has zero supervised tokens")
        return {
            "input_ids": torch.tensor(padded_ids, dtype=torch.long),
            "attention_mask": torch.tensor(padded_attention, dtype=torch.long),
            "labels": torch.tensor(padded_labels, dtype=torch.long),
        }


collator = CausalLMCollator(tokenizer.eos_token_id)

batch = collator([encoded[index] for index in range(min(2, len(encoded)))])
model.eval()
with torch.no_grad():
    initial_loss = float(model(**batch).loss.detach().cpu().item())

model.train()
optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=learning_rate)
optimizer.zero_grad(set_to_none=True)
batch = collator([encoded[index] for index in range(min(2, len(encoded)))])
loss = model(**batch).loss
loss.backward()
trainable_grads = [(name, float(param.grad.norm().item())) for name, param in model.named_parameters() if param.requires_grad and param.grad is not None]
finite_grad = all(abs(norm) == abs(norm) for _, norm in trainable_grads)
if not trainable_grads or not finite_grad:
    raise RuntimeError("LoRA gradients are missing or nonfinite")
parameter_delta_before = {name: param.detach().clone() for name, param in model.named_parameters() if param.requires_grad}
optimizer.step()
parameter_updates = sum(1 for name, param in model.named_parameters() if param.requires_grad and not torch.equal(param.detach(), parameter_delta_before[name]))
if parameter_updates == 0:
    raise RuntimeError("optimizer did not update any trainable LoRA parameter")

args = TrainingArguments(
    output_dir=output_dir,
    num_train_epochs=1,
    max_steps=max_steps,
    per_device_train_batch_size=1,
    gradient_accumulation_steps=1,
    learning_rate=learning_rate,
    logging_steps=1,
    save_steps=max_steps,
    save_total_limit=1,
    fp16=False,
    bf16=False,
    report_to="none",
    seed=seed,
    use_cpu=True,
)
trainer = Trainer(model=model, args=args, train_dataset=encoded.remove_columns(["supervised_tokens"]), data_collator=collator)
trainer.train()

model.eval()
final_losses = []
for index in range(len(encoded)):
    batch = collator([encoded[index]])
    with torch.no_grad():
        value = float(model(**batch).loss.detach().cpu().item())
    if value != value:
        raise RuntimeError("NaN final evaluation loss")
    final_losses.append(value)
final_loss = sum(final_losses) / len(final_losses)

if initial_loss != initial_loss or final_loss != final_loss:
    raise RuntimeError("training loss is NaN")
trainer.model.save_pretrained(output_dir)
tokenizer.save_pretrained(output_dir)
print(json.dumps({
    "status": "completed",
    "initial_loss": initial_loss,
    "final_loss": final_loss,
    "supervised_tokens": supervised_total,
    "gradient_count": len(trainable_grads),
    "updated_parameters": parameter_updates,
    "train_loss": trainer.state.log_history[-1].get("loss") if trainer.state.log_history else None,
}))
''',
            encoding="utf-8",
        )

        training_python = self.config.python_executable
        if not training_python:
            sft_env = Path(r"C:\Data\gpt2-sft-env\Scripts\python.exe")
            legacy_env = Path(r"C:\Data\gpt2-convert-env\Scripts\python.exe")
            training_python = str(sft_env) if sft_env.exists() else str(legacy_env) if legacy_env.exists() else str(Path(__import__("sys").executable))

        result = subprocess.run(
            [
                training_python,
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

        diagnostics = None
        for line in reversed(result.stdout.splitlines()):
            try:
                candidate = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict) and "status" in candidate:
                diagnostics = candidate
                break

        report = {
            "status": "completed" if result.returncode == 0 else "failed",
            "return_code": result.returncode,
            "stdout": result.stdout[-10000:],
            "stderr": result.stderr[-10000:],
            "config": asdict(self.config),
        }
        if diagnostics:
            report["diagnostics"] = diagnostics

        (output / "training_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
