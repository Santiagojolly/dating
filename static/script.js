// WebSocket chat helpers
let ws = null;

async function loadMessages(){
    const container = document.getElementById('messages');
    if(!container) return;

    const res = await fetch('/api/matches/' + matchId + '/messages');
    if(!res.ok) return;

    const messages = await res.json();
    container.innerHTML = '';
    for(const m of messages){
        appendMessage(m);
    }
}

function connectSocket(matchId){
    if(ws){ ws.close(); }

    ws = new WebSocket(((location.protocol === 'https:') ? 'wss://' : 'ws://') + location.host + '/ws/' + matchId);

    ws.onopen = () => {
        // Ensure we have history as soon as socket is ready.
        loadMessages();
    };

    ws.onerror = (e) => {
        console.error('ws error', e);
    };

    ws.onmessage = (ev) => {
        let parsed;
        try{
            parsed = JSON.parse(ev.data);
        }catch(e){
            parsed = { sender_id: null, message: ev.data };
        }
        appendMessage(parsed);
    };
}

function appendMessage(msg){
    const container = document.getElementById('messages');
    if(!container || !msg) return;

    const isMine = msg.sender_id != null && Number(msg.sender_id) === Number(senderId);

    const wrap = document.createElement('div');
    wrap.className = isMine ? 'msg-wrap mine' : 'msg-wrap theirs';

    const bubble = document.createElement('div');
    bubble.className = isMine ? 'msg-bubble mine' : 'msg-bubble theirs';

    const prefix = (!isMine && msg.sender_id != null) ? (msg.sender_id + ': ') : '';
    bubble.textContent = prefix + (msg.message ?? '');

    wrap.appendChild(bubble);
    container.appendChild(wrap);
    container.scrollTop = container.scrollHeight;
}

async function sendMsg(){
    const input = document.getElementById('msgInput');
    const text = input.value.trim();
    if(!text) return false;

    // WebSocket server derives sender identity from auth cookies.
    // We only send the message text.
    if(ws && ws.readyState === WebSocket.OPEN){
        ws.send(JSON.stringify({ message: text }));
    } else {
        // fallback to HTTP
        await fetch('/api/matches/' + matchId + '/messages', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ sender_id: senderId, message: text })
        });
    }

    input.value = '';
    return false;
}

// initial load (in case websocket takes time)
document.addEventListener('DOMContentLoaded', () => {
    loadMessages();

    // If chat.html didn't call connectSocket, try to connect automatically.
    if (typeof connectSocket === 'function' && typeof matchId !== 'undefined') {
        connectSocket(matchId);
    }
});



