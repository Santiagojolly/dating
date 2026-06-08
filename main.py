from fastapi import FastAPI, Request, Form, Cookie, Depends, UploadFile, File, HTTPException, status, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from database import Base, engine, SessionLocal
from models import User, Meme, Reaction, Match, Message
from auth import hash_password, verify_password, create_access_token, verify_token
from s3_utils import upload_fileobj

from sqlalchemy.orm import Session
from typing import List, Dict
import io
import json
from database import SessionLocal

# Create Database Tables
Base.metadata.create_all(bind=engine)

app = FastAPI()

# Mount static
app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates
templates = Jinja2Templates(directory="templates")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(access_token: str = Cookie(None), access_token_v2: str = Cookie(None), db: Session = Depends(get_db)):
    # Prefer the newer cookie name; fall back to the old one for backward compatibility.
    token = access_token_v2 or access_token
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    username = verify_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


# -----------------------------
# Pages
# -----------------------------
@app.get("/")
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")


@app.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(request=request, name="registers.html")


# -----------------------------
# Register
# -----------------------------
@app.post("/register")
def register_user(
    username: str = Form(...),
    password: str = Form(...),
    email: str = Form(None),
    gender: str = Form(None),
    age: int = Form(None),
    bio: str = Form(None),
    db: Session = Depends(get_db)
):
    if not username or not password:
        return HTMLResponse(content="Username and password required", status_code=400)

    # Only check email uniqueness when an email was provided.
    # If email is None, comparing against it in SQL can match rows where email IS NULL,
    # causing false positives. So split the query depending on whether email was provided.
    if email:
        existing = db.query(User).filter((User.username == username) | (User.email == email)).first()
    else:
        existing = db.query(User).filter(User.username == username).first()
    if existing:
        return HTMLResponse(content="User already exists", status_code=400)

    hashed = hash_password(password)
    user = User(username=username, password=hashed, email=email, gender=gender, age=age, bio=bio)
    db.add(user)
    db.commit()

    return RedirectResponse(url='/', status_code=302)


# -----------------------------
# Login
# -----------------------------
@app.post("/login")
def login_user(username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()
    if not user:
        return HTMLResponse(content="Invalid credentials", status_code=400)

    if not verify_password(password, user.password):
        return HTMLResponse(content="Invalid credentials", status_code=400)

    token = create_access_token({"sub": user.username})
    resp = RedirectResponse(url='/dashboard', status_code=302)
    # Set a new cookie name to avoid collisions with stale cookies in the browser.
    resp.delete_cookie('access_token')
    resp.delete_cookie('access_token_v2')
    resp.set_cookie(
        key='access_token_v2',
        value=token,
        httponly=True,
        path='/',
        samesite='lax'
    )
    return resp


# -----------------------------
# Dashboard
# -----------------------------
@app.get("/dashboard")
def dashboard(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "request": request,
            "username": current_user.username,
            "bio": current_user.bio,
            "profile_image": current_user.profile_image,
        },
    )


# -----------------------------
# Logout
# -----------------------------
@app.get("/logout")
def logout():
    resp = RedirectResponse(url='/', status_code=302)
    resp.delete_cookie('access_token')
    resp.delete_cookie('access_token_v2')
    return resp


# -----------------------------
# Feed / Profile / Matches Pages
# -----------------------------
@app.get('/feed')
def feed_page(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request, 'feed.html', context={'request': request, 'username': current_user.username})


@app.get('/matches')
def matches_page(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request, 'matches.html', context={'request': request, 'username': current_user.username})


@app.get('/profile')
def profile_page(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request, 'profile.html', context={'request': request, 'username': current_user.username, 'bio': current_user.bio, 'profile_image': current_user.profile_image})


