# backend/app/services/preprocessing_service.py
import re, html
import nltk
from bs4 import BeautifulSoup
from nltk.corpus import stopwords, wordnet
from nltk.tokenize import word_tokenize
from nltk.stem import WordNetLemmatizer
import contractions
from num2words import num2words
from unidecode import unidecode

# Make sure NLTK data is available
def setup_nltk():
    for pkg in ['punkt', 'stopwords', 'wordnet', 'omw-1.4']:
        try:
            nltk.data.find(f'corpora/{pkg}')
        except LookupError:
            nltk.download(pkg, quiet=True)

setup_nltk()

# Constants
SPELLING_MAP = {
    "colour": "color", "favour": "favor", "honour": "honor",
    "labour": "labor", "organise": "organize", "realise": "realize",
    "analyse": "analyze", "travelling": "traveling", "cancelled": "canceled"
}

IMPORTANT_NAMES = {"US", "UK", "EU", "UN", "WHO", "NATO", "IMF", "G7", "G20"}

class NewsPreprocessor:
    def __init__(self, keep_years=True):
        self.lemmatizer = WordNetLemmatizer()
        self.stop_words = set(stopwords.words('english')) - {"not", "no", "nor"}
        self.keep_years = keep_years

    def clean_text(self, text: str) -> str:
        if not isinstance(text, str): return ""
        text = BeautifulSoup(text, "html.parser").get_text()
        text = re.sub(r'[^\x00-\x7F]+', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def normalize_text(self, text: str) -> str:
        text = contractions.fix(text)
        text = unidecode(text)
        for uk, us in SPELLING_MAP.items():
            text = re.sub(rf"\b{uk}\b", us, text, flags=re.IGNORECASE)
        return text

    def tokenize_and_lemmatize(self, text: str):
        tokens = word_tokenize(text)
        final_tokens = []
        for t in tokens:
            if t.isupper() or t in IMPORTANT_NAMES:
                final_tokens.append(t)
            elif t.isalpha() and t.lower() not in self.stop_words and len(t) > 2:
                pos = nltk.pos_tag([t])[0][1]
                wn_pos = (
                    wordnet.ADJ if pos.startswith('J')
                    else wordnet.VERB if pos.startswith('V')
                    else wordnet.NOUN if pos.startswith('N')
                    else wordnet.ADV if pos.startswith('R')
                    else wordnet.NOUN
                )
                final_tokens.append(self.lemmatizer.lemmatize(t.lower(), wn_pos))
        return final_tokens

    def preprocess(self, text: str) -> dict:
        cleaned = self.clean_text(text)
        normalized = self.normalize_text(cleaned)
        tokens = self.tokenize_and_lemmatize(normalized)
        final_text = " ".join(tokens)
        return {"cleaned": cleaned, "final_text": final_text, "tokens": tokens}
