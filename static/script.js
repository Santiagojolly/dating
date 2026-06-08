async function postForm(url, formData){
    const res = await fetch(url, {method:'POST', body: formData});
    return res;
}

// WebSocket chat helpers
let ws = null;
function connectSocket(matchId){
    if(ws){ ws.close(); }
    ws = new WebSocket(((location.protocol === 'https:') ? 'wss://' : 'ws://') + location.host + '/ws/' + matchId);
    ws.onmessage = (ev) => {
        try{
            const data = JSON.parse(ev.data);
            appendMessage(data);
        }catch(e){
            const div = document.createElement('div');
            div.textContent = ev.data;
            document.getElementById('messages').appendChild(div);
        }
    }
}

function appendMessage(msg){
    const container = document.getElementById('messages');
    const el = document.createElement('div');
    el.textContent = (msg.sender_id ? (msg.sender_id + ': ') : '') + msg.message;
    container.appendChild(el);
    container.scrollTop = container.scrollHeight;
}

async function sendMsg(){
    const input = document.getElementById('msgInput');
    const text = input.value.trim();
    if(!text) return false;
    const payload = {sender_id: senderId, message: text};
    if(ws && ws.readyState === WebSocket.OPEN){
        ws.send(JSON.stringify(payload));
    } else {
        // fallback to HTTP
        await fetch('/api/matches/' + matchId + '/messages', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
    }
    input.value = '';
    return false;
}
