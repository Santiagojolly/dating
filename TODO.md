# TODO - Chat System Fix

- [ ] Inspect chat-related code paths (done)
- [ ] Edit `templates/chat.html` to remove duplicate `connectSocket(matchId)` bootstrap (Step 1)
- [ ] Add HTTP POST endpoint `/api/matches/{match_id}/messages` with auth + match membership checks (Step 2)
- [ ] Update WebSocket endpoint to enforce match membership (Step 3)
- [ ] Ensure POST endpoint broadcasts to active WS connections (Step 2b)
- [ ] Quick manual test: open chat in 2 browsers, send messages, refresh, verify persistence + realtime (Step 4)

