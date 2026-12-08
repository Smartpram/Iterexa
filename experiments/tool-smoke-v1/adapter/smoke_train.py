import json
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
