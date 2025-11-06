import sys
import json
import torch
from datasets import Dataset
from transformers import TrainingArguments, AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from trl import SFTTrainer
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
import logging
import os

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
CONFIG = {
    "base_model": "Qwen/Qwen2.5-3B-Instruct",  # Base model from HuggingFace
    "training_data": "C:\\Users\\user\\PressAgent_app\\backend\\news_qa_training_20251028_225643.json",  # Your generated data
    "output_dir": "./pressbot_lora_output",
    "lora_output": "./pressbot_lora_adapter",
    
    # LoRA hyperparameters
    "lora_r": 16,  # LoRA rank (8-32 recommended)
    "lora_alpha": 32,  # LoRA alpha (usually 2x rank)
    "lora_dropout": 0.05,
    
    # Training hyperparameters
    "batch_size": 1,  # Reduced for CPU training
    "gradient_accumulation_steps": 8,  # Increased to compensate
    "num_epochs": 1,  # Reduced for CPU (can increase if you have time)
    "learning_rate": 2e-4,
    "max_seq_length": 512,  # Reduced for CPU memory
    "warmup_steps": 10,
    
    # Hardware - will be set by check_gpu()
    "use_4bit": False,
    "use_fp16": False,
    "has_gpu": False,
}

def check_gpu():
    """Check if GPU is available and configure settings accordingly"""
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1e9
        logger.info(f"✅ GPU Available: {gpu_name} ({gpu_memory:.1f} GB)")
        CONFIG['use_4bit'] = True
        CONFIG['use_fp16'] = True
        CONFIG['has_gpu'] = True
        CONFIG['batch_size'] = 4
        CONFIG['max_seq_length'] = 2048
        CONFIG['num_epochs'] = 3
        return True
    else:
        logger.warning("⚠️  No GPU detected. Training will be VERY slow on CPU.")
        logger.warning("⚠️  Settings adjusted for CPU: smaller batch size, shorter sequences, 1 epoch")
        logger.warning("⚠️  Expected training time: Several hours to days")
        response = input("Continue anyway? (y/n): ")
        CONFIG['use_4bit'] = False
        CONFIG['use_fp16'] = False
        CONFIG['has_gpu'] = False
        return response.lower() == 'y'

def load_training_data(file_path):
    """Load and format training data"""
    logger.info(f"📂 Loading training data from {file_path}")
    
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    logger.info(f"✅ Loaded {len(data)} training examples")
    
    # Convert to HuggingFace dataset format
    formatted_data = []
    
    for example in data:
        # Create a prompt in chat format
        prompt = f"""### Instruction:
{example['instruction']}

### Context:
{example['context']}

### Question:
{example['input']}

### Answer:
{example['output']}"""
        
        formatted_data.append({"text": prompt})
    
    dataset = Dataset.from_list(formatted_data)
    
    # Train/test split
    dataset = dataset.train_test_split(test_size=0.1, seed=42)
    
    logger.info(f"📊 Train: {len(dataset['train'])} | Test: {len(dataset['test'])} examples")
    
    return dataset

def setup_model_and_tokenizer(config):
    """Load model and tokenizer with LoRA configuration"""
    logger.info(f"🔧 Loading model: {config['base_model']}")
    
    # Load tokenizer
    tokenizer = AutoTokenizer.from_pretrained(
        config['base_model'],
        trust_remote_code=True
    )
    
    # Set padding token
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    
    # Load model based on available hardware
    if config['has_gpu'] and config['use_4bit']:
        # GPU with 4-bit quantization
        logger.info("Loading model with 4-bit quantization for GPU...")
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        
        model = AutoModelForCausalLM.from_pretrained(
            config['base_model'],
            quantization_config=bnb_config,
            device_map="auto",
            trust_remote_code=True,
        )
        model = prepare_model_for_kbit_training(model)
    else:
        # CPU or GPU without quantization
        logger.info("Loading model for CPU (no quantization)...")
        logger.warning("⚠️  This will use full precision and require ~12GB RAM")
        
        model = AutoModelForCausalLM.from_pretrained(
            config['base_model'],
            torch_dtype=torch.float32,  # Full precision for CPU
            device_map=None,  # Don't use device_map on CPU
            trust_remote_code=True,
            low_cpu_mem_usage=True,  # Help with CPU memory
        )
        
        # Move to CPU explicitly
        model = model.to('cpu')
    
    # Configure LoRA
    lora_config = LoraConfig(
        r=config['lora_r'],
        lora_alpha=config['lora_alpha'],
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", 
                       "gate_proj", "up_proj", "down_proj"],
        lora_dropout=config['lora_dropout'],
        bias="none",
        task_type="CAUSAL_LM"
    )
    
    # Apply LoRA
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()
    
    logger.info("✅ Model and LoRA configuration ready")
    
    return model, tokenizer

