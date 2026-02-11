"""
Share Router - endpoints for creating and viewing shared conversation links.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import List, Optional
import uuid

from app.database import get_db
from app.models.user import User
from app.models.shared_conversation import SharedConversation
from app.utils.jwt import get_current_user

router = APIRouter(prefix="/share", tags=["Share"])


# ============== Request/Response Models ==============

class ShareMessage(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None
    products: Optional[List[dict]] = None
    error: Optional[bool] = None
    details: Optional[str] = None
    clarification: Optional[dict] = None
    
    class Config:
        extra = "ignore"


class ShareEntireConversationRequest(BaseModel):
    messages: List[ShareMessage]
    preview: Optional[str] = None


class ShareSingleMessageRequest(BaseModel):
    messages: List[ShareMessage]  # The user+AI message pair to share
    message_index: int  # Which conversation pair was selected
    preview: Optional[str] = None


class ShareResponse(BaseModel):
    token: str
    share_url: str


class SharedConversationResponse(BaseModel):
    messages: List[dict]
    share_type: str
    preview: Optional[str] = None
    created_at: Optional[str] = None


# ============== Endpoints ==============

@router.post("/conversation", response_model=ShareResponse)
async def share_entire_conversation(
    request: ShareEntireConversationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a shareable link for an entire conversation."""
    try:
        token = str(uuid.uuid4())
        user_id = str(current_user.id)
    
        # Build preview from first user message if not provided
        preview = request.preview
        if not preview:
            first_user_msg = next((m for m in request.messages if m.role == "user"), None)
            if first_user_msg:
                preview = first_user_msg.content[:100]
    
        # Serialize messages, ensuring products are preserved
        serialized_messages = []
        for m in request.messages:
            msg_dict = m.model_dump(exclude_none=False)
            print(f"[SHARE DEBUG] role={msg_dict.get('role')}, products_count={len(msg_dict.get('products') or [])}")
            serialized_messages.append(msg_dict)
    
        shared = SharedConversation(
            token=token,
            user_id=user_id,
            share_type="entire",
            messages=serialized_messages,
            preview=preview,
        )
        db.add(shared)
        await db.commit()
    
        return ShareResponse(
            token=token,
            share_url=f"/shared/{token}",
        )
    except Exception as e:
        import traceback
        print(f"Error creating share link: {e}")
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create share link: {str(e)}"
        )


@router.post("/message", response_model=ShareResponse)
async def share_single_message(
    request: ShareSingleMessageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a shareable link for a single conversation message pair."""
    try:
        token = str(uuid.uuid4())
        user_id = str(current_user.id)
    
        # Build preview from user message
        preview = request.preview
        if not preview and request.messages:
            first_user_msg = next((m for m in request.messages if m.role == "user"), None)
            if first_user_msg:
                preview = first_user_msg.content[:100]
    
        shared = SharedConversation(
            token=token,
            user_id=user_id,
            share_type="single",
            messages=[m.model_dump() for m in request.messages],
            preview=preview,
            message_index=request.message_index,
        )
        db.add(shared)
        await db.commit()
    
        return ShareResponse(
            token=token,
            share_url=f"/shared/{token}",
        )
    except Exception as e:
        import traceback
        print(f"Error creating single message share link: {e}")
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create share link: {str(e)}"
        )


@router.get("/{token}", response_model=SharedConversationResponse)
async def get_shared_conversation(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    """Get a shared conversation by its token. This is a PUBLIC endpoint (no auth required)."""
    result = await db.execute(
        select(SharedConversation).where(SharedConversation.token == token)
    )
    shared = result.scalar_one_or_none()

    if not shared:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared conversation not found",
        )

    return SharedConversationResponse(
        messages=shared.messages or [],
        share_type=shared.share_type,
        preview=shared.preview,
        created_at=shared.created_at.isoformat() if shared.created_at else None,
    )
