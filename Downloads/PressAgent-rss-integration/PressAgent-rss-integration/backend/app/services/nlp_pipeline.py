# backend/app/services/nlp_pipeline.py
import re
from bs4 import BeautifulSoup
from farasa.segmenter import FarasaSegmenter
from langdetect import detect
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from transformers import AutoTokenizer, AutoModel
import torch
import torch.nn as nn
import torch.optim as optim
from itertools import chain
import nltk
import requests
from selenium import webdriver
import time
from selenium.webdriver.chrome.options import Options
import os

# Downloads for NLTK
nltk.download('punkt')
nltk.download('stopwords')

# Initialize Farasa for Arabic
farasa = FarasaSegmenter(interactive=True)

arabic_stopwords = set(stopwords.words('arabic'))
english_stopwords = set(stopwords.words('english'))
# ============================
# FETCH FULL ARTICLE FUNCTION
# ============================
def fetch_full_article(url: str, use_selenium_fallback=True, wait_time=2) -> str:
    """Fetch full article text from URL."""
    # Try requests + BeautifulSoup first
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        paragraphs = soup.select("div.article-p-wrapper p, div.article__paragraph, article p, div.wysiwyg p")
        text = " ".join([p.get_text() for p in paragraphs]).strip()
        if text:
            return text
    except Exception as e:
        print(f"⚠️ Requests failed for {url}: {e}")

    # Fallback to Selenium if needed
    if use_selenium_fallback:
        try:
            options = Options()
            options.add_argument("--headless=new")  # no windows
            options.add_argument("--disable-gpu")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            driver = webdriver.Chrome(options=options)
            driver.get(url)
            time.sleep(wait_time)
            html = driver.page_source
            soup = BeautifulSoup(html, "html.parser")
            paragraphs = soup.select("div.article-p-wrapper p, div.article__paragraph, article p, div.wysiwyg p")
            text = " ".join([p.get_text() for p in paragraphs]).strip()
            driver.quit()
            if text:
                return text
        except Exception as e:
            print(f"⚠️ Selenium failed for {url}: {e}")

    return ""

# ============================
# ============================
# TEXT CLEANING & NORMALIZATION
# ============================
def normalize_arabic(text):
    text = re.sub(r'[إأآا]', 'ا', text)
    text = re.sub(r'ى', 'ي', text)
    text = re.sub(r'ؤ', 'ء', text)
    text = re.sub(r'ئ', 'ء', text)
    text = re.sub(r'ة', 'ه', text)
    text = re.sub(r'[ًٌٍَُِّْـ]', '', text)
    return text

