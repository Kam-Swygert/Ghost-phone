from fastapi import FastAPI, WebSocket, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import sqlite3
import json
import asyncio
from typing import Set
import uvicorn

app = FastAPI()

clients: Set[WebSocket] = set()
DB = "inbox.db"

# Initialize DB
def init_db():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            contact TEXT,
            last_message TEXT,
            last_timestamp INTEGER
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT,
            device_id TEXT,
            phone_number TEXT,
            sender TEXT,
            body TEXT,
            timestamp INTEGER,
            is_read INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

init_db()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    clients.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except:
        clients.remove(websocket)

async def broadcast(message: dict):
    dead = []
    for c in clients:
        try:
            await c.send_text(json.dumps(message))
        except:
            dead.append(c)
    for d in dead:
        clients.remove(d)

@app.post("/event")
async def ingest(event: dict):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    conversation_id = event.get("from", "").strip()
    timestamp = event.get("timestamp", int(asyncio.get_event_loop().time() * 1000))

    cur.execute("""
        INSERT INTO messages (
            conversation_id, device_id, phone_number, sender, body, timestamp
        ) VALUES (?, ?, ?, ?, ?, ?)
    """, (
        conversation_id,
        event.get("device_id"),
        event.get("phone_number"),
        event.get("from"),
        event.get("body"),
        timestamp
    ))

    cur.execute("""
        INSERT INTO conversations (id, contact, last_message, last_timestamp)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            last_message = excluded.last_message,
            last_timestamp = excluded.last_timestamp
    """, (conversation_id, conversation_id, event.get("body"), timestamp))

    conn.commit()
    conn.close()

    broadcast_msg = {
        "type": "new_message",
        "conversation_id": conversation_id,
        "from": event.get("from"),
        "body": event.get("body"),
        "timestamp": timestamp,
        "phone_number": event.get("phone_number")
    }
    await broadcast(broadcast_msg)

    return {"ok": True}

@app.post("/send")
async def send_message(payload: dict):
    """Real send from UI"""
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    conversation_id = payload.get("to", "").strip()
    timestamp = int(asyncio.get_event_loop().time() * 1000)

    cur.execute("""
        INSERT INTO messages (
            conversation_id, device_id, phone_number, sender, body, timestamp
        ) VALUES (?, ?, ?, ?, ?, ?)
    """, (
        conversation_id,
        "web-ui",
        payload.get("from_phone", "803-582-9368"),
        "me",
        payload.get("body"),
        timestamp
    ))

    cur.execute("""
        INSERT INTO conversations (id, contact, last_message, last_timestamp)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            last_message = excluded.last_message,
            last_timestamp = excluded.last_timestamp
    """, (conversation_id, conversation_id, payload.get("body"), timestamp))

    conn.commit()
    conn.close()

    broadcast_msg = {
        "type": "new_message",
        "conversation_id": conversation_id,
        "from": "me",
        "body": payload.get("body"),
        "timestamp": timestamp,
        "phone_number": payload.get("from_phone", "803-582-9368")
    }
    await broadcast(broadcast_msg)

    return {"ok": True, "message": "Sent!"}

@app.get("/messages")
async def get_messages():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT * FROM messages ORDER BY timestamp")
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "conversation_id": r[1], "device_id": r[2], "phone_number": r[3], "sender": r[4], "body": r[5], "timestamp": r[6]} for r in rows]

@app.get("/", response_class=HTMLResponse)
async def get_ui():
    html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Unified Inbox</title>
    <link rel="manifest" href="/manifest.json">
    <style>
        body {
            margin: 0;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #e5ddd5;
            height: 100vh;
            overflow: hidden;
        }
        #topbar {
            background: #075e54;
            color: white;
            padding: 12px 15px;
            font-size: 18px;
            font-weight: bold;
            display: flex;
            align-items: center;
        }
        #container {
            display: flex;
            height: calc(100vh - 50px);
        }
        #threads {
            width: 35%;
            background: #fff;
            overflow-y: auto;
            border-right: 1px solid #ddd;
        }
        .thread {
            padding: 12px 15px;
            border-bottom: 1px solid #eee;
            cursor: pointer;
            transition: background 0.2s;
        }
        .thread:hover, .thread.active {
            background: #f0f0f0;
        }
        #chat {
            flex: 1;
            display: flex;
            flex-direction: column;
        }
        #messages {
            flex: 1;
            padding: 15px;
            overflow-y: auto;
            background: #e5ddd5;
        }
        .msg {
            max-width: 75%;
            padding: 10px 14px;
            margin: 6px 0;
            border-radius: 18px;
            position: relative;
            clear: both;
        }
        .sent {
            background: #dcf8c6;
            float: right;
            border-bottom-right-radius: 4px;
        }
        .received {
            background: #ffffff;
            float: left;
            border-bottom-left-radius: 4px;
        }
        .msg small {
            display: block;
            font-size: 11px;
            color: #666;
            margin-top: 4px;
        }
        #inputBar {
            display: flex;
            padding: 8px;
            background: #f0f0f0;
            border-top: 1px solid #ddd;
        }
        #input {
            flex: 1;
            padding: 12px;
            border: 1px solid #ddd;
            border-radius: 25px;
            outline: none;
        }
        button {
            background: #075e54;
            color: white;
            border: none;
            padding: 0 20px;
            margin-left: 8px;
            border-radius: 25px;
            cursor: pointer;
        }
        @media (max-width: 768px) {
            #threads { width: 100%; }
            #chat { display: none; }
            body.chat-open #threads { display: none; }
            body.chat-open #chat { display: flex; }
        }
    </style>