@app.post('/profile')
async def update_profile(request: Request, bio: str = Form(None), profile_image: UploadFile = File(None), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if bio is not None:
        current_user.bio = bio

    if profile_image is not None:
        content = await profile_image.read()
        url = upload_fileobj(io.BytesIO(content), filename=profile_image.filename)
        current_user.profile_image = url

    db.add(current_user)
    db.commit()
    return RedirectResponse(url='/profile', status_code=302)


@app.get('/chat/{match_id}')
def chat_page(request: Request, match_id: int, current_user: User = Depends(get_current_user)):
    # pass match id and sender id into template
    return templates.TemplateResponse(request, 'chat.html', context={'request': request, 'match_id': match_id, 'sender_id': current_user.id})



# -----------------------------
# Memes API
# -----------------------------
@app.get("/api/memes")
def list_memes(db: Session = Depends(get_db)):
    memes = db.query(Meme).all()
    return [
        {"id": m.id, "title": m.title, "image_url": m.image_url, "category": m.category}
        for m in memes
    ]


@app.post("/api/memes")
def upload_meme(title: str = Form(None), category: str = Form(None), file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Save to S3 (or local fallback)
    content = file.file.read()
    url = upload_fileobj(io.BytesIO(content), filename=file.filename)

    meme = Meme(title=title, image_url=url, category=category)
    db.add(meme)
    db.commit()
    db.refresh(meme)

    return {"id": meme.id, "image_url": meme.image_url}


# -----------------------------
# Reactions
# -----------------------------
@app.post("/api/react")
def react(meme_id: int = Form(...), reaction: str = Form(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if reaction not in ("like", "dislike"):
        raise HTTPException(status_code=400, detail="Invalid reaction")

    existing = db.query(Reaction).filter(Reaction.user_id == current_user.id, Reaction.meme_id == meme_id).first()
    if existing:
        existing.reaction = reaction
    else:
        r = Reaction(user_id=current_user.id, meme_id=meme_id, reaction=reaction)
        db.add(r)

    db.commit()

    # After liking, compute matches
    if reaction == 'like':
        compute_matches_for_user(db, current_user.id)

    return {"status": "ok"}


def compute_matches_for_user(db: Session, user_id: int, threshold: float = 0.5):
    # Get liked memes for user
    my_likes = {r.meme_id for r in db.query(Reaction).filter(Reaction.user_id == user_id, Reaction.reaction == 'like').all()}
    if not my_likes:
        return []

    other_users = db.query(User).filter(User.id != user_id).all()
    created = []

    for other in other_users:
        other_likes = {r.meme_id for r in db.query(Reaction).filter(Reaction.user_id == other.id, Reaction.reaction == 'like').all()}
        if not other_likes:
            continue
        common = my_likes.intersection(other_likes)
        denom = max(len(my_likes), len(other_likes))
        if denom == 0:
            continue
        score = len(common) / denom
        if score >= threshold:
            # ensure ordering to prevent duplicate pairs
            u1, u2 = (user_id, other.id) if user_id < other.id else (other.id, user_id)
            existing = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
            if not existing:
                match = Match(user1_id=u1, user2_id=u2, match_score=score)
                db.add(match)
                db.commit()
                created.append(match)

    return created


# -----------------------------
# Matches
# -----------------------------
@app.get("/api/matches")
def my_matches(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    matches = db.query(Match).filter((Match.user1_id == current_user.id) | (Match.user2_id == current_user.id)).all()
    results = []
    for m in matches:
        other_id = m.user2_id if m.user1_id == current_user.id else m.user1_id
        other = db.query(User).filter(User.id == other_id).first()
        # compute shared memes count
        my_likes = {r.meme_id for r in db.query(Reaction).filter(Reaction.user_id == current_user.id, Reaction.reaction == 'like').all()}
        other_likes = {r.meme_id for r in db.query(Reaction).filter(Reaction.user_id == other.id, Reaction.reaction == 'like').all()}
        shared = len(my_likes.intersection(other_likes))
        results.append({
            "match_id": m.id,
            "user_id": other.id,
            "username": other.username,
            "profile_image": other.profile_image,
            "match_score": m.match_score,
            "shared_count": shared
        })

    return results


# -----------------------------
# Messages and WebSocket Chat
# -----------------------------
active_connections: Dict[int, List[WebSocket]] = {}


@app.get("/api/matches/{match_id}/messages")
def get_messages(match_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    messages = db.query(Message).filter(Message.match_id == match_id).order_by(Message.created_at).all()
    return [{"id": m.id, "sender_id": m.sender_id, "message": m.message, "created_at": m.created_at.isoformat()} for m in messages]


@app.websocket("/ws/{match_id}")
async def websocket_endpoint(websocket: WebSocket, match_id: int):
    await websocket.accept()
    match_id = int(match_id)
    conns = active_connections.setdefault(match_id, [])
    conns.append(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # Expect JSON: {"sender_id": <int>, "message": "..."}
            try:
                payload = json.loads(data)
                sender_id = int(payload.get("sender_id"))
                message_text = payload.get("message")
            except Exception:
                # if not JSON, ignore
                message_text = data
                sender_id = None

            # persist message if possible
            try:
                db = SessionLocal()
                if sender_id is not None:
                    msg = Message(match_id=match_id, sender_id=sender_id, message=message_text)
                    db.add(msg)
                    db.commit()
                    db.refresh(msg)
            except Exception:
                db.rollback()
            finally:
                try:
                    db.close()
                except Exception:
                    pass

            # broadcast to other connections for the match
            for conn in list(active_connections.get(match_id, [])):
                try:
                    await conn.send_text(data)
                except Exception:
                    pass
    except WebSocketDisconnect:
        conns.remove(websocket)