def clean_text(text):
    text = re.sub(r"http\S+", "", text)
    text = re.sub(r"[^\w\s\u0600-\u06FF]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

# ============================
# PREPROCESSING
# ============================
def preprocess_text(text: str):
    try:
        lang = detect(text)
    except:
        lang = 'unknown'

    text = clean_text(text)

    if lang == 'ar':
        text = normalize_arabic(text)
        segmented = farasa.segment(text)
        tokens = [t for t in segmented.split() if t not in arabic_stopwords]
    elif lang == 'en':
        tokens = [t for t in word_tokenize(text.lower()) if t not in english_stopwords]
    else:
        tokens = text.split()

    return tokens

def preprocess_news_item(item: dict) -> dict:
    for key in ["title", "summary", "full_text"]:
        if key in item and item[key]:
            item[key] = preprocess_text(item[key])
    return item

def preprocess_articles(articles: list) -> list:
    return [preprocess_news_item(a) for a in articles]

# ============================
# WORD EMBEDDINGS - CBOW / SKIPGRAM
# ============================
def build_vocab(corpus):
    words = list(chain.from_iterable(corpus))
    vocab = list(set(words))
    word2idx = {w: i for i, w in enumerate(vocab)}
    idx2word = {i: w for w, i in word2idx.items()}
    return vocab, word2idx, idx2word

def make_cbow_data(corpus, word2idx, window_size=2):
    data = []
    for sentence in corpus:
        indices = [word2idx[w] for w in sentence]
        for i, target in enumerate(indices):
            context = [indices[j] for j in range(i-window_size, i+window_size+1) if j!=i and 0<=j<len(indices)]
            if context:
                data.append((context, target))
    return data

class CBOW(nn.Module):
    def __init__(self, vocab_size, embed_size):
        super(CBOW, self).__init__()
        self.embeddings = nn.Embedding(vocab_size, embed_size)
        self.linear = nn.Linear(embed_size, vocab_size)
    
    def forward(self, context_idxs):
        embeds = self.embeddings(context_idxs).mean(dim=1)
        out = self.linear(embeds)
        return out

def train_cbow(articles, embed_size=100, window_size=2, epochs=50, lr=0.01):
    corpus = []
    for a in articles:
        title_tokens = a.get('title', []) if isinstance(a.get('title', []), list) else []
        summary_tokens = a.get('summary', []) if isinstance(a.get('summary', []), list) else []
        full_text_tokens = a.get('full_text', []) if isinstance(a.get('full_text', []), list) else []
        corpus.append(title_tokens + summary_tokens + full_text_tokens)

    vocab, word2idx, idx2word = build_vocab(corpus)
    data = make_cbow_data(corpus, word2idx, window_size)

    model = CBOW(len(vocab), embed_size)
    loss_fn = nn.CrossEntropyLoss()
    optimizer = optim.SGD(model.parameters(), lr=lr)

    for epoch in range(epochs):
        total_loss = 0
        for context, target in data:
            context_tensor = torch.tensor([context], dtype=torch.long)
            target_tensor = torch.tensor([target], dtype=torch.long)
            optimizer.zero_grad()
            output = model(context_tensor)
            loss = loss_fn(output, target_tensor)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        if epoch % 10 == 0:
            print(f"CBOW Epoch {epoch}, Loss: {total_loss:.4f}")

    return model, word2idx, idx2word

def make_skipgram_data(corpus, word2idx, window_size=2):
    data = []
    for sentence in corpus:
        indices = [word2idx[w] for w in sentence]
        for i, target in enumerate(indices):
            for j in range(i-window_size, i+window_size+1):
                if j != i and 0 <= j < len(indices):
                    context = indices[j]
                    data.append((target, context))
    return data

class SkipGram(nn.Module):
    def __init__(self, vocab_size, embed_size):
        super(SkipGram, self).__init__()
        self.embeddings = nn.Embedding(vocab_size, embed_size)
        self.linear = nn.Linear(embed_size, vocab_size)
    
    def forward(self, target_idxs):
        embeds = self.embeddings(target_idxs)
        out = self.linear(embeds)
        return out

def train_skipgram(articles, embed_size=100, window_size=2, epochs=50, lr=0.01):
    corpus = []
    for a in articles:
        title_tokens = a.get('title', []) if isinstance(a.get('title', []), list) else []
        summary_tokens = a.get('summary', []) if isinstance(a.get('summary', []), list) else []
        full_text_tokens = a.get('full_text', []) if isinstance(a.get('full_text', []), list) else []
        corpus.append(title_tokens + summary_tokens + full_text_tokens)
    
    vocab, word2idx, idx2word = build_vocab(corpus)
    data = make_skipgram_data(corpus, word2idx, window_size)
    
    model = SkipGram(len(vocab), embed_size)
    loss_fn = nn.CrossEntropyLoss()
    optimizer = optim.SGD(model.parameters(), lr=lr)
    
    for epoch in range(epochs):
        total_loss = 0
        for target, context in data:
            target_tensor = torch.tensor([target], dtype=torch.long)
            context_tensor = torch.tensor([context], dtype=torch.long)
            optimizer.zero_grad()
            output = model(target_tensor)
            loss = loss_fn(output, context_tensor)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        if epoch % 10 == 0:
            print(f"SkipGram Epoch {epoch}, Loss: {total_loss:.4f}")
    
    return model, word2idx, idx2word

# ============================
# BERT EMBEDDINGS
# ============================
def get_bert_embeddings(articles: list, model_name="aubmindlab/bert-base-arabertv02"):
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name)
    
    embeddings = []
    for a in articles:
        title_tokens = a.get('title', []) if isinstance(a.get('title', []), list) else []
        summary_tokens = a.get('summary', []) if isinstance(a.get('summary', []), list) else []
        full_text_tokens = a.get('full_text', []) if isinstance(a.get('full_text', []), list) else []

        text = " ".join(title_tokens + summary_tokens + full_text_tokens)
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
        with torch.no_grad():
            outputs = model(**inputs)
        emb = outputs.last_hidden_state.mean(dim=1)
        embeddings.append(emb)
    return embeddings
