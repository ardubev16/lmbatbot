from datetime import datetime

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON


class Base(DeclarativeBase):
    pass


class TagGroup(Base):
    __tablename__ = "tag_groups"

    chat_id: Mapped[int] = mapped_column(primary_key=True)
    group_name: Mapped[str] = mapped_column(primary_key=True)
    tags: Mapped[list[str]] = mapped_column(JSON)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    chat_id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(primary_key=True)
    # NOTE: SQLite drops the timezone, values are always UTC
    sent_at: Mapped[datetime] = mapped_column(index=True)
    sender: Mapped[str]
    text: Mapped[str]
