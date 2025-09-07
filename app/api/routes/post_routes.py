import uuid
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.models.post_model import Post
from app.models.comment_model import Comment
from app.models.like_model import LikeableType
from app.schemas.post_schema import PostCreate, PostRead, PostUpdate, PostWithComments, PostShareResponse
from app.schemas.comment_schema import CommentCreate, CommentRead, CommentUpdate
from app.schemas.like_schema import LikeResponse
from app.services.post_service import post_crud
from app.services.comment_service import comment_crud
from app.services.like_service import like_crud
from app.services.embedding_processor import embedding_processor
from app.services.rate_limiter import rate_limiter
from app.core.config import settings

post_router = APIRouter(
    prefix="/posts",
    tags=["posts"]
)

# --- Create A New Post ---
@post_router.post("/", response_model=PostRead)
async def create_post(
    post_in: PostCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Create A New Post"""
    # Check rate limit
    rate_limited, rate_info = await rate_limiter.check_api_rate_limit(current_user.id, 'post_creation')
    if rate_limited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limited. Try again in {rate_info['retry_after']} seconds"
        )
    
    try:
        post = post_crud.create(db, obj_in=post_in, user_id=current_user.id)
        
        # --- Trigger Background Embedding Processing ---
        background_tasks.add_task(embedding_processor.process_single_post, str(post.id))
        
        # --- Add Engagement Data ---
        post_data = PostRead.model_validate(post)
        post_data.user = current_user
        post_data.like_count = 0
        post_data.comment_count = 0
        post_data.is_liked_by_user = False
        
        return post_data
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- Get Posts With Pagination And Optional User Filtering ---
@post_router.get("/", response_model=List[PostRead])
def get_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user_id: Optional[uuid.UUID] = Query(None),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Posts With Pagination And Optional User Filtering"""
    current_user_id = current_user.id if current_user else None
    posts = post_crud.get_multiple(db, current_user_id, user_id, skip, limit)
    
    # --- Enrich Posts With Engagement Data ---
    enriched_posts = []
    for post in posts:
        post_data = PostRead.model_validate(post)
        post_data.user = post.user
        post_data.like_count = post_crud.get_like_count(db, post.id)
        post_data.comment_count = post_crud.get_comment_count(db, post.id)
        if current_user:
            post_data.is_liked_by_user = post_crud.is_liked_by_user(db, post.id, current_user.id)
        
        enriched_posts.append(post_data)
    
    return enriched_posts


# --- Get A Specific Post With Comments ---
@post_router.get("/{post_id}", response_model=PostWithComments)
def get_post(
    post_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get A Specific Post With Comments"""
    current_user_id = current_user.id if current_user else None
    post = post_crud.get(db, post_id, current_user_id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    # --- Get Comments For The Post ---
    comments = comment_crud.get_comment_tree(db, post_id)
    
    # --- Enrich Post With Engagement Data ---
    post_data = PostWithComments.model_validate(post)
    post_data.user = post.user
    post_data.like_count = post_crud.get_like_count(db, post.id)
    post_data.comment_count = post_crud.get_comment_count(db, post.id)
    if current_user:
        post_data.is_liked_by_user = post_crud.is_liked_by_user(db, post.id, current_user.id)
    
    # --- Enrich Comments With Engagement Data ---
    enriched_comments = []
    for comment in comments:
        comment_data = CommentRead.model_validate(comment)
        comment_data.user = comment.user
        comment_data.like_count = comment_crud.get_like_count(db, comment.id)
        if current_user:
            comment_data.is_liked_by_user = comment_crud.is_liked_by_user(db, comment.id, current_user.id)
        enriched_comments.append(comment_data)
    
    post_data.comments = enriched_comments
    return post_data


# --- Update A Post ---
@post_router.put("/{post_id}", response_model=PostRead)
def update_post(
    post_id: uuid.UUID,
    post_update: PostUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Update A Post"""
    post = post_crud.get(db, post_id, current_user.id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit this post")
    
    updated_post = post_crud.update(db, db_obj=post, obj_in=post_update)
    
    # --- Add Engagement Data ---
    post_data = PostRead.model_validate(updated_post)
    post_data.user = current_user
    post_data.like_count = post_crud.get_like_count(db, updated_post.id)
    post_data.comment_count = post_crud.get_comment_count(db, updated_post.id)
    post_data.is_liked_by_user = post_crud.is_liked_by_user(db, updated_post.id, current_user.id)
    
    return post_data


# --- Delete A Post ---
@post_router.delete("/{post_id}")
def delete_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Delete A Post"""
    post = post_crud.get(db, post_id, current_user.id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this post")
    
    success = post_crud.remove(db, post_id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete post")
    
    return {"message": "Post deleted successfully"}


# --- Generate A Shareable Link For A Post ---
@post_router.get("/{post_id}/share", response_model=PostShareResponse)
def get_share_link(
    post_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Generate A Shareable Link For A Post"""
    current_user_id = current_user.id if current_user else None
    post = post_crud.get(db, post_id, current_user_id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    # --- Generate The Share URL ---
    share_url = f"{settings.FRONTEND_HOST}/post/{post_id}"
    
    # --- Create A Preview Title (Truncate Content If Too Long) ---
    content_preview = post.content[:100] + "..." if len(post.content) > 100 else post.content
    title = f"Post by @{post.user.username}"
    
    # --- Create Description ---
    description = content_preview
    
    # --- Get Author Name ---
    author = f"{post.user.first_name} {post.user.last_name}".strip() or post.user.username
    
    # --- Get Preview Image (First Image From Media URLs If Available) ---
    preview_image = None
    if post.media_urls and len(post.media_urls) > 0:
        # --- Find First Image URL (Basic Check For Image Extensions) ---
        for url in post.media_urls:
            if any(url.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']):
                preview_image = url
                break
    
    return PostShareResponse(
        post_id=post_id,
        share_url=share_url,
        title=title,
        description=description,
        author=author,
        created_at=post.created_at,
        preview_image=preview_image
    )


# --- Create A New Comment On A Post ---
@post_router.post("/{post_id}/comments", response_model=CommentRead)
async def create_comment(
    post_id: uuid.UUID,
    comment_in: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Create A New Comment On A Post"""
    # --- Check Rate Limit ---
    rate_limited, rate_info = await rate_limiter.check_api_rate_limit(current_user.id, 'comment_creation')
    if rate_limited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many comments. Try again in {rate_info['retry_after']} seconds"
        )
    
    # --- Verify The Post ID Matches ---
    if comment_in.post_id != post_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Post ID mismatch")
    
    try:
        comment = comment_crud.create(db, obj_in=comment_in, user_id=current_user.id)
        
        # --- Add Engagement Data ---
        comment_data = CommentRead.model_validate(comment)
        comment_data.user = current_user
        comment_data.like_count = 0
        comment_data.is_liked_by_user = False
        
        return comment_data
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- Get Comments For A Specific Post ---
@post_router.get("/{post_id}/comments", response_model=List[CommentRead])
def get_post_comments(
    post_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Comments For A Specific Post"""
    comments = comment_crud.get_by_post(db, post_id, skip, limit, include_replies=False)
    
    # --- Enrich Comments With Engagement Data ---
    enriched_comments = []
    for comment in comments:
        comment_data = CommentRead.model_validate(comment)
        comment_data.user = comment.user
        comment_data.like_count = comment_crud.get_like_count(db, comment.id)
        if current_user:
            comment_data.is_liked_by_user = comment_crud.is_liked_by_user(db, comment.id, current_user.id)
        
        # --- Get Replies ---
        replies = comment_crud.get_replies(db, comment.id)
        enriched_replies = []
        for reply in replies:
            reply_data = CommentRead.model_validate(reply)
            reply_data.user = reply.user
            reply_data.like_count = comment_crud.get_like_count(db, reply.id)
            if current_user:
                reply_data.is_liked_by_user = comment_crud.is_liked_by_user(db, reply.id, current_user.id)
            enriched_replies.append(reply_data)
        
        comment_data.replies = enriched_replies
        enriched_comments.append(comment_data)
    
    return enriched_comments


# --- Update A Comment ---
@post_router.put("/comments/{comment_id}", response_model=CommentRead)
def update_comment(
    comment_id: uuid.UUID,
    comment_update: CommentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Update A Comment"""
    comment = comment_crud.get(db, comment_id)
    
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    
    if not comment_crud.can_edit_comment(comment, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit this comment")
    
    updated_comment = comment_crud.update(db, db_obj=comment, obj_in=comment_update)
    
    # --- Add Engagement Data ---
    comment_data = CommentRead.model_validate(updated_comment)
    comment_data.user = current_user
    comment_data.like_count = comment_crud.get_like_count(db, updated_comment.id)
    comment_data.is_liked_by_user = comment_crud.is_liked_by_user(db, updated_comment.id, current_user.id)
    
    return comment_data


# --- Delete A Comment ---
@post_router.delete("/comments/{comment_id}")
def delete_comment(
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Delete A Comment"""
    comment = comment_crud.get(db, comment_id)
    
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    
    if not comment_crud.can_delete_comment(comment, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this comment")
    
    success = comment_crud.remove(db, comment_id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete comment")
    
    return {"message": "Comment deleted successfully"}


# --- Toggle Like On A Post ---
@post_router.post("/{post_id}/like", response_model=LikeResponse)
async def toggle_post_like(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Toggle Like On A Post"""
    # --- Check Rate Limit ---
    rate_limited, rate_info = await rate_limiter.check_api_rate_limit(current_user.id, 'like_actions')
    if rate_limited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many like actions. Try again in {rate_info['retry_after']} seconds"
        )
    
    try:
        is_liked, like_count = like_crud.toggle_like(
            db, post_id, LikeableType.POST, current_user.id
        )
        
        action = "Liked" if is_liked else "Unliked"
        message = f"Post {action} successfully"
        
        return LikeResponse(
            success=True,
            message=message,
            is_liked=is_liked,
            like_count=like_count
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# --- Toggle Like On A Comment ---
@post_router.post("/comments/{comment_id}/like", response_model=LikeResponse)
def toggle_comment_like(
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Toggle Like On A Comment"""
    try:
        is_liked, like_count = like_crud.toggle_like(
            db, comment_id, LikeableType.COMMENT, current_user.id
        )
        
        action = "Liked" if is_liked else "Unliked"
        message = f"Comment {action} successfully"
        
        return LikeResponse(
            success=True,
            message=message,
            is_liked=is_liked,
            like_count=like_count
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) 