</head>
<body>
    <div id="topbar">Unified Chat Inbox</div>
    <div id="container">
        <div id="threads"></div>
        <div id="chat">
            <div id="messages"></div>
            <div id="inputBar">
                <input id="input" placeholder="Type a message..." autocomplete="off">
                <button onclick="sendMsg()">Send</button>
            </div>
        </div>
    </div>

    <script>
        let threads = {};
        let currentThread = null;
        let myPhone = "803-582-9368";
        const ws = new WebSocket("ws://" + window.location.host + "/ws");

        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            if (msg.type === "new_message") {
                addMessage(msg);
            }
        };

        ws.onopen = () => console.log("✅ WebSocket connected");
        ws.onerror = (err) => console.error("WebSocket error", err);

        function addMessage(msg) {
            const id = msg.conversation_id || msg.from;
            if (!threads[id]) {
                threads[id] = { messages: [], last: null };
            }
            threads[id].messages.push(msg);
            threads[id].last = msg;
            renderThreads();
            if (currentThread === id) {
                renderChat(id);
            }
        }

        function renderThreads() {
            const el = document.getElementById("threads");
            el.innerHTML = "";
            Object.keys(threads)
                .sort((a, b) => (threads[b].last.timestamp || 0) - (threads[a].last.timestamp || 0))
                .forEach(id => {
                    const t = threads[id];
                    const last = t.last;
                    const div = document.createElement("div");
                    div.className = "thread" + (currentThread === id ? " active" : "");
                    div.innerHTML = `
                        <b>${id}</b><br>
                        ${last.body ? last.body.substring(0, 45) : ''}...<br>
                        <small>${new Date(last.timestamp).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'})}</small>
                    `;
                    div.onclick = () => openChat(id);
                    el.appendChild(div);
                });
        }

        function openChat(id) {
            currentThread = id;
            document.body.classList.add("chat-open");
            renderChat(id);
            renderThreads();
        }

        function renderChat(id) {
            const el = document.getElementById("messages");
            el.innerHTML = `<div style="text-align:center; color:#666; padding:10px;">Chat with ${id}</div>`;
            if (threads[id]) {
                threads[id].messages.sort((a,b) => a.timestamp - b.timestamp).forEach(m => {
                    const div = document.createElement("div");
                    const isSent = (m.phone_number === myPhone || m.sender === "me");
                    div.className = "msg " + (isSent ? "sent" : "received");
                    div.innerHTML = `
                        ${m.body}
                        <small>${m.phone_number || ''} • ${new Date(m.timestamp).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'})}</small>
                    `;
                    el.appendChild(div);
                });
            }
            el.scrollTop = el.scrollHeight;
        }

        async function sendMsg() {
            const input = document.getElementById("input");
            const body = input.value.trim();
            if (!body || !currentThread) return;

            const payload = {
                to: currentThread,
                body: body,
                from_phone: myPhone
            };

            try {
                const res = await fetch("/send", {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify(payload)
                });
                if (res.ok) {
                    input.value = "";
                    // The broadcast will handle adding it
                }
            } catch(e) {
                console.error("Send failed", e);
            }
        }

        // Load initial messages
        async function loadInitial() {
            try {
                const res = await fetch("/messages");
                const msgs = await res.json();
                msgs.forEach(addMessage);
            } catch(e) {}
        }

        loadInitial();

        // PWA install prompt handling
        let deferredPrompt;
        window.addEventListener('beforeinstallprompt', (e) => {
            deferredPrompt = e;
        });
    </script>
</body>
</html>
    """
    return HTMLResponse(html)

@app.get("/manifest.json")
async def manifest():
    return JSONResponse({
        "name": "Unified Chat Inbox",
        "short_name": "Chat",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#075e54",
        "icons": [{
            "src": "https://via.placeholder.com/192x192/075e54/ffffff?text=💬",
            "sizes": "192x192",
            "type": "image/png"
        }]
    })

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
