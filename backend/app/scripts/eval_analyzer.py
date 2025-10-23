"""
Evaluation Results Analyzer
Place in: app/scripts/eval_analyzer.py
"""
import os
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from typing import List
import argparse
import logging
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("EvalAnalyzer")


class EvaluationAnalyzer:
    """Analyze and visualize RAGAS evaluation results"""
    
    def __init__(self, results_dir: str = "evaluation_results"):
        self.results_dir = results_dir
        self.results = None
        
    def load_latest_results(self) -> pd.DataFrame:
        """Load the most recent evaluation results"""
        csv_files = list(Path(self.results_dir).glob("ragas_results_*.csv"))
        
        if not csv_files:
            raise FileNotFoundError(f"No evaluation results found in {self.results_dir}")
        
        latest_file = max(csv_files, key=os.path.getctime)
        logger.info(f"Loading results from: {latest_file}")
        
        self.results = pd.read_csv(latest_file)
        logger.info(f"Loaded {len(self.results)} test cases")
        
        return self.results
    
    def load_results(self, filepath: str) -> pd.DataFrame:
        """Load specific evaluation results file"""
        logger.info(f"Loading results from: {filepath}")
        self.results = pd.read_csv(filepath)
        logger.info(f"Loaded {len(self.results)} test cases")
        return self.results
    
    def get_metric_columns(self) -> List[str]:
        """Get list of metric columns"""
        if self.results is None:
            raise ValueError("No results loaded. Call load_results() first.")
        
        return [col for col in self.results.columns 
                if col not in ['question', 'answer', 'contexts', 'ground_truth', 'category']]
    
    def print_summary(self):
        """Print summary statistics"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        
        print("\n" + "="*80)
        print("EVALUATION SUMMARY")
        print("="*80)
        print(f"\nTotal test cases: {len(self.results)}")
        print(f"Categories: {', '.join(self.results['category'].unique())}")
        
        print("\n📊 OVERALL METRICS:")
        print("-"*80)
        for metric in metrics:
            mean_val = self.results[metric].mean()
            std_val = self.results[metric].std()
            min_val = self.results[metric].min()
            max_val = self.results[metric].max()
            
            print(f"\n{metric}:")
            print(f"  Mean: {mean_val:.4f} (±{std_val:.4f})")
            print(f"  Range: [{min_val:.4f}, {max_val:.4f}]")
        
        print("\n📈 METRICS BY CATEGORY:")
        print("-"*80)
        category_means = self.results.groupby('category')[metrics].mean()
        print(category_means.round(4))
    
    def identify_weak_areas(self, threshold: float = 0.6):
        """Identify test cases with low scores"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        
        print("\n" + "="*80)
        print(f"WEAK AREAS (threshold < {threshold})")
        print("="*80)
        
        weak_cases = []
        
        for idx, row in self.results.iterrows():
            low_scores = {}
            for metric in metrics:
                if row[metric] < threshold:
                    low_scores[metric] = row[metric]
            
            if low_scores:
                weak_cases.append({
                    'index': idx,
                    'question': row['question'],
                    'category': row['category'],
                    'low_scores': low_scores
                })
        
        if not weak_cases:
            print(f"\n✅ No test cases with scores below {threshold}")
        else:
            print(f"\n⚠️  Found {len(weak_cases)} test cases with low scores:\n")
            for i, case in enumerate(weak_cases, 1):
                print(f"{i}. [{case['category']}] {case['question'][:60]}...")
                for metric, score in case['low_scores'].items():
                    print(f"   - {metric}: {score:.4f}")
                print()
        
        return weak_cases
    
    def compare_categories(self):
        """Compare performance across categories"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        
        print("\n" + "="*80)
        print("CATEGORY COMPARISON")
        print("="*80)
        
        for metric in metrics:
            print(f"\n{metric}:")
            print("-"*60)
            
            category_scores = self.results.groupby('category')[metric].mean().sort_values(ascending=False)
            
            for category, score in category_scores.items():
                std = self.results[self.results['category'] == category][metric].std()
                print(f"  {category:15s}: {score:.4f} (±{std:.4f})")
    
    def find_best_and_worst(self):
        """Find best and worst performing test cases"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        
        # Calculate average score
        self.results['avg_score'] = self.results[metrics].mean(axis=1)
        
        print("\n" + "="*80)
        print("BEST & WORST PERFORMING TEST CASES")
        print("="*80)
        
        # Top 3 best
        print("\n🏆 TOP 3 BEST:")
        print("-"*80)
        best_cases = self.results.nlargest(3, 'avg_score')
        for i, (idx, row) in enumerate(best_cases.iterrows(), 1):
            print(f"\n{i}. [{row['category']}] {row['question']}")
            print(f"   Average: {row['avg_score']:.4f}")
            for metric in metrics:
                print(f"   - {metric}: {row[metric]:.4f}")
        
        # Bottom 3 worst
        print("\n\n⚠️  BOTTOM 3 WORST:")
        print("-"*80)
        worst_cases = self.results.nsmallest(3, 'avg_score')
        for i, (idx, row) in enumerate(worst_cases.iterrows(), 1):
            print(f"\n{i}. [{row['category']}] {row['question']}")
            print(f"   Average: {row['avg_score']:.4f}")
            for metric in metrics:
                print(f"   - {metric}: {row[metric]:.4f}")
    
    def generate_recommendations(self):
        """Generate improvement recommendations"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        
        print("\n" + "="*80)
        print("🎯 RECOMMENDATIONS FOR IMPROVEMENT")
        print("="*80)
        
        recommendations = []
        
        for metric in metrics:
            mean_score = self.results[metric].mean()
            
            if mean_score < 0.6:
                if 'faithfulness' in metric.lower():
                    recommendations.append({
                        'metric': metric,
                        'score': mean_score,
                        'issue': 'Low faithfulness - model generating unsupported info',
                        'suggestions': [
                            '- Improve context retrieval quality',
                            '- Strengthen prompts to stick to context',
                            '- Reduce model temperature',
                            '- Add fact-checking step'
                        ]
                    })
                
                elif 'relevancy' in metric.lower():
                    recommendations.append({
                        'metric': metric,
                        'score': mean_score,
                        'issue': 'Low relevancy - answers not addressing questions well',
                        'suggestions': [
                            '- Improve query understanding',
                            '- Enhance semantic search',
                            '- Better prompt engineering',
                            '- Add query expansion'
                        ]
                    })
                
                elif 'precision' in metric.lower():
                    recommendations.append({
                        'metric': metric,
                        'score': mean_score,
                        'issue': 'Low precision - too many irrelevant documents',
                        'suggestions': [
                            '- Improve ranking algorithm',
                            '- Add re-ranking step',
                            '- Filter low-relevance docs',
                            '- Adjust similarity thresholds'
                        ]
                    })
                
                elif 'recall' in metric.lower():
                    recommendations.append({
                        'metric': metric,
                        'score': mean_score,
                        'issue': 'Low recall - missing important information',
                        'suggestions': [
                            '- Increase top_k parameter',
                            '- Improve document chunking',
                            '- Enhance indexing quality',
                            '- Add multi-query retrieval'
                        ]
                    })
        
        if not recommendations:
            print("\n✅ All metrics look good! Your RAG pipeline is performing well.")
        else:
            for i, rec in enumerate(recommendations, 1):
                print(f"\n{i}. {rec['metric']} (Score: {rec['score']:.3f})")
                print(f"   Issue: {rec['issue']}")
                print(f"   Suggestions:")
                for suggestion in rec['suggestions']:
                    print(f"   {suggestion}")
        
        return recommendations
    
    def plot_metrics_distribution(self, save_path: str = None):
        """Plot distribution of metrics"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        n_metrics = len(metrics)
        
        # Calculate grid size
        ncols = 3
        nrows = (n_metrics + ncols - 1) // ncols
        
        fig, axes = plt.subplots(nrows, ncols, figsize=(15, 5*nrows))
        fig.suptitle('Metrics Distribution', fontsize=16, fontweight='bold')
        
        if nrows == 1:
            axes = axes.reshape(1, -1)
        
        axes = axes.flatten()
        
        for i, metric in enumerate(metrics):
            axes[i].hist(self.results[metric], bins=20, color='skyblue', edgecolor='black')
            axes[i].set_title(metric)
            axes[i].set_xlabel('Score')
            axes[i].set_ylabel('Frequency')
            mean_val = self.results[metric].mean()
            axes[i].axvline(mean_val, color='red', linestyle='dashed', linewidth=2,
                          label=f'Mean: {mean_val:.3f}')
            axes[i].legend()
        
        # Hide unused subplots
        for i in range(len(metrics), len(axes)):
            axes[i].axis('off')
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            logger.info(f"Plot saved to: {save_path}")
        
        plt.show()
    
    def plot_category_comparison(self, save_path: str = None):
        """Plot category comparison"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        category_means = self.results.groupby('category')[metrics].mean()
        
        fig, ax = plt.subplots(figsize=(12, 6))
        
        category_means.T.plot(kind='bar', ax=ax, width=0.8)
        
        ax.set_title('Metrics Comparison by Category', fontsize=16, fontweight='bold')
        ax.set_xlabel('Metrics', fontsize=12)
        ax.set_ylabel('Score', fontsize=12)
        ax.legend(title='Category', bbox_to_anchor=(1.05, 1), loc='upper left')
        ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha='right')
        ax.grid(axis='y', alpha=0.3)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            logger.info(f"Plot saved to: {save_path}")
        
        plt.show()
    
    def plot_heatmap(self, save_path: str = None):
        """Plot correlation heatmap"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        metrics = self.get_metric_columns()
        correlation_matrix = self.results[metrics].corr()
        
        fig, ax = plt.subplots(figsize=(10, 8))
        
        sns.heatmap(correlation_matrix, annot=True, fmt='.2f', cmap='coolwarm',
                   center=0, square=True, linewidths=1, cbar_kws={"shrink": 0.8})
        
        ax.set_title('Metrics Correlation Heatmap', fontsize=16, fontweight='bold', pad=20)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            logger.info(f"Plot saved to: {save_path}")
        
        plt.show()
    
    def export_detailed_report(self, output_path: str = None):
        """Export detailed analysis report"""
        if self.results is None:
            raise ValueError("No results loaded.")
        
        if output_path is None:
            output_path = os.path.join(self.results_dir, "detailed_analysis.txt")
        
        metrics = self.get_metric_columns()
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("DETAILED EVALUATION ANALYSIS REPORT\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Total Test Cases: {len(self.results)}\n")
            f.write(f"Categories: {', '.join(self.results['category'].unique())}\n\n")
            
            # Overall metrics
            f.write("OVERALL METRICS:\n")
            f.write("-"*80 + "\n")
            for metric in metrics:
                mean_val = self.results[metric].mean()
                std_val = self.results[metric].std()
                min_val = self.results[metric].min()
                max_val = self.results[metric].max()
                
                f.write(f"\n{metric}:\n")
                f.write(f"  Mean: {mean_val:.4f} (±{std_val:.4f})\n")
                f.write(f"  Range: [{min_val:.4f}, {max_val:.4f}]\n")
            
            # Category breakdown
            f.write("\n\nCATEGORY BREAKDOWN:\n")
            f.write("-"*80 + "\n")
            category_means = self.results.groupby('category')[metrics].mean()
            f.write(category_means.to_string())
            
            # Weak areas
            f.write("\n\n\nWEAK AREAS (Score < 0.6):\n")
            f.write("-"*80 + "\n")
            weak_cases = []
            for idx, row in self.results.iterrows():
                low_scores = {metric: row[metric] for metric in metrics if row[metric] < 0.6}
                if low_scores:
                    weak_cases.append({
                        'question': row['question'],
                        'category': row['category'],
                        'scores': low_scores
                    })
            
            if not weak_cases:
                f.write("No test cases with scores below 0.6\n")
            else:
                for i, case in enumerate(weak_cases, 1):
                    f.write(f"\n{i}. [{case['category']}] {case['question']}\n")
                    for metric, score in case['scores'].items():
                        f.write(f"   - {metric}: {score:.4f}\n")
        
        logger.info(f"📄 Detailed report saved to: {output_path}")
        return output_path