def train_model(model, tokenizer, dataset, config):
    """Train the model with LoRA"""
    logger.info("🚀 Starting training...")
    logger.info(f"📊 Configuration:")
    logger.info(f"   - Batch size: {config['batch_size']}")
    logger.info(f"   - Gradient accumulation: {config['gradient_accumulation_steps']}")
    logger.info(f"   - Effective batch size: {config['batch_size'] * config['gradient_accumulation_steps']}")
    logger.info(f"   - Epochs: {config['num_epochs']}")
    logger.info(f"   - Max sequence length: {config['max_seq_length']}")
    
    # Training arguments
    training_args = TrainingArguments(
        output_dir=config['output_dir'],
        num_train_epochs=config['num_epochs'],
        per_device_train_batch_size=config['batch_size'],
        per_device_eval_batch_size=config['batch_size'],
        gradient_accumulation_steps=config['gradient_accumulation_steps'],
        learning_rate=config['learning_rate'],
        warmup_steps=config['warmup_steps'],
        logging_steps=10,
        eval_strategy="steps",  # Fixed from evaluation_strategy
        eval_steps=50,
        save_steps=100,
        save_total_limit=3,
        fp16=config['use_fp16'],  # Will be False for CPU
        optim="adamw_torch" if not config['has_gpu'] else "adamw_8bit",  # Use torch optimizer for CPU
        report_to="none",  # Disable wandb/tensorboard
        load_best_model_at_end=True,
        dataloader_num_workers=0,  # Important for Windows
        use_cpu=not config['has_gpu'],  # Explicitly set CPU mode
    )
    
    # Create trainer
    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset['train'],
        eval_dataset=dataset['test'],
        args=training_args,
        max_seq_length=config['max_seq_length'],
        dataset_text_field="text",
    )
    
    # Train!
    logger.info("⏳ Training started... This may take a while on CPU.")
    trainer.train()
    
    logger.info("✅ Training complete!")
    
    return trainer

def save_adapter(model, tokenizer, output_path):
    """Save the LoRA adapter"""
    logger.info(f"💾 Saving LoRA adapter to {output_path}")
    
    os.makedirs(output_path, exist_ok=True)
    model.save_pretrained(output_path)
    tokenizer.save_pretrained(output_path)
    
    logger.info("✅ Adapter saved successfully")
    
    # Show file size
    adapter_files = ["adapter_model.bin", "adapter_model.safetensors"]
    for filename in adapter_files:
        filepath = os.path.join(output_path, filename)
        if os.path.exists(filepath):
            adapter_size = os.path.getsize(filepath) / 1e6
            logger.info(f"📦 {filename}: {adapter_size:.1f} MB")

def test_model(model, tokenizer, config):
    """Test the fine-tuned model with a sample question"""
    logger.info("\n" + "="*70)
    logger.info("🧪 TESTING FINE-TUNED MODEL")
    logger.info("="*70)
    
    test_questions = [
        {
            "context": "[1] Gaza crisis deepens as humanitarian aid struggles to reach civilians\nSource: Al Jazeera",
            "question": "What are the latest news about Gaza?"
        },
        {
            "context": "[1] Elon Musk announces new AI venture with focus on safety\nSource: Reuters",
            "question": "What did Elon Musk announce?"
        }
    ]
    
    for i, test in enumerate(test_questions, 1):
        prompt = f"""### Instruction:
You are PressBot, a professional news assistant. Answer directly with facts and cite sources.

### Context:
{test['context']}

### Question:
{test['question']}

### Answer:
"""
        
        inputs = tokenizer(prompt, return_tensors="pt")
        if config['has_gpu']:
            inputs = inputs.to(model.device)
        
        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=128,  # Reduced for faster testing
                temperature=0.3,
                do_sample=True,
                top_p=0.9,
                pad_token_id=tokenizer.eos_token_id
            )
        
        response = tokenizer.decode(outputs[0], skip_special_tokens=True)
        answer = response.split("### Answer:")[-1].strip()
        
        logger.info(f"\n--- Test {i} ---")
        logger.info(f"Q: {test['question']}")
        logger.info(f"A: {answer}\n")

def main():
    """Main training pipeline"""
    print("="*70)
    print("🤖 PRESSBOT LORA FINE-TUNING")
    print("="*70)
    
    # Check GPU
    if not check_gpu():
        logger.error("❌ Training cancelled")
        return
    
    # Check if training data exists
    if not os.path.exists(CONFIG['training_data']):
        logger.error(f"❌ Training data not found: {CONFIG['training_data']}")
        logger.info("Please generate training data first using generate_synthetic_qa.py")
        return
    
    # Load data
    dataset = load_training_data(CONFIG['training_data'])
    
    # Setup model
    model, tokenizer = setup_model_and_tokenizer(CONFIG)
    
    # Train
    trainer = train_model(model, tokenizer, dataset, CONFIG)
    
    # Save adapter
    save_adapter(model, tokenizer, CONFIG['lora_output'])
    
    # Test
    test_model(model, tokenizer, CONFIG)
    
    print("\n" + "="*70)
    print("✅ TRAINING COMPLETE!")
    print("="*70)
    print(f"\n📁 LoRA adapter saved to: {CONFIG['lora_output']}")
    print(f"\n📚 Next steps:")
    print(f"   1. Convert adapter to GGUF for Ollama")
    print(f"   2. Create Ollama model with the adapter")
    print(f"   3. Update your RAG pipeline to use the new model")
    print(f"\nSee documentation for conversion steps.")

if __name__ == "__main__":
    main()