import os
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
import logging
import re
from langdetect import detect
from langchain_community.llms import Ollama
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings
from app.core.firebase import get_db
from dateutil import parser

# ✅ Define constants
CHROMA_DIR = os.getenv("CHROMA_DIR", "chroma_data")
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "pressbot_rag")
MAX_CONTEXT_TOKENS = 3000
MAX_ANSWER_CHARS = 2000
MIN_CONTEXT_THRESHOLD = 100

# -------------- Language Detection --------------
def detect_lang_safe(text: str) -> str:
    try:
        lang = detect(text)
        return lang if lang in ["fr", "en", "ar", "es", "de"] else "en"
    except Exception as e:
        logging.warning(f"Language detection failed: {e}")
        return "en"

def estimate_tokens(text: str) -> int:
    return len(text) // 4

# -------------- Logging Setup --------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("RAGPipeline")

db = get_db()

class RAGPipeline:
    def __init__(self, top_k: int = 5):
        self.top_k = top_k
        
        try:
            self.embeddings = OllamaEmbeddings(model="nomic-embed-text")
            self.vectorstore = Chroma(
                collection_name=CHROMA_COLLECTION,
                embedding_function=self.embeddings,
                persist_directory=CHROMA_DIR,
            )
            self.retriever = self.vectorstore.as_retriever(
                search_kwargs={"k": self.top_k * 3}
            )
            self.llm = Ollama(model="qwen2.5:3b-instruct")
            logger.info("RAG Pipeline initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize RAG Pipeline: {e}")
            raise

        self.time_hint_map = {
            "today": {"en": "today's news", "fr": "actualités d'aujourd'hui"},
            "yesterday": {"en": "yesterday's news", "fr": "actualités d'hier"},
            "recent": {"en": "recent news", "fr": "actualités récentes"}
        }
        
        # 🔧 News category keywords for better classification
        self.category_keywords = {
            "sports": ["score", "match", "game", "team", "player", "championship", "tournament", 
                      "league", "soccer", "football", "basketball", "tennis", "cricket", "baseball",
                      "équipe", "joueur", "championnat", "tournoi", "ligue"],
            "politics": ["election", "president", "minister", "government", "parliament", "senate",
                        "congress", "vote", "policy", "law", "bill", "election", "président", 
                        "ministre", "gouvernement", "parlement", "sénat", "élection", "politique"],
            "entertainment": ["movie", "film", "actor", "actress", "celebrity", "star", "concert",
                            "album", "song", "series", "show", "television", "music", "award",
                            "acteur", "actrice", "célébrité", "concert", "chanson", "série"],
            "technology": ["tech", "technology", "software", "hardware", "ai", "artificial intelligence",
                          "startup", "innovation", "digital", "cyber", "computer", "smartphone",
                          "technologie", "logiciel", "intelligence artificielle", "numérique"],
            "finance": ["stock", "market", "economy", "financial", "bank", "investment", "trading",
                       "currency", "inflation", "gdp", "economic", "business", "company",
                       "bourse", "marché", "économie", "banque", "investissement", "entreprise"],
            "health": ["health", "medical", "hospital", "doctor", "disease", "vaccine", "pandemic",
                      "covid", "medicine", "treatment", "patient", "santé", "médical", "hôpital",
                      "médecin", "maladie", "vaccin", "traitement"],
            "science": ["science", "research", "study", "scientist", "discovery", "experiment",
                       "physics", "chemistry", "biology", "space", "nasa", "recherche", "scientifique"],
            "weather": ["weather", "temperature", "forecast", "storm", "hurricane", "rain", "snow",
                       "climate", "météo", "température", "prévision", "tempête", "climat"],
            "war": ["war", "conflict", "military", "army", "attack", "strike", "invasion", "defense",
                   "soldier", "weapon", "guerre", "conflit", "militaire", "armée", "attaque"]
        }

    def extract_query_keywords(self, question: str) -> Dict[str, any]:
        """🔧 IMPROVED: Better entity and keyword extraction for all news categories"""
        q_lower = question.lower()
        stop_words = {'what', 'is', 'the', 'of', 'in', 'on', 'at', 'for', 'between', 'and', 
                      'score', 'match', 'game', 'latest', 'recent', 'quel', 'est', 'le', 'la', 
                      'entre', 'et', 'du', 'de', 'are', 'was', 'were', 'been', 'have', 'has',
                      'vs', 'versus', 'against', 'happened', 'happen', 'happening', 'about',
                      'will', 'where', 'when', 'why', 'how', 'can', 'could', 'would', 'should',
                      'did', 'does', 'do', 'with', 'from', 'to', 'by', 'a', 'an', 'this', 'that'}
        
        words = question.lower().split()
        keywords = [w.strip('?.,!') for w in words if w.strip('?.,!') not in stop_words and len(w) > 2]

        # 🔧 Detect query type based on category keywords
        query_type = "general"
        max_category_matches = 0
        
        for category, category_words in self.category_keywords.items():
            matches = sum(1 for word in category_words if word in q_lower)
            if matches > max_category_matches:
                max_category_matches = matches
                query_type = category
        
        logger.info(f"📂 Detected category: {query_type} (confidence: {max_category_matches} matches)")

        # 🔧 IMPROVED: Multi-strategy entity extraction
        entities = []
        
        # 1. Capitalized entities (traditional NER pattern)
        pattern = r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*|[A-Z]{2,})\b'
        potential_entities = re.findall(pattern, question)
        
        # 2. Known important names/topics (case-insensitive) - EXPANDED
        important_names = {
            # World Leaders
            'sarkozy', 'macron', 'le pen', 'trump', 'biden', 'harris', 'obama', 'clinton',
            'putin', 'xi jinping', 'xi', 'netanyahu', 'zelensky', 'erdogan', 'modi',
            'sunak', 'scholz', 'merkel', 'trudeau', 'bolsonaro', 'lula',
            
            # Middle East / Conflicts
            'gaza', 'hamas', 'israel', 'palestine', 'hezbollah', 'iran', 'syria', 'lebanon',
            'yemen', 'isis', 'taliban', 'afghanistan', 'iraq',
            
            # Countries / Regions
            'ukraine', 'russia', 'china', 'taiwan', 'india', 'pakistan', 'north korea', 
            'south korea', 'japan', 'usa', 'america', 'britain', 'france', 'germany',
            'spain', 'italy', 'brazil', 'mexico', 'canada', 'australia',
            
            # Organizations
            'nato', 'eu', 'un', 'who', 'imf', 'fifa', 'olympics', 'apple', 'google',
            'microsoft', 'amazon', 'tesla', 'spacex', 'facebook', 'meta', 'twitter',
            'openai', 'anthropic',
            
            # Celebrities / Entertainment
            'beyonce', 'taylor swift', 'drake', 'kardashian', 'messi', 'ronaldo', 
            'lebron james', 'tom cruise', 'marvel', 'disney', 'netflix', 'spotify',
            
            # Tech / Business
            'elon musk', 'bill gates', 'jeff bezos', 'mark zuckerberg', 'tim cook',
            'sam altman', 'satya nadella', 'bitcoin', 'ethereum', 'crypto',
            
            # General Topics
            'covid', 'pandemic', 'climate', 'economy', 'inflation', 'recession'
        }
        
        for word in words:
            clean_word = word.strip('?.,!-')
            if clean_word in important_names:
                potential_entities.append(clean_word.capitalize())
        
        # Check for multi-word entities
        for i in range(len(words) - 1):
            bigram = f"{words[i]} {words[i+1]}"
            if bigram in important_names:
                potential_entities.append(bigram.title())
        
        # 3. Compound entities with hyphens, "and", "vs" (e.g., "israel-hamas", "trump and putin")
        compound_patterns = [
            r'\b(\w+)-(\w+)\b',  # hyphenated: israel-hamas
            r'\b(\w+)\s+and\s+(\w+)\b',  # "and": trump and putin
            r'\b(\w+)\s+vs\.?\s+(\w+)\b',  # "vs": team1 vs team2
            r'\b(\w+)\s+versus\s+(\w+)\b',  # "versus"
        ]
        
        for pattern in compound_patterns:
            matches = re.findall(pattern, q_lower)
            for match in matches:
                for entity in match:
                    if entity not in stop_words and len(entity) > 2:
                        potential_entities.append(entity.capitalize())
        
        # 4. Team names / sports entities (often lowercase in queries)
        sports_entities = ['lakers', 'celtics', 'yankees', 'patriots', 'warriors', 'cowboys',
                          'barcelona', 'real madrid', 'psg', 'bayern', 'manchester', 'liverpool',
                          'juventus', 'milan']
        for word in words:
            clean_word = word.strip('?.,!-')
            if clean_word in sports_entities:
                potential_entities.append(clean_word.capitalize())
        
        # 5. Multi-word proper nouns
        known_bigrams = ['united states', 'white house', 'european union', 'united nations',
                        'middle east', 'west bank', 'gaza strip', 'north korea', 'south korea',
                        'saudi arabia', 'united kingdom', 'new york', 'los angeles', 'hong kong',
                        'world cup', 'super bowl', 'champions league', 'premier league']
        
        for i in range(len(words) - 1):
            bigram = f"{words[i]} {words[i+1]}"
            if bigram in known_bigrams:
                potential_entities.append(bigram.title())
        
        # Deduplicate and filter
        entities = list(set([e for e in potential_entities if len(e) > 1]))
        logger.info(f"🔍 Extracted entities: {entities}")
        logger.info(f"🔑 Keywords: {keywords}")

        return {
            "keywords": keywords[:15],
            "entities": entities,
            "query_type": query_type
        }

    def detect_time_context(self, question: str) -> str:
        """Detect temporal context in the question"""
        q = question.lower()
        if any(w in q for w in ["today", "now", "tonight", "aujourd'hui", "ce soir"]):
            return "today"
        elif any(w in q for w in ["yesterday", "hier"]):
            return "yesterday"
        elif any(w in q for w in ["recent", "latest", "this week", "récent", "dernière", "last"]):
            return "recent"
        return ""

    def fetch_recent_news(
        self, 
        time_frame: str = "recent", 
        limit: int = 300,
        query_keywords: Dict = None
    ) -> List[Dict]:
        """🔧 IMPROVED: Better relevance scoring for all news categories"""
        from datetime import timezone
        now = datetime.now(timezone.utc)
        time_deltas = {
            "today": timedelta(days=1),
            "yesterday": timedelta(days=2),
            "recent": timedelta(days=30)
        }
        since = now - time_deltas.get(time_frame, timedelta(days=30))
        news_ref = db.collection("rss_news")
        articles = []
        
        try:
            docs = news_ref.limit(limit).stream()
            keywords = query_keywords.get("keywords", []) if query_keywords else []
            entities = query_keywords.get("entities", []) if query_keywords else []
            query_type = query_keywords.get("query_type", "general") if query_keywords else "general"
            
            # 🔧 Create fuzzy matching patterns for entities
            entity_patterns = []
            for entity in entities:
                entity_lower = entity.lower()
                entity_patterns.append(entity_lower)
                
                # Add common variations
                variations = {
                    "hamas": ["hamas", "hms"],
                    "israel": ["israel", "israeli", "isreal"],
                    "palestine": ["palestine", "palestinian"],
                    "trump": ["trump", "donald trump"],
                    "biden": ["biden", "joe biden"],
                    "putin": ["putin", "vladimir putin"],
                    "ukraine": ["ukraine", "ukrainian"],
                    "russia": ["russia", "russian"],
                    "covid": ["covid", "coronavirus", "covid-19", "covid19"],
                    "messi": ["messi", "lionel messi"],
                    "ronaldo": ["ronaldo", "cristiano ronaldo"],
                }
                
                if entity_lower in variations:
                    entity_patterns.extend(variations[entity_lower])
            
            for doc in docs:
                data = doc.to_dict()
                title = (data.get("title") or "").strip()
                summary = (data.get("summary") or "").strip()
                if not title:
                    continue

                raw_date = data.get("published_at")
                try:
                    published_dt = parser.parse(raw_date) if isinstance(raw_date, str) else raw_date or now
                except Exception:
                    published_dt = now

                if published_dt < since:
                    continue

                # 🔧 IMPROVED: Better relevance scoring
                relevance_score = 0
                text_to_search = f"{title} {summary}".lower()
                
                # Entity matching (highest priority - 10 points for exact, 7 for partial)
                for pattern in entity_patterns:
                    # Exact word boundary match
                    if re.search(r'\b' + re.escape(pattern) + r'\b', text_to_search):
                        relevance_score += 10
                        logger.info(f"✅ EXACT entity match '{pattern}' in: {title[:50]}...")
                    # Partial match (as substring)
                    elif pattern in text_to_search:
                        relevance_score += 7
                        logger.info(f"✅ Partial entity match '{pattern}' in: {title[:50]}...")
                
                # Keyword matching (medium priority - 2 points each)
                keyword_matches = 0
                for keyword in keywords:
                    if re.search(r'\b' + re.escape(keyword) + r'\b', text_to_search):
                        keyword_matches += 1
                
                relevance_score += keyword_matches * 2
                
                # Category matching (bonus points - 3-5 points)
                category = (data.get("category") or "").lower()
                
                # Map categories to query types
                category_mapping = {
                    "sports": ["sports", "sport"],
                    "politics": ["politics", "politique", "world", "monde"],
                    "entertainment": ["entertainment", "divertissement", "culture", "cinema"],
                    "technology": ["technology", "tech", "technologie", "science"],
                    "finance": ["business", "finance", "economy", "économie", "affaires"],
                    "health": ["health", "santé", "medical"],
                    "weather": ["weather", "météo"]
                }
                
                if query_type in category_mapping:
                    if category in category_mapping[query_type]:
                        relevance_score += 5
                        logger.info(f"✅ Category match '{category}' for query type '{query_type}'")
                
                # Boost recent articles
                age_days = (now - published_dt).days
                if age_days < 1:
                    relevance_score += 3
                elif age_days < 3:
                    relevance_score += 2
                elif age_days < 7:
                    relevance_score += 1

                url = (data.get("url") or data.get("link") or "").strip()

                articles.append({
                    "title": title,
                    "summary": summary,
                    "source": (data.get("source") or "Unknown").strip(),
                    "url": url,
                    "published_at": published_dt.isoformat(),
                    "relevance_score": relevance_score,
                    "raw_date": published_dt,
                    "category": category
                })

            # Sort by relevance first, then date
            articles.sort(key=lambda x: (x["relevance_score"], x.get("raw_date", datetime.min)), reverse=True)
            
            logger.info(f"Fetched {len(articles)} articles from Firestore ({time_frame})")
            if articles:
                logger.info(f"🏆 Top 5 matches:")
                for i, a in enumerate(articles[:5], 1):
                    logger.info(f"  {i}. [Score: {a['relevance_score']}] {a['title'][:60]}...")

            return articles
        except Exception as e:
            logger.error(f"Firestore fetch failed: {e}", exc_info=True)
            return []

    def _rank_and_deduplicate_sources(
        self, 
        recent_articles: List[Dict], 
        vector_docs: List
    ) -> Tuple[str, List[Dict]]:
        """🔧 IMPROVED: Less aggressive deduplication, preserves quality sources"""
        seen_urls = set()
        seen_titles_normalized = set()
        unified_sources = []
        context_parts = []
        source_counter = 1

        def normalize_title(title: str) -> str:
            """Normalize title for fuzzy comparison"""
            normalized = re.sub(r'[^\w\s]', '', title.lower()).strip()
            normalized = re.sub(r'\s+', ' ', normalized)
            return normalized

        def is_similar_duplicate(title_norm: str, seen_titles: set, threshold: float = 0.85) -> bool:
            """Check if title is too similar to already seen titles"""
            for seen_title in seen_titles:
                words1 = set(title_norm.split())
                words2 = set(seen_title.split())
                if len(words1) > 0 and len(words2) > 0:
                    overlap = len(words1 & words2) / max(len(words1), len(words2))
                    if overlap > threshold:
                        return True
            return False

        # Separate by relevance tiers
        high_relevance = [a for a in recent_articles if a.get("relevance_score", 0) >= 10]
        medium_relevance = [a for a in recent_articles if 5 <= a.get("relevance_score", 0) < 10]
        low_relevance = [a for a in recent_articles if 0 < a.get("relevance_score", 0) < 5]
        no_relevance = [a for a in recent_articles if a.get("relevance_score", 0) == 0]

        logger.info(f"📊 Relevance distribution: High={len(high_relevance)}, "
                    f"Medium={len(medium_relevance)}, Low={len(low_relevance)}, None={len(no_relevance)}")

        # Process high relevance first (very lenient with deduplication)
        for article in high_relevance:
            if source_counter > 25:
                break
                
            url = article.get("url", "")
            title = article.get("title", "")
            title_norm = normalize_title(title)
            
            # For high relevance, only skip exact URL duplicates
            if url and url in seen_urls:
                logger.info(f"⏭️  Skipping duplicate URL: {title[:50]}...")
                continue
            
            if not title_norm:
                continue
                
            summary = article.get("summary", "")
            context_parts.append(f"[{source_counter}] {title}\n{summary}")
            unified_sources.append({
                "index": source_counter,
                "title": title,
                "url": url or "N/A",
                "source": article.get("source", "RSS Feed"),
                "date": article.get("published_at", ""),
                "type": "recent",
                "relevance": article.get("relevance_score", 0)
            })
            
            if url:
                seen_urls.add(url)
            seen_titles_normalized.add(title_norm)
            source_counter += 1

        # Process medium relevance (moderate deduplication)
        for article in medium_relevance:
            if source_counter > 25:
                break
            
            url = article.get("url", "")
            title = article.get("title", "")
            title_norm = normalize_title(title)
            
            # Skip if URL is duplicate OR title is 85%+ similar
            if (url and url in seen_urls) or is_similar_duplicate(title_norm, seen_titles_normalized, 0.85):
                continue
            
            if not title_norm:
                continue
                
            summary = article.get("summary", "")
            context_parts.append(f"[{source_counter}] {title}\n{summary}")
            unified_sources.append({
                "index": source_counter,
                "title": title,
                "url": url or "N/A",
                "source": article.get("source", "RSS Feed"),
                "date": article.get("published_at", ""),
                "type": "recent",
                "relevance": article.get("relevance_score", 0)
            })
            
            if url:
                seen_urls.add(url)
            seen_titles_normalized.add(title_norm)
            source_counter += 1

        # Process low relevance (stricter deduplication)
        for article in low_relevance:
            if source_counter > 25:
                break
            
            url = article.get("url", "")
            title = article.get("title", "")
            title_norm = normalize_title(title)
            
            # Skip if URL is duplicate OR title is 90%+ similar
            if (url and url in seen_urls) or is_similar_duplicate(title_norm, seen_titles_normalized, 0.90):
                continue
            
            if not title_norm:
                continue
                
            summary = article.get("summary", "")
            context_parts.append(f"[{source_counter}] {title}\n{summary}")
            unified_sources.append({
                "index": source_counter,
                "title": title,
                "url": url or "N/A",
                "source": article.get("source", "RSS Feed"),
                "date": article.get("published_at", ""),
                "type": "recent",
                "relevance": article.get("relevance_score", 0)
            })
            
            if url:
                seen_urls.add(url)
            seen_titles_normalized.add(title_norm)
            source_counter += 1

        # Add vector store documents (lowest priority)
        for doc in vector_docs[:15]:
            if source_counter > 30:
                break
            text = getattr(doc, "page_content", str(doc))
            meta = getattr(doc, "metadata", {})
            url = meta.get("url", "")
            title = meta.get("title", "")
            title_norm = normalize_title(title)
            
            if (url and url in seen_urls) or is_similar_duplicate(title_norm, seen_titles_normalized, 0.90):
                continue
            
            if url and text.strip():
                context_parts.append(f"[{source_counter}] {text.strip()}")
                unified_sources.append({
                    "index": source_counter,
                    "title": title or "Archived Article",
                    "url": url,
                    "source": meta.get("source", "Knowledge Base"),
                    "date": meta.get("date", ""),
                    "type": "archive"
                })
                seen_urls.add(url)
                if title_norm:
                    seen_titles_normalized.add(title_norm)
                source_counter += 1

        context_string = "\n\n".join(context_parts)
        logger.info(f"📦 Assembled context: {len(unified_sources)} unique sources, "
                    f"{len(context_string)} chars")
        
        return context_string, unified_sources

    def _build_prompt(self, question: str, context: str, lang: str, time_hint: str = "") -> str:
        """Build the LLM prompt with proper instructions"""
        time_text = ""
        if time_hint and time_hint in self.time_hint_map:
            time_text = self.time_hint_map[time_hint].get(lang, "")
        
        if lang == "fr":
            hint_line = f"📰 Les articles ci-dessous proviennent de {time_text}.\n" if time_text else ""
            return f"""Tu es PressBot, un assistant d'actualité professionnel et fiable.

{hint_line}
📋 **Instructions:**
- Réponds en te basant sur le CONTEXTE fourni ci-dessous
- Si le contexte contient des informations pertinentes, fournis une réponse détaillée et structurée
- Si le contexte ne contient pas d'information directe mais des informations connexes, mentionne-les
- Si vraiment aucune information n'est disponible, dis-le clairement
- Utilise un style professionnel et clair
- Maximum 5-7 points clés pour les sujets complexes
- Cite TOUJOURS tes sources avec [1], [2], etc.
- Aucune invention ou information externe au contexte

📚 **CONTEXTE:**
{context}

❓ **Question:** {question}

💡 **Réponse:"""
        else:
            hint_line = f"📰 The articles below are from {time_text}.\n" if time_text else ""
            return f"""You are PressBot, a professional and reliable news assistant.

{hint_line}
📋 **Instructions:**
- Answer based on the CONTEXT provided below
- If context contains relevant information, provide a detailed and structured response
- If context doesn't have direct information but has related info, mention it
- If no information is available, state this clearly
- Use a professional and clear style
- Maximum 5-7 key points for complex topics
- ALWAYS cite sources using [1], [2], etc.
- No invention or external information beyond the context

📚 **CONTEXT:**
{context}

❓ **Question:** {question}

💡 **Answer:"""

    def _format_answer(self, answer: str, sources: List[Dict]) -> Dict:
        """Format the final answer with sources"""
        if len(answer) > MAX_ANSWER_CHARS:
            answer = answer[:MAX_ANSWER_CHARS].rsplit("\n", 1)[0].rstrip() + "..."
        
        formatted_sources = []
        for src in sources[:self.top_k]:
            formatted_sources.append({
                "id": src["index"],
                "title": src["title"],
                "source": src["source"],
                "url": src["url"],
                "date": src.get("date", "N/A"),
                "type": src.get("type", "unknown")
            })
        
        return {
            "answer": answer.strip(),
            "sources": formatted_sources,
            "metadata": {
                "sources_count": len(formatted_sources),
                "timestamp": datetime.utcnow().isoformat()
            }
        }

    def query(self, question: str) -> Dict:
        """🔧 IMPROVED: Main query method with better search strategy"""
        question = question.strip()
        if not question:
            return {
                "answer": "⚠️ Please provide a valid question.",
                "sources": [],
                "metadata": {"error": "empty_query"}
            }

        lang = detect_lang_safe(question)
        time_frame = self.detect_time_context(question)
        query_analysis = self.extract_query_keywords(question)
        keywords = query_analysis["keywords"]
        entities = query_analysis["entities"]
        query_type = query_analysis["query_type"]
        
        logger.info(f"🔍 Query: '{question[:100]}...'")
        logger.info(f"📊 Lang: {lang} | Time: {time_frame or 'any'} | Type: {query_type}")
        logger.info(f"🏷️  Keywords: {keywords}")
        logger.info(f"🎯 Entities: {entities}")

        # 🔧 Always fetch recent news
        recent_articles = self.fetch_recent_news(
            time_frame or "recent", 
            limit=300,
            query_keywords=query_analysis
        )
        logger.info(f"📰 Found {len(recent_articles)} recent articles")

        # 🔧 IMPROVED: Multi-stage vector search strategy
        vector_docs = []
        try:
            search_queries = []
            
            # 1. Entity-first search (highest priority)
            if entities:
                entity_query = " ".join(entities)
                search_queries.append((entity_query, "entities"))
            
            # 2. Keywords + entities combined
            if keywords and entities:
                combined_query = " ".join(entities + keywords[:3])
                search_queries.append((combined_query, "entities+keywords"))
            
            # 3. Keywords only
            if keywords:
                keyword_query = " ".join(keywords[:5])
                search_queries.append((keyword_query, "keywords"))
            
            # 4. Full question as fallback
            search_queries.append((question, "full_question"))
            
            # Execute searches and combine unique results
            seen_doc_ids = set()
            for query_text, query_type_label in search_queries:
                logger.info(f"🔍 Vector search [{query_type_label}]: {query_text}")
                try:
                    docs = self.retriever.invoke(query_text)
                    logger.info(f"  → Retrieved {len(docs)} docs")
                    for doc in docs:
                        doc_id = id(doc)
                        if doc_id not in seen_doc_ids:
                            vector_docs.append(doc)
                            seen_doc_ids.add(doc_id)
                except Exception as e:
                    logger.warning(f"  ✗ Search failed for '{query_text}': {e}")
                
                # Stop if we have enough docs
                if len(vector_docs) >= 20:
                    logger.info(f"  ✓ Collected enough documents ({len(vector_docs)}), stopping search")
                    break
            
            logger.info(f"📚 Total retrieved: {len(vector_docs)} unique documents from vector store")
        except Exception as e:
            logger.error(f"Vector retrieval failed: {e}", exc_info=True)

        # Combine and rank all sources
        full_context, unified_sources = self._rank_and_deduplicate_sources(recent_articles, vector_docs)
        context_tokens = estimate_tokens(full_context)
        logger.info(f"📝 Context: {len(full_context)} chars, ~{context_tokens} tokens, {len(unified_sources)} sources")

        # Check if we have sufficient context
        if not full_context.strip() or len(full_context) < MIN_CONTEXT_THRESHOLD:
            no_context_msg = (
                "Je n'ai pas trouvé suffisamment d'informations récentes pour répondre à cette question. "
                "Essayez de reformuler votre question ou d'être plus précis."
                if lang == "fr" else
                "I couldn't find enough recent information to answer this question. "
                "Try rephrasing your question or being more specific."
            )
            return {
                "answer": f"⚠️ {no_context_msg}",
                "sources": [],
                "metadata": {"error": "insufficient_context"}
            }

        # Truncate context if too large
        if context_tokens > MAX_CONTEXT_TOKENS:
            logger.warning(f"⚠️  Context too large ({context_tokens} tokens), truncating to {MAX_CONTEXT_TOKENS}")
            char_limit = MAX_CONTEXT_TOKENS * 4
            full_context = full_context[:char_limit]

        # Build and execute LLM prompt
        prompt = self._build_prompt(question, full_context, lang, time_hint=time_frame)

        try:
            logger.info("🤖 Generating LLM response...")
            raw_answer = self.llm.invoke(prompt).strip()
            logger.info(f"✅ LLM response generated: {len(raw_answer)} chars")
        except Exception as e:
            logger.error(f"❌ LLM generation failed: {e}", exc_info=True)
            error_msg = (
                "Erreur lors de la génération de la réponse. Veuillez réessayer."
                if lang == "fr" else
                "Error generating answer. Please try again."
            )
            return {
                "answer": f"❌ {error_msg}",
                "sources": unified_sources,
                "metadata": {"error": "llm_failure"}
            }

        return self._format_answer(raw_answer, unified_sources)