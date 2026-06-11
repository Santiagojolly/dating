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
from datetime import datetime
import io
import json
from database import SessionLocal

# Create Database Tables
Base.metadata.create_all(bind=engine)

# Migration to add interested_in column if it doesn't exist
from sqlalchemy import text
with engine.begin() as conn:
    try:
        conn.execute(text("SELECT interested_in FROM users LIMIT 1"))
    except Exception:
        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN interested_in TEXT"))
            print("Migration: Added interested_in column to users table.")
        except Exception as e:
            print(f"Migration failed: {e}")

    # Migration to add created_at column to reactions if it doesn't exist
    try:
        conn.execute(text("SELECT created_at FROM reactions LIMIT 1"))
    except Exception:
        try:
            conn.execute(text("ALTER TABLE reactions ADD COLUMN created_at DATETIME"))
            print("Migration: Added created_at column to reactions table.")
        except Exception as e:
            print(f"Migration failed for reactions table: {e}")

    # Migration to add is_admin column to users if it doesn't exist
    try:
        conn.execute(text("SELECT is_admin FROM users LIMIT 1"))
    except Exception:
        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0"))
            print("Migration: Added is_admin column to users table.")
        except Exception as e:
            print(f"Migration failed for users table (is_admin): {e}")

# Seed default admin user on start if not already exists
db_init = SessionLocal()
try:
    admin_user_exists = db_init.query(User).filter(User.is_admin == 1).first()
    if not admin_user_exists:
        hashed = hash_password("admin123")
        admin_user = User(
            username="admin",
            password=hashed,
            email="admin@memematch.com",
            gender="other",
            interested_in="everyone",
            age=30,
            bio="System Administrator",
            is_admin=1
        )
        db_init.add(admin_user)
        db_init.commit()
        print("Seeded default admin user: admin / admin123")
except Exception as e:
    print(f"Failed to seed default admin: {e}")
finally:
    db_init.close()

app = FastAPI()

# Mount static
app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates
templates = Jinja2Templates(directory="templates")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if exc.status_code == 401:
        if request.url.path.startswith("/api/"):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        resp = RedirectResponse(url="/", status_code=302)
        resp.delete_cookie('access_token')
        resp.delete_cookie('access_token_v2')
        return resp
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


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


@app.get("/forgot-password")
def forgot_password_page(request: Request):
    return templates.TemplateResponse(request=request, name="forgot-password.html")


@app.post("/forgot-password")
def forgot_password_submit(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    new_password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == username).first()
    if not user:
        return templates.TemplateResponse(
            request=request,
            name="forgot-password.html",
            context={"error": "Username not found"}
        )

    # Check email match if it is set in user record
    if user.email and user.email.lower() != email.lower():
        return templates.TemplateResponse(
            request=request,
            name="forgot-password.html",
            context={"error": "Email does not match our records"}
        )

    user.password = hash_password(new_password)
    db.add(user)
    db.commit()

    return templates.TemplateResponse(
        request=request,
        name="forgot-password.html",
        context={"success": "Password successfully reset! You can now sign in."}
    )


