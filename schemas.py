from pydantic import BaseModel
from typing import Optional, List


class UserCreate(BaseModel):
    username: str
    email: Optional[str]
    password: str
    gender: Optional[str]
    interested_in: Optional[str]
    age: Optional[int]
    bio: Optional[str]


class UserOut(BaseModel):
    id: int
    username: str
    email: Optional[str]
    gender: Optional[str]
    interested_in: Optional[str]
    age: Optional[int]
    bio: Optional[str]
    profile_image: Optional[str]

    class Config:
        orm_mode = True


class MemeCreate(BaseModel):
    title: Optional[str]
    category: Optional[str]


class MemeOut(BaseModel):
    id: int
    title: Optional[str]
    image_url: str
    category: Optional[str]

    class Config:
        orm_mode = True


class ReactionCreate(BaseModel):
    meme_id: int
    reaction: str  # 'like' or 'dislike'


class MatchOut(BaseModel):
    id: int
    user1_id: int
    user2_id: int
    match_score: float

    class Config:
        orm_mode = True


class MessageCreate(BaseModel):
    match_id: int
    message: str


class MessageOut(BaseModel):
    id: int
    match_id: int
    sender_id: int
    message: str
    created_at: str

    class Config:
        orm_mode = True