def main():
    parser = argparse.ArgumentParser(description="Analyze RAGAS evaluation results")
    
    parser.add_argument('--results-dir', type=str, default='evaluation_results',
                       help='Directory containing results')
    parser.add_argument('--results-file', type=str, help='Specific CSV file to analyze')
    parser.add_argument('--plot', action='store_true', help='Generate plots')
    parser.add_argument('--export', action='store_true', help='Export detailed report')
    
    args = parser.parse_args()
    
    # Initialize analyzer
    analyzer = EvaluationAnalyzer(results_dir=args.results_dir)
    
    # Load results
    if args.results_file:
        analyzer.load_results(args.results_file)
    else:
        analyzer.load_latest_results()
    
    # Print analyses
    analyzer.print_summary()
    analyzer.identify_weak_areas(threshold=0.6)
    analyzer.compare_categories()
    analyzer.find_best_and_worst()
    analyzer.generate_recommendations()
    
    # Generate plots if requested
    if args.plot:
        logger.info("\nGenerating visualizations...")
        
        plot_dir = os.path.join(args.results_dir, "plots")
        os.makedirs(plot_dir, exist_ok=True)
        
        analyzer.plot_metrics_distribution(
            save_path=os.path.join(plot_dir, "metrics_distribution.png")
        )
        analyzer.plot_category_comparison(
            save_path=os.path.join(plot_dir, "category_comparison.png")
        )
        analyzer.plot_heatmap(
            save_path=os.path.join(plot_dir, "correlation_heatmap.png")
        )
        
        logger.info(f"✅ Plots saved to: {plot_dir}/")
    
    # Export report if requested
    if args.export:
        analyzer.export_detailed_report()


if __name__ == "__main__":
    main()