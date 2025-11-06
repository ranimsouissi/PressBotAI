import os
import sys
import json
from typing import List, Dict
from datetime import datetime
import re
import hashlib

# Fix Python path to work from scripts directory
current_dir = os.path.dirname(os.path.abspath(__file__))
scripts_dir = current_dir
app_dir = os.path.dirname(scripts_dir)
backend_dir = os.path.dirname(app_dir)

# Add backend directory to Python path
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# CRITICAL: Change working directory to backend root so Firebase can find credentials
original_dir = os.getcwd()
os.chdir(backend_dir)

print(f"📁 Current directory: {current_dir}")
print(f"📁 Backend directory: {backend_dir}")
print(f"📁 Working directory changed to: {os.getcwd()}")
print(f"📁 Python path updated")

# Now import from app
try:
    from app.core.firebase import get_db
    print("✅ Firebase import successful")
except ImportError as e:
    print(f"❌ Failed to import firebase: {e}")
    print(f"\nTroubleshooting:")
    print(f"1. Make sure you're running from: {scripts_dir}")
    print(f"2. Or run from backend directory: cd {backend_dir} && python app/scripts/generate_synthetic_qa.py")
    sys.exit(1)

try:
    from langchain_community.llms import Ollama
    print("✅ Ollama import successful")
except ImportError as e:
    print(f"⚠️  Warning: Ollama not available: {e}")
    print("   Will continue with rule-based question generation")
    Ollama = None

