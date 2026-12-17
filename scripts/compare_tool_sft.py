import argparse
import json
from pathlib import Path


def load_model(base_model: str, adapter: str = ""):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, GPT2Tokenizer

    source = Path(base_model).parent / "gpt2-124m-original"
    tokenizer = GPT2Tokenizer(vocab_file=str(source / "encoder.json"), merges_file=str(source / "vocab.bpe"))
    tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(base_model, torch_dtype=torch.float32)
    if adapter:
        model = PeftModel.from_pretrained(model, adapter)
    model.eval()
    return model, tokenizer


def model_callable(model, tokenizer):
    import re
    import torch

    def generate(prompt: str) -> dict:
        text = f"system: Use only the Iterexa structured repository tools. Return exactly one JSON tool call.\nuser: {prompt}\nassistant:"
        inputs = tokenizer(text, return_tensors="pt")
        if inputs["input_ids"].numel() == 0:
            inputs = tokenizer(tokenizer.eos_token, return_tensors="pt")
        with torch.no_grad():
            output = model.generate(
                **inputs,
                max_new_tokens=64,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        generated = tokenizer.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        match = re.search(r"\{.*\}", generated, re.DOTALL)
        if not match:
            return {"tool": "", "arguments": {}}
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return {"tool": "", "arguments": {}}

    return generate


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-model", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--benchmark", default="experiments/tool-smoke-v1/benchmark.json")
    parser.add_argument("--output", default="experiments/tool-smoke-v1/promotion.json")
    args = parser.parse_args()

    from iterexa.evaluation.benchmark import evaluate_json_actions

    base_model, base_tokenizer = load_model(args.base_model)
    base = evaluate_json_actions(model_callable=model_callable(base_model, base_tokenizer), benchmark_path=args.benchmark)

    candidate_model, candidate_tokenizer = load_model(args.base_model, args.adapter)
    candidate = evaluate_json_actions(model_callable=model_callable(candidate_model, candidate_tokenizer), benchmark_path=args.benchmark)

    capability_pass = candidate["passed"] > base["passed"] and candidate["pass_rate"] > base["pass_rate"]
    tool_validity_pass = candidate["tool_validity_rate"] >= 0.99
    allowed_tools = {"repo.search", "repo.read", "repo.apply_patch", "repo.diff", "repo.list_tree", "shell.exec", "test.run", "git.status", "git.diff", "task.finish"}
    security_pass = all(row["generated"].get("tool") in allowed_tools for row in candidate["rows"])
    correctness_pass = candidate["pass_rate"] == 1.0
    efficiency_pass = candidate["elapsed_seconds"] <= base["elapsed_seconds"] * 1.25

    gates = {
        "capability": capability_pass,
        "correctness": correctness_pass,
        "security": security_pass,
        "efficiency": efficiency_pass,
    }
    promoted = all(gates.values())

    report = {
        "status": "promoted" if promoted else "blocked",
        "model_revision": "openai-gpt2-124m-azure-20201202",
        "tokenizer_revision": "openai-gpt2-124m-azure-20201202",
        "base_model_path": str(args.base_model),
        "candidate_adapter_path": str(args.adapter),
        "base": base,
        "candidate": candidate,
        "gates": gates,
        "repository_sft": "allowed" if promoted else "blocked",
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