# -----------------------------
# Register
# -----------------------------
@app.post("/register")
def register_user(
    username: str = Form(...),
    password: str = Form(...),
    email: str = Form(None),
    gender: str = Form(None),
    interested_in: str = Form(None),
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
    user = User(
        username=username,
        password=hashed,
        email=email,
        gender=gender,
        interested_in=interested_in,
        age=age,
        bio=bio
    )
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
    # recent memes the current user liked (most recent first)
    db = SessionLocal()
    try:
        recent_memes = (
            db.query(Meme)
            .join(Reaction, Reaction.meme_id == Meme.id)
            .filter(Reaction.user_id == current_user.id, Reaction.reaction == 'like')
            .order_by(Reaction.id.desc())
            .limit(9)
            .all()
        )

    finally:
        db.close()

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "request": request,
            "username": current_user.username,
            "bio": current_user.bio,
            "profile_image": current_user.profile_image,
            "recent_memes": recent_memes,
            "is_admin": current_user.is_admin,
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
    return templates.TemplateResponse(request, 'feed.html', context={'request': request, 'username': current_user.username, 'is_admin': current_user.is_admin})


@app.get('/matches')
def matches_page(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request, 'matches.html', context={'request': request, 'username': current_user.username, 'is_admin': current_user.is_admin})


@app.get('/profile')
def profile_page(request: Request, current_user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request, 'profile.html', context={'request': request, 'username': current_user.username, 'bio': current_user.bio, 'profile_image': current_user.profile_image, 'is_admin': current_user.is_admin})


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
    return templates.TemplateResponse(request, 'chat.html', context={'request': request, 'match_id': match_id, 'sender_id': current_user.id, 'is_admin': current_user.is_admin})


# -----------------------------
# Admin & Analytics
# -----------------------------
@app.get("/admin")
def admin_page(request: Request, current_user: User = Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Access denied: Admin privileges required")
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={"request": request, "username": current_user.username, "is_admin": current_user.is_admin}
    )


@app.get("/api/admin/analytics")
def get_admin_analytics(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Access denied")

    total_users = db.query(User).count()
    total_memes = db.query(Meme).count()
    total_reactions = db.query(Reaction).count()
    total_matches = db.query(Match).count()
    total_messages = db.query(Message).count()

    # Likes vs Dislikes
    likes_count = db.query(Reaction).filter(Reaction.reaction == 'like').count()
    dislikes_count = db.query(Reaction).filter(Reaction.reaction == 'dislike').count()

    # Gender distribution
    from sqlalchemy import func
    gender_stats = db.query(User.gender, func.count(User.id)).group_by(User.gender).all()
    gender_distribution = {str(g or 'Not Configured').capitalize(): count for g, count in gender_stats}

    # Top liked memes (join Meme and Reaction)
    top_liked = (
        db.query(Meme.id, Meme.title, Meme.image_url, func.count(Reaction.id).label('likes'))
        .join(Reaction, Reaction.meme_id == Meme.id)
        .filter(Reaction.reaction == 'like')
        .group_by(Meme.id)
        .order_by(text('likes DESC'))
        .limit(5)
        .all()
    )
    top_liked_memes = [
        {"id": m[0], "title": m[1] or f"Meme #{m[0]}", "image_url": m[2], "likes": m[3]}
        for m in top_liked
    ]

    # Registered users list for toggling admin roles
    users_list = db.query(User).order_by(User.id.desc()).all()
    users_data = [
        {
            "id": u.id,
            "username": u.username,
            "email": u.email or 'N/A',
            "gender": (u.gender or 'N/A').capitalize(),
            "age": u.age or 'N/A',
            "is_admin": bool(u.is_admin)
        }
        for u in users_list
    ]

    return {
        "stats": {
            "users": total_users,
            "memes": total_memes,
            "reactions": total_reactions,
            "matches": total_matches,
            "messages": total_messages,
            "likes": likes_count,
            "dislikes": dislikes_count
        },
        "gender_distribution": gender_distribution,
        "top_liked_memes": top_liked_memes,
        "users": users_data
    }


@app.post("/api/admin/toggle-admin")
def toggle_admin_status(user_id: int = Form(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Access denied")

    # Prevent admin from de-admining themselves to avoid lockouts
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot revoke admin privileges from yourself")

    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    target_user.is_admin = 0 if target_user.is_admin else 1
    db.commit()

    return {"status": "ok", "is_admin": bool(target_user.is_admin)}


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
        existing.created_at = datetime.utcnow()
    else:
        r = Reaction(user_id=current_user.id, meme_id=meme_id, reaction=reaction, created_at=datetime.utcnow())
        db.add(r)

    db.commit()

    # After liking, compute matches
    if reaction == 'like':
        compute_matches_for_user(db, current_user.id, meme_id)

    return {"status": "ok"}


def compute_matches_for_user(db: Session, user_id: int, target_meme_id: int):
    current_user = db.query(User).filter(User.id == user_id).first()
    if not current_user:
        return []

    # Get the specific reaction for this user and this meme
    my_reaction = db.query(Reaction).filter(
        Reaction.user_id == user_id,
        Reaction.meme_id == target_meme_id,
        Reaction.reaction == 'like'
    ).first()
    
    if not my_reaction:
        return []

    # Time window: 5 minutes
    from datetime import timedelta
    five_minutes = timedelta(minutes=5)
    
    # Fetch other likes on the SAME meme
    other_reactions = db.query(Reaction).filter(
        Reaction.meme_id == target_meme_id,
        Reaction.user_id != user_id,
        Reaction.reaction == 'like'
    ).all()
    
    created = []
    
    for other_r in other_reactions:
        # Check time difference (both datetime objects)
        if not my_reaction.created_at or not other_r.created_at:
            continue
            
        time_diff = abs(my_reaction.created_at - other_r.created_at)
        if time_diff > five_minutes:
            continue
            
        other = db.query(User).filter(User.id == other_r.user_id).first()
        if not other:
            continue
            
        # Check gender compatibility
        c_gender = (current_user.gender or '').lower().strip()
        c_interest = (current_user.interested_in or 'everyone').lower().strip()
        o_gender = (other.gender or '').lower().strip()
        o_interest = (other.interested_in or 'everyone').lower().strip()

        # Skip if either user has no gender configured
        if not c_gender or not o_gender:
            continue

        # Check mutual interest compatibility
        c_match = (c_interest == 'everyone') or (c_interest == o_gender)
        o_match = (o_interest == 'everyone') or (o_interest == c_gender)

        if not (c_match and o_match):
            continue

        # Create the match!
        # ensure ordering to prevent duplicate pairs
        u1, u2 = (user_id, other.id) if user_id < other.id else (other.id, user_id)
        existing = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
        if not existing:
            match = Match(user1_id=u1, user2_id=u2, match_score=1.0)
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
    # Authorize: user must be part of the match
    match = db.query(Match).filter(
        (Match.id == match_id) & ((Match.user1_id == current_user.id) | (Match.user2_id == current_user.id))
    ).first()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    messages = db.query(Message).filter(Message.match_id == match_id).order_by(Message.created_at).all()
    return [{"id": m.id, "sender_id": m.sender_id, "message": m.message, "created_at": m.created_at.isoformat()} for m in messages]


@app.post("/api/matches/{match_id}/messages")
def post_message(match_id: int, payload: Dict, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Persist a chat message and broadcast to active WS connections."""
    # Authorize: user must be part of the match
    match = db.query(Match).filter(
        (Match.id == match_id) & ((Match.user1_id == current_user.id) | (Match.user2_id == current_user.id))
    ).first()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    message_text = payload.get("message")
    if not message_text or not isinstance(message_text, str):
        raise HTTPException(status_code=400, detail="Message text required")

    msg = Message(match_id=match_id, sender_id=current_user.id, message=message_text.strip())
    db.add(msg)
    db.commit()
    db.refresh(msg)

    out = json.dumps({
        "id": msg.id,
        "match_id": msg.match_id,
        "sender_id": msg.sender_id,
        "message": msg.message,
        "created_at": msg.created_at.isoformat(),
    })

    # Broadcast to any active WS connections for this match
    for conn in list(active_connections.get(match_id, [])):
        # fire-and-forget; WebSocket send failures are ignored
        try:
            import asyncio
            asyncio.create_task(conn.send_text(out))
        except Exception:
            pass

    return {"status": "ok", "message_id": msg.id}



@app.websocket("/ws/{match_id}")
async def websocket_endpoint(websocket: WebSocket, match_id: int):
    await websocket.accept()
    match_id = int(match_id)

    # Identify websocket user from Cookie header (FastAPI WS doesn't expose .cookies reliably)
    cookie_header = websocket.headers.get('cookie') or ''

    def _get_cookie(name: str) -> str | None:
        # cookie_header example: "k1=v1; k2=v2"
        for part in cookie_header.split(';'):
            part = part.strip()
            if not part or '=' not in part:
                continue
            k, v = part.split('=', 1)
            if k.strip() == name:
                return v.strip()
        return None

    token_v2 = _get_cookie('access_token_v2')
    token_v1 = _get_cookie('access_token')

    # Temporary debug (non-sensitive)
    print(
        f"[WS auth] cookie_header_present={bool(cookie_header)}, "
        f"has_access_token_v2={bool(token_v2)}, has_access_token={bool(token_v1)}, "
        f"token_v2_len={len(token_v2) if token_v2 else 0}, token_v1_len={len(token_v1) if token_v1 else 0}"
    )

    token = token_v2 or token_v1
    if token:
        token = token.strip().strip('"')
        # URL decode: browsers may URL-encode cookie values in headers
        try:
            from urllib.parse import unquote
            token = unquote(token)
        except Exception:
            pass
    username = verify_token(token) if token else None



    # Map websocket user -> id and authorize match membership
    db = SessionLocal()
    try:
        current_user = db.query(User).filter(User.username == username).first() if username else None
        sender_id = current_user.id if current_user else None

        if sender_id is None:
            # Reject unauthenticated websocket connections
            await websocket.close(code=4401)
            return

        match = db.query(Match).filter(
            (Match.id == match_id) & ((Match.user1_id == sender_id) | (Match.user2_id == sender_id))
        ).first()
        if not match:
            await websocket.close(code=4403)
            return
    finally:
        db.close()

    conns = active_connections.setdefault(match_id, [])

    conns.append(websocket)
    try:
        while True:
            data = await websocket.receive_text()

            # Expect JSON: {"message": "..."} (sender_id will be ignored)
            try:
                payload = json.loads(data)
                message_text = payload.get("message")
            except Exception:
                message_text = data

            if sender_id is None or not message_text:
                # can't persist/broadcast without authenticated sender
                continue

            # persist message
            db2 = SessionLocal()
            try:
                msg = Message(match_id=match_id, sender_id=sender_id, message=message_text)
                db2.add(msg)
                db2.commit()
                db2.refresh(msg)

                out = json.dumps({
                    "id": msg.id,
                    "match_id": msg.match_id,
                    "sender_id": msg.sender_id,
                    "message": msg.message,
                    "created_at": msg.created_at.isoformat(),
                })
            finally:
                db2.close()

            # broadcast the standardized message JSON to all connections in this match
            for conn in list(active_connections.get(match_id, [])):
                try:
                    await conn.send_text(out)
                except Exception:
                    pass
    except WebSocketDisconnect:
        if websocket in conns:
            conns.remove(websocket)

