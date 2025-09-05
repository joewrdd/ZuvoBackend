import asyncio
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from sqlmodel import Session, select, and_
from sqlalchemy import text

from app.db.session import engine
from app.models.post_model import Post
from app.services.cohere_service import cohere_service
from app.services.redis_cache_service import redis_cache
from bot.shared.openrouter_service import openrouter_client

logger = logging.getLogger(__name__)


class EmbeddingProcessor:
    """Background service for generating and maintaining post embeddings and AI analysis"""
    
    def __init__(self):
        self.batch_size = 10  # Process posts in batches
        self.max_retries = 3
        self.retry_delay = 5  # seconds
    
    async def process_post_embeddings(self, limit: Optional[int] = None) -> Dict[str, Any]:
        """
        Process posts that don't have embeddings yet
        
        Args:
            limit: Maximum number of posts to process (None for all)
            
        Returns:
            Processing statistics
        """
        stats = {
            "processed": 0,
            "errors": 0,
            "skipped": 0,
            "start_time": datetime.utcnow(),
            "end_time": None
        }
        
        try:
            # Get posts without embeddings
            posts_to_process = await self._get_posts_needing_embeddings(limit)
            
            if not posts_to_process:
                logger.info("No posts need embedding processing")
                stats["end_time"] = datetime.utcnow()
                return stats
            
            logger.info(f"Processing embeddings for {len(posts_to_process)} posts")
            
            # Process in batches
            for i in range(0, len(posts_to_process), self.batch_size):
                batch = posts_to_process[i:i + self.batch_size]
                batch_stats = await self._process_post_batch(batch)
                
                stats["processed"] += batch_stats["processed"]
                stats["errors"] += batch_stats["errors"]
                stats["skipped"] += batch_stats["skipped"]
                
                # Small delay between batches to avoid overwhelming APIs
                if i + self.batch_size < len(posts_to_process):
                    await asyncio.sleep(1)
            
            stats["end_time"] = datetime.utcnow()
            logger.info(f"Embedding processing complete: {stats}")
            return stats
            
        except Exception as e:
            logger.error(f"Error in embedding processing: {str(e)}")
            stats["errors"] += 1
            stats["end_time"] = datetime.utcnow()
            return stats
    
    async def process_single_post(self, post_id: str) -> bool:
        """
        Process a single post for embeddings and AI analysis
        
        Args:
            post_id: Post UUID as string
            
        Returns:
            True if successful, False otherwise
        """
        try:
            with Session(engine) as db:
                post = db.get(Post, post_id)
                if not post:
                    logger.warning(f"Post {post_id} not found")
                    return False
                
                success = await self._process_post_embedding_and_analysis(db, post)
                return success
                
        except Exception as e:
            logger.error(f"Error processing single post {post_id}: {str(e)}")
            return False
    
    async def reprocess_low_quality_embeddings(self, quality_threshold: float = 0.3) -> Dict[str, Any]:
        """
        Reprocess posts with low quality scores
        
        Args:
            quality_threshold: Minimum quality score to keep
            
        Returns:
            Processing statistics
        """
        stats = {
            "processed": 0,
            "errors": 0,
            "skipped": 0,
            "start_time": datetime.utcnow(),
            "end_time": None
        }
        
        try:
            with Session(engine) as db:
                # Get posts with low quality scores
                query = select(Post).where(
                    and_(
                        Post.deleted_at.is_(None),
                        Post.ai_quality_score < quality_threshold,
                        Post.content_embedding.is_not(None)
                    )
                ).limit(100)  # Process up to 100 low-quality posts
                
                posts = db.exec(query).all()
                
                logger.info(f"Reprocessing {len(posts)} low-quality posts")
                
                for post in posts:
                    try:
                        success = await self._process_post_embedding_and_analysis(db, post)
                        if success:
                            stats["processed"] += 1
                        else:
                            stats["errors"] += 1
                    except Exception as e:
                        logger.error(f"Error reprocessing post {post.id}: {str(e)}")
                        stats["errors"] += 1
                
                stats["end_time"] = datetime.utcnow()
                return stats
                
        except Exception as e:
            logger.error(f"Error in reprocessing: {str(e)}")
            stats["errors"] += 1
            stats["end_time"] = datetime.utcnow()
            return stats
    
    async def _get_posts_needing_embeddings(self, limit: Optional[int] = None) -> List[Post]:
        """Get posts that need embedding generation"""
        try:
            with Session(engine) as db:
                query = select(Post).where(
                    and_(
                        Post.deleted_at.is_(None),
                        Post.content_embedding.is_(None),
                        Post.content.is_not(None),
                        Post.content != ""
                    )
                ).order_by(Post.created_at.desc())
                
                if limit:
                    query = query.limit(limit)
                
                posts = db.exec(query).all()
                return list(posts)
                
        except Exception as e:
            logger.error(f"Error getting posts needing embeddings: {str(e)}")
            return []
    
    async def _process_post_batch(self, posts: List[Post]) -> Dict[str, int]:
        """Process a batch of posts"""
        batch_stats = {"processed": 0, "errors": 0, "skipped": 0}
        
        try:
            # Extract content for batch embedding generation
            contents = []
            valid_posts = []
            
            for post in posts:
                if post.content and post.content.strip():
                    # Combine content with location for better context
                    full_content = post.content
                    if post.location:
                        full_content += f" Location: {post.location}"
                    
                    contents.append(full_content)
                    valid_posts.append(post)
                else:
                    batch_stats["skipped"] += 1
            
            if not contents:
                return batch_stats
            
            # Generate embeddings in batch
            embeddings = await cohere_service.generate_embeddings_batch(
                contents, 
                input_type="search_document"
            )
            
            # Process each post with its embedding
            with Session(engine) as db:
                for post, embedding in zip(valid_posts, embeddings):
                    try:
                        if embedding:
                            # Update post with embedding and AI analysis
                            success = await self._update_post_with_embedding(
                                db, post, embedding
                            )
                            if success:
                                batch_stats["processed"] += 1
                            else:
                                batch_stats["errors"] += 1
                        else:
                            logger.warning(f"No embedding generated for post {post.id}")
                            batch_stats["errors"] += 1
                            
                    except Exception as e:
                        logger.error(f"Error processing post {post.id} in batch: {str(e)}")
                        batch_stats["errors"] += 1
            
            return batch_stats
            
        except Exception as e:
            logger.error(f"Error processing post batch: {str(e)}")
            batch_stats["errors"] += len(posts)
            return batch_stats
    
    async def _process_post_embedding_and_analysis(self, db: Session, post: Post) -> bool:
        """Process a single post for embedding and AI analysis"""
        try:
            # Generate embedding
            full_content = post.content
            if post.location:
                full_content += f" Location: {post.location}"
            
            embedding = await cohere_service.generate_embedding(
                full_content, 
                input_type="search_document"
            )
            
            if not embedding:
                logger.warning(f"Failed to generate embedding for post {post.id}")
                return False
            
            # Update post with embedding and analysis
            return await self._update_post_with_embedding(db, post, embedding)
            
        except Exception as e:
            logger.error(f"Error processing post {post.id}: {str(e)}")
            return False
    
    async def _update_post_with_embedding(
        self, 
        db: Session, 
        post: Post, 
        embedding: List[float]
    ) -> bool:
        """Update post with embedding and AI analysis"""
        try:
            # Convert embedding to database format
            embedding_str = cohere_service.embedding_to_db_format(embedding)
            
            # Generate AI analysis
            ai_analysis = await self._generate_ai_analysis(post)
            
            # Update post
            post.content_embedding = embedding_str
            post.ai_categories = ai_analysis.get("categories", [])
            post.ai_sentiment_score = ai_analysis.get("sentiment_score", 0.0)
            post.ai_quality_score = ai_analysis.get("quality_score", 0.5)
            post.ai_authenticity_score = ai_analysis.get("authenticity_score", 0.5)
            post.embedding_generated_at = datetime.utcnow()
            
            db.add(post)
            db.commit()
            
            # Cache the embedding
            await redis_cache.cache_post_embedding(str(post.id), embedding)
            
            logger.debug(f"Updated post {post.id} with embedding and AI analysis")
            return True
            
        except Exception as e:
            logger.error(f"Error updating post {post.id}: {str(e)}")
            db.rollback()
            return False
    
    async def _generate_ai_analysis(self, post: Post) -> Dict[str, Any]:
        """Generate AI analysis for post content"""
        try:
            analysis_prompt = f"""
            Analyze this social media post and provide a JSON response:
            
            Post content: "{post.content}"
            Location: "{post.location or 'Not specified'}"
            Has media: {len(post.media_urls or []) > 0}
            
            Please provide analysis in this JSON format:
            {{
                "categories": ["travel", "lifestyle", "food", etc.],
                "sentiment_score": 0.5,
                "quality_score": 0.7,
                "authenticity_score": 0.8
            }}
            
            Categories should be from: travel, lifestyle, food, fashion, fitness, art, music, technology, business, home, health, entertainment, sports, education, other
            
            Sentiment score: -1.0 (very negative) to 1.0 (very positive)
            Quality score: 0.0 (low quality/spam) to 1.0 (high quality, detailed, informative)
            Authenticity score: 0.0 (generic/promotional) to 1.0 (authentic personal experience)
            
            Only respond with valid JSON.
            """
            
            response = openrouter_client.simple_chat(analysis_prompt)
            
            # Parse AI response
            import json
            
            # Clean response
            response = response.strip()
            if response.startswith("```json"):
                response = response.replace("```json", "").replace("```", "").strip()
            
            analysis = json.loads(response)
            
            # Validate and normalize scores
            analysis["sentiment_score"] = max(-1.0, min(1.0, analysis.get("sentiment_score", 0.0)))
            analysis["quality_score"] = max(0.0, min(1.0, analysis.get("quality_score", 0.5)))
            analysis["authenticity_score"] = max(0.0, min(1.0, analysis.get("authenticity_score", 0.5)))
            
            # Validate categories
            valid_categories = {
                "travel", "lifestyle", "food", "fashion", "fitness", "art", "music", 
                "technology", "business", "home", "health", "entertainment", "sports", 
                "education", "other"
            }
            categories = analysis.get("categories", [])
            analysis["categories"] = [cat for cat in categories if cat in valid_categories][:5]  # Max 5 categories
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error generating AI analysis: {str(e)}")
            # Return default analysis
            return {
                "categories": ["lifestyle"],
                "sentiment_score": 0.0,
                "quality_score": 0.5,
                "authenticity_score": 0.5
            }
    
    async def get_embedding_stats(self) -> Dict[str, Any]:
        """Get statistics about embedding processing"""
        try:
            with Session(engine) as db:
                # Total posts
                total_posts = db.exec(
                    select(Post).where(Post.deleted_at.is_(None))
                ).all()
                total_count = len(total_posts)
                
                # Posts with embeddings
                posts_with_embeddings = db.exec(
                    select(Post).where(
                        and_(
                            Post.deleted_at.is_(None),
                            Post.content_embedding.is_not(None)
                        )
                    )
                ).all()
                embedded_count = len(posts_with_embeddings)
                
                # Recent embeddings (last 24 hours)
                recent_embeddings = db.exec(
                    select(Post).where(
                        and_(
                            Post.deleted_at.is_(None),
                            Post.embedding_generated_at >= datetime.utcnow() - timedelta(days=1)
                        )
                    )
                ).all()
                recent_count = len(recent_embeddings)
                
                # Quality distribution
                quality_stats = db.exec(
                    text("""
                        SELECT 
                            AVG(ai_quality_score) as avg_quality,
                            AVG(ai_authenticity_score) as avg_authenticity,
                            AVG(ai_sentiment_score) as avg_sentiment,
                            COUNT(CASE WHEN ai_quality_score > 0.7 THEN 1 END) as high_quality_count
                        FROM post 
                        WHERE deleted_at IS NULL AND ai_quality_score IS NOT NULL
                    """)
                ).first()
                
                return {
                    "total_posts": total_count,
                    "posts_with_embeddings": embedded_count,
                    "embedding_coverage": embedded_count / max(total_count, 1),
                    "posts_needing_embeddings": total_count - embedded_count,
                    "recent_embeddings_24h": recent_count,
                    "average_quality_score": float(quality_stats.avg_quality or 0),
                    "average_authenticity_score": float(quality_stats.avg_authenticity or 0),
                    "average_sentiment_score": float(quality_stats.avg_sentiment or 0),
                    "high_quality_posts": int(quality_stats.high_quality_count or 0),
                    "cache_stats": await redis_cache.get_cache_stats()
                }
                
        except Exception as e:
            logger.error(f"Error getting embedding stats: {str(e)}")
            return {"error": str(e)}


