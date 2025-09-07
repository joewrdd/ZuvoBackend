import cohere
import logging
from typing import List, Optional, Dict, Any
from app.core.config import settings

logger = logging.getLogger(__name__)


class CohereEmbeddingService:
    """Service For Generating Embeddings Using Cohere's embed-english-v3.0 model"""
    
    def __init__(self):
        self.client = cohere.Client(api_key=settings.COHERE_API)
        self.model = settings.COHERE_MODEL
        self.dimensions = 1024  
    
    async def generate_embedding(self, text: str, input_type: str = "search_document") -> Optional[List[float]]:
        """
        Generate Embedding For A Single Text
        
        Args:
            text: Text to embed
            input_type: Type of input for Cohere API ("search_document", "search_query", "classification", "clustering")
            
        Returns:
            List of floats representing the embedding, or None if error
        """
        try:
            # --- Clean And Truncate Text If Too Long ---
            cleaned_text = self._clean_text(text)
            
            if not cleaned_text.strip():
                logger.warning("Empty text provided for embedding")
                return None
            
            response = self.client.embed(
                texts=[cleaned_text],
                model=self.model,
                input_type=input_type,
                truncate="END"  # --- Truncate From End If Text Is Too Long ---
            )
            
            if response.embeddings and len(response.embeddings) > 0:
                return response.embeddings[0]
            else:
                logger.error("No embeddings returned from Cohere API")
                return None
                
        except Exception as e:
            logger.error(f"Error generating embedding: {str(e)}")
            return None
    
    async def generate_embeddings_batch(self, texts: List[str], input_type: str = "search_document") -> List[Optional[List[float]]]:
        """
        Generate Embeddings For Multiple Texts In A Batch
        
        Args:
            texts: List of texts to embed
            input_type: Type of input for Cohere API
            
        Returns:
            List of embeddings (each can be None if error occurred for that text)
        """
        try:
            # --- Clean All Texts ---
            cleaned_texts = [self._clean_text(text) for text in texts]
            
            # --- Filter Out Empty Texts But Keep Track Of Original Positions ---
            non_empty_texts = []
            text_indices = []
            
            for i, text in enumerate(cleaned_texts):
                if text.strip():
                    non_empty_texts.append(text)
                    text_indices.append(i)
            
            if not non_empty_texts:
                logger.warning("No valid texts provided for batch embedding")
                return [None] * len(texts)
            
            # --- Generate Embeddings For Non-Empty Texts ---
            response = self.client.embed(
                texts=non_empty_texts,
                model=self.model,
                input_type=input_type,
                truncate="END"
            )
            
            # --- Reconstruct Result List With None For Empty Texts ---
            result = [None] * len(texts)
            for i, embedding_idx in enumerate(text_indices):
                if i < len(response.embeddings):
                    result[embedding_idx] = response.embeddings[i]
            
            return result
            
        except Exception as e:
            logger.error(f"Error generating batch embeddings: {str(e)}")
            return [None] * len(texts)
    
    def _clean_text(self, text: str, max_length: int = 2000) -> str:
        """
        Clean And Prepare Text For Embedding
        
        Args:
            text: Raw text to clean
            max_length: Maximum character length (Cohere has token limits)
            
        Returns:
            Cleaned text
        """
        if not text:
            return ""
        
        # --- Remove Excessive Whitespace And Newlines ---
        cleaned = " ".join(text.split())
        
        # --- Truncate If Too Long ---
        if len(cleaned) > max_length:
            cleaned = cleaned[:max_length].rsplit(" ", 1)[0]  # Cut at word boundary
        
        return cleaned
    
    def calculate_similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        """
        Calculate Cosine Similarity Between Two Embeddings
        
        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector
            
        Returns:
            Cosine similarity score between -1 and 1
        """
        try:
            import numpy as np
            
            # --- Convert To Numpy Arrays ---
            vec1 = np.array(embedding1)
            vec2 = np.array(embedding2)
            
            # --- Calculate Cosine Similarity ---
            dot_product = np.dot(vec1, vec2)
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            return dot_product / (norm1 * norm2)
            
        except Exception as e:
            logger.error(f"Error calculating similarity: {str(e)}")
            return 0.0
    
    def embedding_to_db_format(self, embedding: List[float]) -> str:
        """
        Convert Embedding List To Database-Friendly String Format For Pgvector
        
        Args:
            embedding: List of float values
            
        Returns:
            String representation suitable for pgvector storage
        """
        try:
            # --- Convert To String Format That Pgvector Expects: "[1.0,2.0,3.0,...]" ---
            return "[" + ",".join(map(str, embedding)) + "]"
        except Exception as e:
            logger.error(f"Error converting embedding to DB format: {str(e)}")
            return "[]"
    
    def embedding_from_db_format(self, db_embedding: str) -> Optional[List[float]]:
        """
        Convert Database String Format Back To Embedding List
        
        Args:
            db_embedding: String representation from database
            
        Returns:
            List of float values, or None if error
        """
        try:
            import json
            
            if not db_embedding or db_embedding == "[]":
                return None
            
            # --- Parse The String As JSON Array ---
            embedding = json.loads(db_embedding)
            return [float(x) for x in embedding]
            
        except Exception as e:
            logger.error(f"Error parsing embedding from DB format: {str(e)}")
            return None


cohere_service = CohereEmbeddingService()