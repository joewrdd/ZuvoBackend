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
from app.core.config import settings

post_router = APIRouter(
    prefix="/posts",
    tags=["posts"]
)

# =====================
# POST ENDPOINTS
# =====================

@post_router.post("/", response_model=PostRead)
def create_post(
    post_in: PostCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Create a new post"""
    try:
        post = post_crud.create(db, obj_in=post_in, user_id=current_user.id)
        
        # Trigger background embedding processing
        background_tasks.add_task(embedding_processor.process_single_post, str(post.id))
        
        # Add engagement data
        post_data = PostRead.model_validate(post)
        post_data.user = current_user
        post_data.like_count = 0
        post_data.comment_count = 0
        post_data.is_liked_by_user = False
        
        return post_data
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@post_router.get("/", response_model=List[PostRead])
def get_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user_id: Optional[uuid.UUID] = Query(None),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get posts with pagination and optional user filtering"""
    current_user_id = current_user.id if current_user else None
    posts = post_crud.get_multiple(db, current_user_id, user_id, skip, limit)
    
    # Enrich posts with engagement data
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


@post_router.get("/{post_id}", response_model=PostWithComments)
def get_post(
    post_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get a specific post with comments"""
    current_user_id = current_user.id if current_user else None
    post = post_crud.get(db, post_id, current_user_id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    # Get comments for the post
    comments = comment_crud.get_comment_tree(db, post_id)
    
    # Enrich post with engagement data
    post_data = PostWithComments.model_validate(post)
    post_data.user = post.user
    post_data.like_count = post_crud.get_like_count(db, post.id)
    post_data.comment_count = post_crud.get_comment_count(db, post.id)
    if current_user:
        post_data.is_liked_by_user = post_crud.is_liked_by_user(db, post.id, current_user.id)
    
    # Enrich comments with engagement data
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


@post_router.put("/{post_id}", response_model=PostRead)
def update_post(
    post_id: uuid.UUID,
    post_update: PostUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Update a post"""
    post = post_crud.get(db, post_id, current_user.id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit this post")
    
    updated_post = post_crud.update(db, db_obj=post, obj_in=post_update)
    
    # Add engagement data
    post_data = PostRead.model_validate(updated_post)
    post_data.user = current_user
    post_data.like_count = post_crud.get_like_count(db, updated_post.id)
    post_data.comment_count = post_crud.get_comment_count(db, updated_post.id)
    post_data.is_liked_by_user = post_crud.is_liked_by_user(db, updated_post.id, current_user.id)
    
    return post_data


@post_router.delete("/{post_id}")
def delete_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Delete a post"""
    post = post_crud.get(db, post_id, current_user.id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this post")
    
    success = post_crud.remove(db, post_id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete post")
    
    return {"message": "Post deleted successfully"}


@post_router.get("/{post_id}/share", response_model=PostShareResponse)
def get_share_link(
    post_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Generate a shareable link for a post"""
    current_user_id = current_user.id if current_user else None
    post = post_crud.get(db, post_id, current_user_id)
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    
    # Generate the share URL
    share_url = f"{settings.FRONTEND_HOST}/post/{post_id}"
    
    # Create a preview title (truncate content if too long)
    content_preview = post.content[:100] + "..." if len(post.content) > 100 else post.content
    title = f"Post by @{post.user.username}"
    
    # Create description
    description = content_preview
    
    # Get author name
    author = f"{post.user.first_name} {post.user.last_name}".strip() or post.user.username
    
    # Get preview image (first image from media_urls if available)
    preview_image = None
    if post.media_urls and len(post.media_urls) > 0:
        # Find first image URL (basic check for image extensions)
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


# =====================
# COMMENT ENDPOINTS
# =====================

@post_router.post("/{post_id}/comments", response_model=CommentRead)
def create_comment(
    post_id: uuid.UUID,
    comment_in: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Create a new comment on a post"""
    # Verify the post_id matches
    if comment_in.post_id != post_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Post ID mismatch")
    
    try:
        comment = comment_crud.create(db, obj_in=comment_in, user_id=current_user.id)
        
        # Add engagement data
        comment_data = CommentRead.model_validate(comment)
        comment_data.user = current_user
        comment_data.like_count = 0
        comment_data.is_liked_by_user = False
        
        return comment_data
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@post_router.get("/{post_id}/comments", response_model=List[CommentRead])
def get_post_comments(
    post_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get comments for a specific post"""
    comments = comment_crud.get_by_post(db, post_id, skip, limit, include_replies=False)
    
    # Enrich comments with engagement data
    enriched_comments = []
    for comment in comments:
        comment_data = CommentRead.model_validate(comment)
        comment_data.user = comment.user
        comment_data.like_count = comment_crud.get_like_count(db, comment.id)
        if current_user:
            comment_data.is_liked_by_user = comment_crud.is_liked_by_user(db, comment.id, current_user.id)
        
        # Get replies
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


@post_router.put("/comments/{comment_id}", response_model=CommentRead)
def update_comment(
    comment_id: uuid.UUID,
    comment_update: CommentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Update a comment"""
    comment = comment_crud.get(db, comment_id)
    
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    
    if not comment_crud.can_edit_comment(comment, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit this comment")
    
    updated_comment = comment_crud.update(db, db_obj=comment, obj_in=comment_update)
    
    # Add engagement data
    comment_data = CommentRead.model_validate(updated_comment)
    comment_data.user = current_user
    comment_data.like_count = comment_crud.get_like_count(db, updated_comment.id)
    comment_data.is_liked_by_user = comment_crud.is_liked_by_user(db, updated_comment.id, current_user.id)
    
    return comment_data


@post_router.delete("/comments/{comment_id}")
def delete_comment(
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Delete a comment"""
    comment = comment_crud.get(db, comment_id)
    
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    
    if not comment_crud.can_delete_comment(comment, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this comment")
    
    success = comment_crud.remove(db, comment_id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete comment")
    
    return {"message": "Comment deleted successfully"}


# =====================
# LIKE ENDPOINTS
# =====================

@post_router.post("/{post_id}/like", response_model=LikeResponse)
def toggle_post_like(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Toggle like on a post"""
    try:
        is_liked, like_count = like_crud.toggle_like(
            db, post_id, LikeableType.POST, current_user.id
        )
        
        action = "liked" if is_liked else "unliked"
        message = f"Post {action} successfully"
        
        return LikeResponse(
            success=True,
            message=message,
            is_liked=is_liked,
            like_count=like_count
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@post_router.post("/comments/{comment_id}/like", response_model=LikeResponse)
def toggle_comment_like(
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Toggle like on a comment"""
    try:
        is_liked, like_count = like_crud.toggle_like(
            db, comment_id, LikeableType.COMMENT, current_user.id
        )
        
        action = "liked" if is_liked else "unliked"
        message = f"Comment {action} successfully"
        
        return LikeResponse(
            success=True,
            message=message,
            is_liked=is_liked,
            like_count=like_count
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) 