# Global instance
embedding_processor = EmbeddingProcessor()


# CLI command functions for manual processing
async def process_all_embeddings():
    """Process all posts missing embeddings"""
    stats = await embedding_processor.process_post_embeddings()
    print(f"Embedding processing complete: {stats}")


async def process_recent_posts(days: int = 7):
    """Process recent posts for embeddings"""
    with Session(engine) as db:
        recent_posts = db.exec(
            select(Post).where(
                and_(
                    Post.deleted_at.is_(None),
                    Post.content_embedding.is_(None),
                    Post.created_at >= datetime.utcnow() - timedelta(days=days)
                )
            )
        ).all()
    
    stats = {"processed": 0, "errors": 0}
    for post in recent_posts:
        success = await embedding_processor.process_single_post(str(post.id))
        if success:
            stats["processed"] += 1
        else:
            stats["errors"] += 1
    
    print(f"Recent posts processing complete: {stats}")


if __name__ == "__main__":
    # For testing - run with: python -m app.services.embedding_processor
    import asyncio
    
    async def main():
        stats = await embedding_processor.get_embedding_stats()
        print("Embedding Statistics:")
        print(json.dumps(stats, indent=2))
        
        # Uncomment to process embeddings
        # await process_all_embeddings()
    
    asyncio.run(main())