class SyntheticQAGenerator:
    def __init__(self):
        self.db = get_db()
        print("✅ Firebase database connection established")
        
        if Ollama:
            try:
                self.llm = Ollama(model="qwen2.5:3b-instruct")
                print("✅ Ollama LLM initialized successfully")
            except Exception as e:
                print(f"⚠️  Warning: Could not initialize Ollama LLM: {e}")
                print("   Will use rule-based question generation instead")
                self.llm = None
        else:
            self.llm = None
        
    def generate_qa_pairs(self, num_samples: int = 500) -> List[Dict]:
        """Generate synthetic Q&A pairs from your existing news articles"""
        print(f"\n🔄 Fetching {num_samples} diverse articles from Firestore...")
        
        # Fetch diverse news articles
        articles = self._fetch_diverse_articles(num_samples)
        print(f"✅ Fetched {len(articles)} articles")
        
        if not articles:
            print("❌ No articles found in Firestore. Please check your database.")
            return []
        
        qa_pairs = []
        
        print("\n🔄 Generating Q&A pairs...")
        for idx, article in enumerate(articles, 1):
            if idx % 50 == 0:
                print(f"   Progress: {idx}/{len(articles)} articles processed")
            
            # Generate multiple question types per article
            questions = self._generate_questions_for_article(article)
            
            for q_type, question in questions.items():
                # Create the ideal answer format YOU want
                ideal_answer = self._create_ideal_answer(article, q_type)
                
                qa_pairs.append({
                    "instruction": self._get_system_instruction(),
                    "input": question,
                    "context": self._format_context([article]),
                    "output": ideal_answer,
                    "metadata": {
                        "article_id": article.get("id", "unknown"),
                        "question_type": q_type,
                        "category": article.get("category", "general"),
                        "language": article.get("language", "en")
                    }
                })
        
        print(f"✅ Generated {len(qa_pairs)} Q&A pairs")
        return qa_pairs
    
    def _fetch_diverse_articles(self, limit: int) -> List[Dict]:
        """Fetch articles covering different categories with cache fallback"""
        articles = []
        
        # First, try to load from local cache file directly (fastest and no quota)
        cache_file = os.path.join(backend_dir, "firebase", "cache_articles.json")
        local_cache = {}
        
        if os.path.exists(cache_file):
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    local_cache = json.load(f)
                cached_articles = local_cache.get("rss_news", [])
                
                if cached_articles:
                    print(f"\n📦 Found {len(cached_articles)} articles in local cache")
                    print(f"   Cache file: {cache_file}")
                    
                    # Use cached articles
                    for article in cached_articles[:limit * 2]:  # Get extra for filtering
                        if article.get("title") and article.get("summary"):
                            if "id" not in article:
                                article["id"] = hashlib.sha256(
                                    article.get("url", str(datetime.now())).encode()
                                ).hexdigest()[:20]
                            articles.append(article)
                    
                    # Organize by category
                    categorized = {}
                    uncategorized = []
                    
                    for article in articles:
                        cat = article.get("category", "").lower()
                        if cat:
                            if cat not in categorized:
                                categorized[cat] = []
                            categorized[cat].append(article)
                        else:
                            uncategorized.append(article)
                    
                    print(f"\n✅ Using local cache ({len(articles)} articles)")
                    print(f"📊 Articles by category:")
                    for cat, items in sorted(categorized.items(), key=lambda x: len(x[1]), reverse=True):
                        print(f"   {cat}: {len(items)} articles")
                    if uncategorized:
                        print(f"   uncategorized: {len(uncategorized)} articles")
                    
                    return articles[:limit]
                    
            except Exception as e:
                print(f"⚠️  Could not read local cache: {e}")
        else:
            print(f"⚠️  Local cache file not found at: {cache_file}")
        
        # If cache didn't work, try Firebase (but this will likely fail due to quota)
        print(f"\n📂 Attempting to fetch from Firestore (may fail due to quota)...")
        
        try:
            from app.core.firebase import get_latest_articles_from_firestore
            
            cached_articles = get_latest_articles_from_firestore("rss_news", limit=limit * 2)
            
            if cached_articles:
                print(f"✅ Retrieved {len(cached_articles)} articles from Firebase")
                
                for article in cached_articles:
                    if article.get("title") and article.get("summary"):
                        if "id" not in article:
                            article["id"] = hashlib.sha256(
                                article.get("url", str(datetime.now())).encode()
                            ).hexdigest()[:20]
                        articles.append(article)
                
                return articles[:limit]
        
        except Exception as e:
            print(f"⚠️  Firebase fetch failed (expected due to quota): {e}")
        
        # Final fallback: Try direct Firestore queries (will also likely fail)
        if not articles:
            print(f"\n⚠️  All methods exhausted. Please ensure cache file exists or wait for quota reset.")
            print(f"   Expected cache location: {cache_file}")
            
        return articles[:limit]
    
    def _generate_questions_for_article(self, article: Dict) -> Dict[str, str]:
        """Generate diverse question types for each article"""
        title = article.get("title", "")
        summary = article.get("summary", "")
        main_entity = self._extract_main_entity(title)
        
        questions = {}
        
        # Generate different question types
        question_templates = [
            ("what", f"What happened regarding {main_entity}?"),
            ("latest", f"What are the latest news about {main_entity}?"),
            ("recent", f"Recent updates on {main_entity}?"),
            ("explain", f"Can you explain what's happening with {main_entity}?"),
            ("tell", f"Tell me about {main_entity}"),
        ]
        
        # Add 2-3 question variations per article
        import random
        selected_templates = random.sample(question_templates, min(3, len(question_templates)))
        
        for q_type, question in selected_templates:
            questions[q_type] = question
        
        # Try to generate one natural question with LLM if available
        if self.llm:
            try:
                natural_q = self._generate_detail_question(title, summary)
                if natural_q and len(natural_q) > 10:
                    questions["natural"] = natural_q
            except:
                pass
        
        return questions
    
    def _extract_main_entity(self, title: str) -> str:
        """Extract main entity from title"""
        # Remove source attribution
        title = re.sub(r'[—|-].*$', '', title).strip()
        
        # Remove common news words
        stop_words = {"breaking", "news", "latest", "update", "report", 
                     "exclusive", "live", "just", "now", "watch", "video",
                     "photos", "images", "analysis", "opinion"}
        
        words = title.split()
        entities = []
        
        for word in words:
            clean_word = word.strip('.,!?:;').lower()
            if clean_word not in stop_words and len(clean_word) > 2:
                entities.append(word)
        
        # Return first 2-4 meaningful words
        if entities:
            entity_text = " ".join(entities[:4])
            # Remove trailing punctuation
            entity_text = re.sub(r'[.,!?:;]+$', '', entity_text)
            return entity_text
        
        return "this topic"
    
    def _generate_detail_question(self, title: str, summary: str) -> str:
        """Use LLM to generate a natural question"""
        if not self.llm:
            return ""
        
        prompt = f"""Based on this news article, generate ONE short, natural question a user might ask.
The question should be conversational and specific. Do not include any explanation, just the question.

Title: {title}
Summary: {summary[:200]}

Question:"""
        
        try:
            question = self.llm.invoke(prompt).strip()
            # Clean up the response
            question = question.split('\n')[0]  # Take first line only
            question = re.sub(r'^(Question:|Q:)\s*', '', question)  # Remove prefixes
            return question
        except Exception as e:
            print(f"   Warning: LLM question generation failed: {e}")
            return ""
    
    def _create_ideal_answer(self, article: Dict, question_type: str) -> str:
        """Create the IDEAL answer format you want the model to learn"""
        title = article.get("title", "")
        summary = article.get("summary", "")
        
        # Remove source attribution from title
        title = re.sub(r'[—|-].*$', '', title).strip()
        
        # Create different answer formats based on question type
        if question_type in ["what", "latest", "recent", "tell"]:
            # Direct, concise answer
            heading = self._extract_topic_heading(title)
            answer = f"**{heading}:**\n{summary} [1]"
            
        elif question_type == "explain":
            # More detailed, explanatory answer
            heading = self._extract_topic_heading(title)
            sentences = summary.split(". ")
            
            answer = f"**{heading}:**\n\n"
            answer += f"{sentences[0]}. [1]"
            
            if len(sentences) > 1:
                answer += f"\n\n**Key Details:**\n"
                for sent in sentences[1:3]:
                    if sent.strip():
                        answer += f"- {sent.strip()} [1]\n"
        
        elif question_type == "natural":
            # Natural conversational style
            answer = f"{summary} [1]"
        
        else:
            # Default format
            answer = f"{summary} [1]"
        
        return answer.strip()
    
    def _extract_topic_heading(self, title: str) -> str:
        """Create a proper heading from title"""
        # Remove source attribution if present
        title = re.sub(r'[—|-].*$', '', title).strip()
        
        # Remove extra punctuation
        title = re.sub(r'[!?]+$', '', title).strip()
        
        # Limit length
        if len(title) > 60:
            title = title[:60].rsplit(' ', 1)[0] + '...'
        
        return title
    
    def _format_context(self, articles: List[Dict]) -> str:
        """Format articles as context"""
        context_parts = []
        for i, article in enumerate(articles, 1):
            title = article.get("title", "Untitled")
            summary = article.get("summary", "")
            source = article.get("source", "Unknown")
            
            context_parts.append(
                f"[{i}] {title}\n{summary}\nSource: {source}"
            )
        return "\n\n".join(context_parts)
    
    def _get_system_instruction(self) -> str:
        """System instruction for the model"""
        return """You are PressBot, a professional news assistant.

Rules:
- Start answers DIRECTLY with information (no "Based on context" or "According to sources")
- Use clear headings with **bold** formatting when appropriate
- Cite sources using [1], [2], [3] immediately after facts
- Be concise and professional
- No disclaimers about "limited information" or "insufficient context"
- Maximum 3-5 key points for complex topics
- Write like a news reporter presenting facts"""
    
    def save_dataset(self, qa_pairs: List[Dict], filename: str = "news_qa_training.json"):
        """Save generated Q&A pairs"""
        # Save in backend directory (parent of app directory)
        output_path = os.path.join(backend_dir, filename)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(qa_pairs, f, indent=2, ensure_ascii=False)
        
        print(f"\n✅ Saved {len(qa_pairs)} Q&A pairs to {output_path}")
        
        # Print statistics
        question_types = {}
        categories = {}
        languages = {}
        
        for pair in qa_pairs:
            q_type = pair["metadata"]["question_type"]
            category = pair["metadata"]["category"]
            lang = pair["metadata"].get("language", "unknown")
            
            question_types[q_type] = question_types.get(q_type, 0) + 1
            categories[category] = categories.get(category, 0) + 1
            languages[lang] = languages.get(lang, 0) + 1
        
        print(f"\n📊 Dataset Statistics:")
        print(f"\nQuestion Types:")
        for q_type, count in sorted(question_types.items(), key=lambda x: x[1], reverse=True):
            print(f"   {q_type}: {count}")
        
        print(f"\nCategories:")
        for cat, count in sorted(categories.items(), key=lambda x: x[1], reverse=True):
            print(f"   {cat}: {count}")
        
        print(f"\nLanguages:")
        for lang, count in sorted(languages.items(), key=lambda x: x[1], reverse=True):
            print(f"   {lang}: {count}")
        
        return output_path


