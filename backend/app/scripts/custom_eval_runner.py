"""
Custom Evaluation Runner
Run RAGAS evaluation with your own test cases
"""

import argparse
import json
import logging
from typing import List, Dict
from app.services.rag_pipeline import RAGPipeline
from app.evaluation.ragas_evaluator import RAGASEvaluator

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("CustomEvalRunner")


def load_test_cases_from_json(filepath: str) -> List[Dict]:
    """
    Load test cases from JSON file
    
    Expected format:
    [
        {
            "question": "What happened to Sarkozy?",
            "ground_truth": "He was sentenced to prison...",
            "category": "politics"
        },
        ...
    ]
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            test_cases = json.load(f)
        logger.info(f"✅ Loaded {len(test_cases)} test cases from {filepath}")
        return test_cases
    except Exception as e:
        logger.error(f"❌ Failed to load test cases: {e}")
        raise


def create_sample_test_file(output_path: str = "sample_test_cases.json"):
    """Create a sample test cases JSON file"""
    sample_cases = [
        {
            "question": "What are the latest news about the Israel-Hamas conflict?",
            "ground_truth": "The Israel-Hamas conflict continues with ongoing military operations, "
                          "humanitarian concerns in Gaza, and international diplomatic efforts for ceasefire.",
            "category": "war"
        },
        {
            "question": "What happened to Nicolas Sarkozy?",
            "ground_truth": "Nicolas Sarkozy was sentenced to prison for criminal conspiracy "
                          "related to illegal campaign financing and corruption charges.",
            "category": "politics"
        },
        {
            "question": "Who won the latest Champions League match?",
            "ground_truth": "The Champions League match results vary by date and participating teams.",
            "category": "sports"
        },
        {
            "question": "What are the latest developments in artificial intelligence?",
            "ground_truth": "Recent AI developments include new language models, AI safety regulations, "
                          "and breakthroughs in machine learning capabilities.",
            "category": "technology"
        },
        {
            "question": "What is the current stock market performance?",
            "ground_truth": "Stock market performance varies by index, with movements influenced by "
                          "economic indicators, corporate earnings, and global events.",
            "category": "finance"
        }
    ]
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(sample_cases, f, indent=2, ensure_ascii=False)
    
    logger.info(f"✅ Sample test cases saved to {output_path}")
    return output_path


def run_evaluation(
    test_cases: List[Dict] = None,
    test_file: str = None,
    output_dir: str = "evaluation_results",
    top_k: int = 5
):
    """
    Run RAGAS evaluation
    
    Args:
        test_cases: List of test case dictionaries
        test_file: Path to JSON file with test cases
        output_dir: Directory to save results
        top_k: Number of sources to retrieve
    """
    # Load test cases if file provided
    if test_file:
        test_cases = load_test_cases_from_json(test_file)
    
    # Use default test cases if none provided
    if test_cases is None:
        logger.info("No test cases provided, using default dataset")
    
    # Initialize RAG pipeline
    logger.info(f"Initializing RAG Pipeline (top_k={top_k})...")
    rag_pipeline = RAGPipeline(top_k=top_k)
    
    # Initialize evaluator
    logger.info("Initializing RAGAS Evaluator...")
    evaluator = RAGASEvaluator(rag_pipeline)
    
    # Run evaluation
    logger.info("Starting evaluation...")
    results = evaluator.evaluate(
        test_cases=test_cases,
        save_results=True,
        output_dir=output_dir
    )
    
    logger.info("\n" + "="*80)
    logger.info("✅ EVALUATION COMPLETE!")
    logger.info("="*80)
    logger.info(f"\nResults saved to: {output_dir}/")
    logger.info(f"Total test cases: {len(results)}")
    
    # Print quick summary
    metric_cols = [col for col in results.columns 
                   if col not in ['question', 'answer', 'contexts', 'ground_truth', 'category']]
    
    logger.info("\n📊 Quick Summary:")
    for metric in metric_cols:
        if metric in results.columns:
            logger.info(f"  {metric:25s}: {results[metric].mean():.4f}")
    
    return results


def interactive_mode():
    """Interactive mode to test individual questions"""
    logger.info("\n" + "="*80)
    logger.info("INTERACTIVE EVALUATION MODE")
    logger.info("="*80)
    logger.info("Test individual questions and see detailed metrics")
    logger.info("Type 'quit' to exit\n")
    
    rag_pipeline = RAGPipeline(top_k=5)
    evaluator = RAGASEvaluator(rag_pipeline)
    
    while True:
        try:
            question = input("\n🔍 Enter your question: ").strip()
            
            if question.lower() in ['quit', 'exit', 'q']:
                logger.info("Exiting interactive mode...")
                break
            
            if not question:
                continue
            
            ground_truth = input("📝 Enter ground truth answer (or press Enter to skip): ").strip()
            
            if not ground_truth:
                ground_truth = "Ground truth not provided"
            
            # Create single test case
            test_case = [{
                "question": question,
                "ground_truth": ground_truth,
                "category": "interactive"
            }]
            
            # Run evaluation
            results = evaluator.evaluate(
                test_cases=test_case,
                save_results=False
            )
            
            # Display results
            logger.info("\n" + "-"*80)
            logger.info("📊 EVALUATION RESULTS:")
            logger.info("-"*80)
            
            metric_cols = [col for col in results.columns 
                          if col not in ['question', 'answer', 'contexts', 'ground_truth', 'category']]
            
            for metric in metric_cols:
                if metric in results.columns:
                    score = results[metric].iloc[0]
                    logger.info(f"  {metric:25s}: {score:.4f}")
            
            logger.info("\n💡 Generated Answer:")
            logger.info(results['answer'].iloc[0][:500] + "...")
            
        except KeyboardInterrupt:
            logger.info("\nExiting...")
            break
        except Exception as e:
            logger.error(f"Error: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Run RAGAS evaluation on your RAG pipeline"
    )
    
    parser.add_argument(
        '--test-file',
        type=str,
        help='Path to JSON file with test cases'
    )
    
    parser.add_argument(
        '--output-dir',
        type=str,
        default='evaluation_results',
        help='Directory to save evaluation results (default: evaluation_results)'
    )
    
    parser.add_argument(
        '--top-k',
        type=int,
        default=5,
        help='Number of sources to retrieve (default: 5)'
    )
    
    parser.add_argument(
        '--create-sample',
        action='store_true',
        help='Create a sample test cases JSON file'
    )
    
    parser.add_argument(
        '--interactive',
        action='store_true',
        help='Run in interactive mode'
    )
    
    args = parser.parse_args()
    
    # Create sample file if requested
    if args.create_sample:
        sample_path = create_sample_test_file()
        logger.info(f"\n✅ Sample test file created: {sample_path}")
        logger.info("Edit this file and run: python custom_eval_runner.py --test-file sample_test_cases.json")
        return
    
    # Interactive mode
    if args.interactive:
        interactive_mode()
        return
    
    # Run evaluation
    run_evaluation(
        test_file=args.test_file,
        output_dir=args.output_dir,
        top_k=args.top_k
    )


if __name__ == "__main__":
    main()