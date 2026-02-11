"""
SharedConversation Model for shareable conversation links.
"""

from sqlalchemy import Column, String, JSON, DateTime, ForeignKey, Text, Integer
from sqlalchemy.sql import func
from app.database import Base


class SharedConversation(Base):
    """Model for storing shared conversation links."""
    __tablename__ = "shared_conversations"

    token = Column(String, primary_key=True, index=True)  # UUID share token
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    share_type = Column(String, nullable=False)  # 'entire' or 'single'
    messages = Column(JSON, nullable=False, default=list)  # The conversation messages
    preview = Column(Text, nullable=True)  # Preview text
    message_index = Column(Integer, nullable=True)  # For single message shares
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self):
        return f"<SharedConversation {self.token} type={self.share_type}>"
