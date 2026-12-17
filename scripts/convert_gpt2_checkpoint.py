import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert the public GPT-2 124M TensorFlow checkpoint to Transformers PyTorch")
    parser.add_argument("--source-dir", default=r"C:\Data\models\gpt2-124m-original")
    parser.add_argument("--output-dir", default=r"C:\Data\models\gpt2-124m-pytorch")
    args = parser.parse_args()

    source = Path(args.source_dir)
    output = Path(args.output_dir)
    required = ("checkpoint", "encoder.json", "hparams.json", "model.ckpt.data-00000-of-00001", "model.ckpt.index", "model.ckpt.meta", "vocab.bpe")
    missing = [name for name in required if not (source / name).exists()]
    if missing:
        raise FileNotFoundError("Missing GPT-2 checkpoint assets: " + ", ".join(missing))

    import tensorflow as tf
    from transformers import GPT2Config, GPT2LMHeadModel, GPT2Tokenizer

    hparams = json.loads((source / "hparams.json").read_text(encoding="utf-8"))
    config = GPT2Config(
        vocab_size=hparams["n_vocab"],
        n_ctx=hparams["n_ctx"],
        n_positions=hparams["n_ctx"],
        n_embd=hparams["n_embd"],
        n_head=hparams["n_head"],
        n_layer=hparams["n_layer"],
    )

    output.mkdir(parents=True, exist_ok=True)
    tokenizer = GPT2Tokenizer(vocab_file=str(source / "encoder.json"), merges_file=str(source / "vocab.bpe"))
    tokenizer.save_pretrained(output)

    model = GPT2LMHeadModel.from_pretrained(
        str(source),
        from_tf=True,
        config=config,
        state_dict=None,
        ignore_mismatched_sizes=False,
    )
    model.save_pretrained(output, safe_serialization=True)

    provenance = {
        "family": "gpt2",
        "checkpoint": str(output),
        "revision": "openai-gpt2-124m-azure-20201202",
        "tokenizer_revision": "openai-gpt2-124m-azure-20201202",
        "license_source": "MIT",
        "accepted_terms_record": "OpenAI GPT-2 model license archived in model repository metadata",
        "source_uri": "https://openaipublic.blob.core.windows.net/gpt-2/models/124M",
    }
    (output / "iterexa_provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

    print(json.dumps({"status": "completed", "output": str(output), "parameters": sum(p.numel() for p in model.parameters())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
