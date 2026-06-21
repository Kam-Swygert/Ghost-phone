# Unified Chat Inbox - WhatsApp Style Real-time Dashboard

## Features
- WhatsApp-style threaded inbox
- Real-time WebSocket updates
- Send messages from UI
- Mobile responsive + PWA (installable)
- SQLite backend for persistence
- Multi-device / multi-number support

## Quick Start

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run the server:
   ```bash
   python main.py
   ```

3. Open in browser: http://localhost:8000

4. Test incoming message:
   ```bash
   curl -X POST http://localhost:8000/event -H "Content-Type: application/json" -d '{
     "from": "+18035551234",
     "device_id": "sim1",
     "phone_number": "+18035551234",
     "body": "Hello from external device!",
     "timestamp": 1719000000000
   }'
   ```

## PWA
- On mobile Chrome/Safari: "Add to Home Screen"
- Works offline for previously loaded chats

Enjoy!
