from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Float, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime

from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, nullable=False)
    email = Column(String, unique=True, nullable=True)
    password = Column(String, nullable=False)
    gender = Column(String, nullable=True)
    interested_in = Column(String, nullable=True)
    age = Column(Integer, nullable=True)
    bio = Column(String, nullable=True)
    profile_image = Column(String, nullable=True)
    is_admin = Column(Integer, default=0)

    reactions = relationship("Reaction", back_populates="user")
    messages = relationship("Message", back_populates="sender")


class Meme(Base):
    __tablename__ = "memes"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=True)
    image_url = Column(String, nullable=False)
    category = Column(String, nullable=True)

    reactions = relationship("Reaction", back_populates="meme")


class Reaction(Base):
    __tablename__ = "reactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    meme_id = Column(Integer, ForeignKey("memes.id"), nullable=False)
    reaction = Column(String, nullable=False)  # 'like' or 'dislike'
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="reactions")
    meme = relationship("Meme", back_populates="reactions")


class Match(Base):
    __tablename__ = "matches"

    id = Column(Integer, primary_key=True, index=True)
    user1_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    user2_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    match_score = Column(Float, nullable=False)

    __table_args__ = (
        UniqueConstraint("user1_id", "user2_id", name="unique_pair"),
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    message = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    sender = relationship("User", back_populates="messages")