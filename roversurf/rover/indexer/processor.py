import re
import string
import os
import nltk
from nltk.corpus import stopwords
from nltk.stem import SnowballStemmer
from nltk.tokenize import word_tokenize

# Ensure NLTK data is downloaded
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')

try:
    nltk.data.find('tokenizers/punkt_tab')
except LookupError:
    nltk.download('punkt_tab')

try:
    nltk.data.find('corpora/stopwords')
except LookupError:
    nltk.download('stopwords')

class TextProcessor:
    def __init__(self, language='english'):
        self.language = language
        self.stemmer = SnowballStemmer(language)
        self.stop_words = set()
        # Load custom stopwords
        stopwords_path = "indexer/configs/stopwords.txt"
        if os.path.exists(stopwords_path):
            with open(stopwords_path, 'r', encoding='utf-8') as f:
                self.stop_words.update([line.strip() for line in f if line.strip()])
        else:
            try:
                self.stop_words.update(stopwords.words(language))
            except:
                pass
            
        # Add Turkish support if needed (SnowballStemmer supports turkish)
        if language == 'turkish':
            # NLTK might not have turkish stopwords in standard list depending on version, 
            # but let's assume standard or provide extraction.
            pass

    def process(self, text: str) -> list[str]:
        # Lowercase
        text = text.lower()
        
        # Remove punctuation (simple regex or string translate)
        text = text.translate(str.maketrans('', '', string.punctuation))
        
        # Tokenize
        tokens = word_tokenize(text)
        
        # Remove stopwords and stem
        processed = [
            self.stemmer.stem(word) 
            for word in tokens 
            if word not in self.stop_words and word.isalnum()
        ]
        
        return processed

    def extract_keywords(self, text: str, top_n: int = 10) -> list[tuple[str, int]]:
        from collections import Counter
        tokens = self.process(text)
        counter = Counter(tokens)
        return counter.most_common(top_n)
