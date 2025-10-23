"""
RAGAS Evaluator for RAG Pipeline
Place in: app/evaluation/ragas_evaluator.py
"""
import os
import json
import logging
from typing import List, Dict, Any
from datetime import datetime
import pandas as pd
from datasets import Dataset

# RAGAS imports
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall,
    answer_similarity,
    answer_correctness
)

# LangChain imports for RAGAS
from langchain_community.llms import Ollama
from langchain_ollama import OllamaEmbeddings

# Your RAG Pipeline - adjust import path as needed
from app.services.rag_pipeline import RAGPipeline

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("RAGASEvaluator")


class RAGASEvaluator:
    """Comprehensive evaluation system for RAG pipeline using RAGAS metrics"""
    
    def __init__(self, rag_pipeline: RAGPipeline):
        self.rag_pipeline = rag_pipeline
        
        # Initialize LLM and embeddings for RAGAS evaluation
        self.eval_llm = Ollama(model="llama3.2:3b")
        self.eval_embeddings = OllamaEmbeddings(model="nomic-embed-text")
        
        # Define metrics to evaluate
        self.metrics = [
            faithfulness,
            answer_relevancy,
            context_precision,
            context_recall,
            answer_similarity,
            answer_correctness
        ]
        
        logger.info(f"RAGAS Evaluator initialized with metrics: {[m.name for m in self.metrics]}")
    
    def create_test_dataset(self) -> List[Dict[str, Any]]:
        """Create a comprehensive test dataset covering multiple news categories"""
        test_cases = [
            # Politics
            {
                "question": "What happened to Nicolas Sarkozy?",
                "ground_truth": "Nicolas Sarkozy was sentenced to prison for criminal conspiracy related to illegal campaign financing.",
                "category": "politics"
            },
            {
                "question": "Where will Trump and Putin meet?",
                "ground_truth": "Trump and Putin are planning to meet to discuss Ukraine and other geopolitical issues.",
                "category": "politics"
            },
            # War/Conflicts
            {
                "question": "What are the latest news about the Israel-Hamas war?",
                "ground_truth": "The Israel-Hamas conflict continues with ongoing tensions and discussions about hostage releases and ceasefire negotiations.",
                "category": "war"
            },
            # Sports
            {
                "question": "What was the score of the Lakers vs Celtics game?",
                "ground_truth": "The Lakers and Celtics game score depends on the most recent match.",
                "category": "sports"
            },
            # Technology
            {
                "question": "What are the latest developments in AI technology?",
                "ground_truth": "Recent AI developments include advancements in large language models and regulatory discussions around AI safety.",
                "category": "technology"
            },
            # Finance
            {
                "question": "How is the stock market performing today?",
                "ground_truth": "Stock market performance varies by index and includes movements in major indices like S&P 500, Dow Jones, and Nasdaq.",
                "category": "finance"
            }
        ]
        return test_cases
    
    def run_rag_pipeline(self, question: str) -> Dict[str, Any]:
        """Run the RAG pipeline and extract necessary information for evaluation"""
        try:
            result = self.rag_pipeline.query(question)
            
            # Extract contexts from sources
            contexts = []
            for source in result.get("sources", []):
                context_text = f"{source.get('title', '')}\n{source.get('source', '')}"
                if context_text.strip():
                    contexts.append(context_text)
            
            return {
                "answer": result.get("answer", ""),
                "contexts": contexts if contexts else ["No context retrieved"],
                "sources": result.get("sources", []),
                "metadata": result.get("metadata", {})
            }
        except Exception as e:
            logger.error(f"Error running RAG pipeline: {e}", exc_info=True)
            return {
                "answer": "Error generating answer",
                "contexts": ["Error retrieving context"],
                "sources": [],
                "metadata": {"error": str(e)}
            }
    
    def prepare_evaluation_data(self, test_cases: List[Dict[str, Any]]) -> Dict[str, List]:
        """Prepare data in RAGAS format"""
        questions = []
        answers = []
        contexts_list = []
        ground_truths = []
        
        logger.info(f"Preparing evaluation data for {len(test_cases)} test cases...")
        
        for i, test_case in enumerate(test_cases, 1):
            question = test_case["question"]
            ground_truth = test_case["ground_truth"]
            
            logger.info(f"\nTest Case {i}/{len(test_cases)}: {test_case.get('category', 'general')}")
            logger.info(f"Question: {question}")
            
            # Run RAG pipeline
            result = self.run_rag_pipeline(question)
            
            logger.info(f"Answer: {result['answer'][:100]}...")
            logger.info(f"Retrieved {len(result['contexts'])} contexts")
            
            # Append to lists
            questions.append(question)
            answers.append(result["answer"])
            contexts_list.append(result["contexts"])
            ground_truths.append(ground_truth)
        
        return {
            "question": questions,
            "answer": answers,
            "contexts": contexts_list,
            "ground_truth": ground_truths
        }
    
    def evaluate(
        self, 
        test_cases: List[Dict[str, Any]] = None,
        save_results: bool = True,
        output_dir: str = "evaluation_results"
    ) -> pd.DataFrame:
        """Run RAGAS evaluation on test cases"""
        if test_cases is None:
            test_cases = self.create_test_dataset()
        
        logger.info(f"Starting RAGAS evaluation with {len(test_cases)} test cases")
        
        # Prepare data
        eval_data = self.prepare_evaluation_data(test_cases)
        
        # Create RAGAS dataset
        dataset = Dataset.from_dict(eval_data)
        
        logger.info("\n" + "="*60)
        logger.info("Running RAGAS evaluation...")
        logger.info("="*60)
        
        # Run evaluation
        try:
            results = evaluate(
                dataset,
                metrics=self.metrics,
                llm=self.eval_llm,
                embeddings=self.eval_embeddings,
                raise_exceptions=False  # Don't fail on individual metric errors
            )
            
            # Convert to DataFrame
            results_df = results.to_pandas()
            
            # Debug: Print DataFrame structure
            logger.info(f"DataFrame shape: {results_df.shape}")
            logger.info(f"DataFrame columns: {results_df.columns.tolist()}")
            
            # Add test case metadata if not already present
            if "category" not in results_df.columns:
                results_df["category"] = [tc.get("category", "general") for tc in test_cases]
            
            logger.info("\n" + "="*60)
            logger.info("EVALUATION COMPLETE")
            logger.info("="*60)
            
            # Print summary
            self._print_summary(results_df)
            
            # Save results
            if save_results:
                self._save_results(results_df, eval_data, output_dir)
            
            return results_df
            
        except Exception as e:
            logger.error(f"Evaluation failed: {e}", exc_info=True)
            raise
    
    def _print_summary(self, results_df: pd.DataFrame):
        """Print summary statistics"""
        logger.info("\n📊 OVERALL METRICS:")
        logger.info("-" * 60)
        
        metric_columns = [col for col in results_df.columns 
                         if col not in ['question', 'answer', 'contexts', 'ground_truth', 'category']]
        
        for metric in metric_columns:
            if metric in results_df.columns:
                try:
                    # Convert to numeric, coerce errors to NaN
                    metric_values = pd.to_numeric(results_df[metric], errors='coerce')
                    mean_score = metric_values.mean()
                    
                    # Check if we have valid scores
                    valid_count = metric_values.notna().sum()
                    if valid_count > 0:
                        logger.info(f"  {metric:25s}: {mean_score:.4f} ({valid_count}/{len(results_df)} valid)")
                    else:
                        logger.warning(f"  {metric:25s}: No valid scores (all timeouts)")
                except Exception as e:
                    logger.warning(f"  {metric:25s}: Error calculating mean - {e}")
    
    def _save_results(self, results_df: pd.DataFrame, eval_data: Dict[str, List], output_dir: str):
        """Save evaluation results to files"""
        os.makedirs(output_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Save CSV
        csv_path = os.path.join(output_dir, f"ragas_results_{timestamp}.csv")
        try:
            results_df.to_csv(csv_path, index=False)
            logger.info(f"\n💾 Results saved to: {csv_path}")
        except Exception as e:
            logger.error(f"Failed to save CSV: {e}")
        
        # Save JSON
        json_path = os.path.join(output_dir, f"ragas_details_{timestamp}.json")
        detailed_results = {
            "timestamp": timestamp,
            "num_test_cases": len(results_df),
            "overall_metrics": {},
            "test_cases": []
        }
        
        # Calculate overall metrics (handle non-numeric values)
        for col in results_df.columns:
            if col not in ['question', 'answer', 'contexts', 'ground_truth', 'category']:
                try:
                    metric_values = pd.to_numeric(results_df[col], errors='coerce')
                    mean_val = metric_values.mean()
                    if not pd.isna(mean_val):
                        detailed_results["overall_metrics"][col] = float(mean_val)
                except:
                    pass
        
        # Add test cases
        for i in range(len(results_df)):
            test_case = {
                "question": eval_data["question"][i],
                "answer": eval_data["answer"][i],
                "ground_truth": eval_data["ground_truth"][i],
                "category": results_df.iloc[i].get("category", "unknown"),
                "metrics": {}
            }
            
            for col in results_df.columns:
                if col not in ['question', 'answer', 'contexts', 'ground_truth', 'category']:
                    try:
                        val = results_df.iloc[i][col]
                        # Try to convert to float, skip if fails
                        if pd.notna(val):
                            test_case["metrics"][col] = float(val)
                    except:
                        pass
            
            detailed_results["test_cases"].append(test_case)
        
        try:
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(detailed_results, f, indent=2, ensure_ascii=False)
            logger.info(f"💾 Detailed results saved to: {json_path}")
        except Exception as e:
            logger.error(f"Failed to save JSON: {e}")


# Example usage
if __name__ == "__main__":
    # Initialize RAG pipeline
    rag_pipeline = RAGPipeline(top_k=5)
    
    # Initialize evaluator
    evaluator = RAGASEvaluator(rag_pipeline)
    
    # Run evaluation
    results = evaluator.evaluate(
        save_results=True,
        output_dir="evaluation_results"
    )
    
    print("\n✅ Evaluation complete!")
    print(f"Results shape: {results.shape}")