def main():
    """Main execution function"""
    print("=" * 70)
    print("🤖 SYNTHETIC Q&A GENERATOR FOR PRESSBOT")
    print("=" * 70)
    
    try:
        generator = SyntheticQAGenerator()
        
        # Ask user for number of samples
        print("\n📝 How many Q&A pairs do you want to generate?")
        print("   Recommended: 300-500 for initial training")
        print("   Note: Each article generates 2-3 Q&A pairs")
        
        try:
            user_input = input("\nNumber of articles to process (default: 150): ").strip()
            num_articles = int(user_input) if user_input else 150
        except ValueError:
            num_articles = 150
            print(f"   Using default: {num_articles}")
        
        # Generate Q&A pairs
        qa_pairs = generator.generate_qa_pairs(num_samples=num_articles)
        
        if not qa_pairs:
            print("\n❌ No Q&A pairs generated. Check if you have articles in Firestore.")
            return
        
        # Save dataset
        filename = f"news_qa_training_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        output_path = generator.save_dataset(qa_pairs, filename)
        
        # Show sample examples
        print("\n" + "=" * 70)
        print("📝 SAMPLE Q&A PAIRS (first 3):")
        print("=" * 70)
        
        for i, pair in enumerate(qa_pairs[:3], 1):
            print(f"\n--- Example {i} ---")
            print(f"Category: {pair['metadata']['category']}")
            print(f"Question Type: {pair['metadata']['question_type']}")
            print(f"\nQ: {pair['input']}")
            print(f"\nContext Preview:")
            print(f"{pair['context'][:200]}...")
            print(f"\nIdeal Answer:")
            print(f"{pair['output'][:300]}...")
            print("-" * 70)
        
        print(f"\n✅ SUCCESS! Training data ready")
        print(f"\n📁 File location: {output_path}")
        print(f"\n📚 Next steps:")
        print(f"   1. Review the generated file")
        print(f"   2. Manually check 20-30 examples for quality")
        print(f"   3. Use this data to fine-tune your model with LoRA")
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Process interrupted by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()