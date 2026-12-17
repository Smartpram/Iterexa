import json
from pathlib import Path


def main() -> int:
    source = Path(r"C:\Data\models\gpt2-124m-original")
    output = Path(r"C:\Data\models\gpt2-124m-pytorch")
    output.mkdir(parents=True, exist_ok=True)

    from transformers import GPT2Config, GPT2LMHeadModel, GPT2Tokenizer

    hparams = json.loads((source / "hparams.json").read_text(encoding="utf-8"))
    config = GPT2Config(
        vocab_size=hparams["n_vocab"],
        n_ctx=hparams["n_ctx"],
        n_positions=hparams["n_ctx"],
        n_embd=hparams["n_embd"],
        n_head=hparams["n_head"],
        n_layer=hparams["n_layer"],
        architectures=["GPT2LMHeadModel"],
    )
    config.save_pretrained(output)

    tokenizer = GPT2Tokenizer(vocab_file=str(source / "encoder.json"), merges_file=str(source / "vocab.bpe"))
    tokenizer.save_pretrained(output)

    print(json.dumps({"status": "prepared", "output": str(output), "config": str(output / "config.json")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
