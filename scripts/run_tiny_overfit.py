import json
import random
from pathlib import Path

import torch
from peft import LoraConfig, TaskType, get_peft_model
from transformers import GPT2LMHeadModel, GPT2Tokenizer


IGNORE_INDEX = -100


def encode_record(tokenizer, record, max_length=128):
    prompt_parts = []
    assistant = ""
    for message in record["messages"]:
        if message["role"] == "assistant":
            assistant = message["content"]
            break
        prompt_parts.append((message["role"], message["content"]))

    prompt = "".join(role + ": " + content + chr(10) for role, content in prompt_parts)
    prompt += "assistant: "
    prompt_ids = tokenizer(prompt, add_special_tokens=False, truncation=False)["input_ids"]
    full_ids = tokenizer(prompt + assistant, add_special_tokens=False, truncation=True, max_length=max_length)["input_ids"]
    if not full_ids:
        raise ValueError("empty tokenized record")
    if len(prompt_ids) > len(full_ids):
        raise ValueError("assistant prefix exceeds tokenized sequence")

    labels = [IGNORE_INDEX] * len(prompt_ids) + full_ids[len(prompt_ids):]
    supervised = sum(label != IGNORE_INDEX for label in labels)
    if supervised == 0:
        raise ValueError("record has zero assistant-supervised tokens")
    return full_ids, [1] * len(full_ids), labels


def collate(tokenizer, rows):
    width = max(len(row[0]) for row in rows)
    input_ids = []
    attention = []
    labels = []
    supervised = 0
    for ids, mask, label in rows:
        padding = width - len(ids)
        input_ids.append(ids + [tokenizer.eos_token_id] * padding)
        attention.append(mask + [0] * padding)
        labels.append(label + [IGNORE_INDEX] * padding)
        supervised += sum(value != IGNORE_INDEX for value in label)
    if supervised == 0:
        raise RuntimeError("batch has zero supervised tokens")
    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "attention_mask": torch.tensor(attention, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
    }, supervised


def evaluate(model, tokenizer, rows):
    model.eval()
    losses = []
    for row in rows:
        batch, _ = collate(tokenizer, [row])
        with torch.no_grad():
            losses.append(float(model(**batch).loss.detach().cpu().item()))
    return sum(losses) / len(losses)


def main():
    random.seed(42)
    torch.manual_seed(42)

    base_model = Path(r"C:\Data\models\gpt2-124m-pytorch")
    original = base_model.parent / "gpt2-124m-original"
    dataset = Path(r"C:\Data\Iterexa\datasets\tool-smoke-v1-verified.jsonl")

    tokenizer = GPT2Tokenizer(
        vocab_file=str(original / "encoder.json"),
        merges_file=str(original / "vocab.bpe"),
    )
    tokenizer.pad_token = tokenizer.eos_token

    model = GPT2LMHeadModel.from_pretrained(str(base_model), torch_dtype=torch.float32)
    model = get_peft_model(model, LoraConfig(task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05, target_modules=["c_attn", "c_proj", "c_fc"]))

    records = [json.loads(line) for line in dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = []
    for record in records:
        rows.append(encode_record(tokenizer, record))
    for record in records[:3]:
        rows.append(encode_record(tokenizer, record))

    if len(rows) < 8:
        while len(rows) < 8:
            rows.append(encode_record(tokenizer, records[len(rows) % len(records)]))

    optimizer = torch.optim.AdamW([parameter for parameter in model.parameters() if parameter.requires_grad], lr=0.001)
    initial_loss = evaluate(model, tokenizer, rows)

    for step in range(40):
        row = rows[step % len(rows)]
        batch, supervised = collate(tokenizer, [row])
        if supervised == 0:
            raise RuntimeError("tiny overfit batch has zero supervised tokens")
        optimizer.zero_grad(set_to_none=True)
        loss = model(**batch).loss
        if not torch.isfinite(loss):
            raise RuntimeError("tiny overfit loss is not finite")
        loss.backward()
        gradients = [parameter.grad.norm().item() for parameter in model.parameters() if parameter.requires_grad and parameter.grad is not None]
        if not gradients or not all(abs(norm) == abs(norm) for norm in gradients):
            raise RuntimeError("LoRA gradients missing or nonfinite")
        optimizer.step()

    final_loss = evaluate(model, tokenizer, rows)
    reduction = (initial_loss - final_loss) / initial_loss if initial_loss else 0.0
    trainable = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
    total = sum(parameter.numel() for parameter in model.parameters())
    report = {
        "status": "passed" if reduction >= 0.20 else "failed",
        "initial_loss": initial_loss,
        "final_loss": final_loss,
        "reduction_ratio": reduction,
        "target_reduction_ratio": 0.20,
        "steps": 40,
        "examples": len(rows),
        "trainable_parameters": trainable,
        "total_parameters": total,
        "supervised_tokens": sum(sum(label != IGNORE_INDEX for label in row[2]) for row in rows),
    }
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
