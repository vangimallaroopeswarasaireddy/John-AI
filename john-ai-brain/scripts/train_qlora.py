"""Offline NF4 QLoRA fine-tuning script for JOHN AI Brain 2.0 (6 GB VRAM profile).

Usage:
    # Validate dataset & config without starting GPU training:
    python scripts/train_qlora.py --dataset ./data/te_en.jsonl --dry-run

    # Run real training (requires torch, transformers, peft, trl, bitsandbytes, datasets):
    python scripts/train_qlora.py --dataset ./data/te_en.jsonl --base-model Qwen/Qwen3-4B
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def validate_jsonl_dataset(path: Path) -> int:
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")
    count = 0
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        raw = line.strip()
        if not raw:
            continue
        obj = json.loads(raw)
        msgs = obj.get("messages")
        if not isinstance(msgs, list) or len(msgs) < 2:
            raise ValueError(f"Line {idx}: expected 'messages' list with at least user and assistant turns.")
        count += 1
    if count == 0:
        raise ValueError("Dataset contains 0 valid training samples.")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline QLoRA trainer for JOHN AI Brain 2.0")
    parser.add_argument("--dataset", required=True, help="Path to approved JSONL dataset exported from Brain 2.0")
    parser.add_argument("--base-model", default="Qwen/Qwen3-4B", help="Base open-weight model identifier")
    parser.add_argument("--output-dir", default="./models/adapters/john-te-en-qlora", help="LoRA adapter output dir")
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true", help="Validate dataset & print config without training")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    sample_count = validate_jsonl_dataset(dataset_path)
    config = {
        "base_model": args.base_model,
        "dataset_path": str(dataset_path),
        "sample_count": sample_count,
        "output_dir": args.output_dir,
        "quantization": {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_use_double_quant": True},
        "lora": {"r": 16, "lora_alpha": 32, "lora_dropout": 0.05},
        "epochs": args.epochs,
        "max_seq_length": 1024,
        "dry_run": args.dry_run,
    }
    print(json.dumps(config, indent=2, ensure_ascii=False))

    if args.dry_run:
        print("Dry-run validation succeeded. No model weights were modified.")
        return 0

    try:
        import torch  # type: ignore[import-not-found]
        from datasets import load_dataset  # type: ignore[import-not-found]
        from peft import LoraConfig  # type: ignore[import-not-found]
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, TrainingArguments  # type: ignore[import-not-found]
        from trl import SFTTrainer  # type: ignore[import-not-found]
    except ImportError as exc:
        print(
            f"Missing GPU training dependencies ({exc}). "
            "Install: pip install torch transformers peft trl bitsandbytes datasets",
            file=sys.stderr,
        )
        return 2

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=bnb_config,
        device_map="auto",
    )
    dataset = load_dataset("json", data_files=str(dataset_path), split="train")
    lora_config = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        task_type="CAUSAL_LM",
    )
    train_args = TrainingArguments(
        output_dir=args.output_dir,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        num_train_epochs=args.epochs,
        bf16=True,
        logging_steps=5,
        save_strategy="epoch",
    )
    trainer = SFTTrainer(
        model=model,
        args=train_args,
        train_dataset=dataset,
        peft_config=lora_config,
        tokenizer=tokenizer,
    )
    trainer.train()
    trainer.save_model(args.output_dir)
    print(f"Adapter saved to {args.output_dir}. Register & approve via /api/v1/training/models before deploying.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
