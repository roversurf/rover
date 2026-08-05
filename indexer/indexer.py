from .processor import TextProcessor
import logging

logger = logging.getLogger(__name__)

class Indexer:
    def __init__(self):
        self.processor = TextProcessor(language='english') # Default to English for now, can detect language later
        # In-memory index for batching before DB insert
        # word -> {page_id: frequency}
        self.inverted_index = {} 
        self.page_metadata = {} # page_id -> metadata

    def add_document(self, page_id: int, text: str, title: str, url: str):
        tokens = self.processor.process(text)
        
        # Basic Frequency Count
        term_freq = {}
        for token in tokens:
            term_freq[token] = term_freq.get(token, 0) + 1
            
        # Update Inverted Index
        for token, freq in term_freq.items():
            if token not in self.inverted_index:
                self.inverted_index[token] = []
            self.inverted_index[token].append((page_id, freq))
            
        self.page_metadata[page_id] = {
            "title": title,
            "url": url,
            "token_count": len(tokens)
        }
        
    def search(self, query: str) -> list[dict]:
        """
        Simple in-memory search for testing.
        """
        query_tokens = self.processor.process(query)
        if not query_tokens:
            return []
            
        # Naive: Find documents containing all query tokens (AND)
        # or at least one (OR). Let's do OR with ranking.
        doc_scores = {}
        
        for token in query_tokens:
            if token in self.inverted_index:
                for page_id, freq in self.inverted_index[token]:
                    doc_scores[page_id] = doc_scores.get(page_id, 0) + freq
                    
        # Sort by score
        ranked_docs = sorted(doc_scores.items(), key=lambda x: x[1], reverse=True)
        
        results = []
        for page_id, score in ranked_docs:
            meta = self.page_metadata.get(page_id)
            if meta:
                results.append({
                    "title": meta['title'],
                    "url": meta['url'],
                    "score": score
                })
        return results
