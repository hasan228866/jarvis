import asyncio
import base64
import json
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path

import httpx
import qrcode
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from tools import execute_tool, TOOL_DEFINITIONS

# ============ KONFIG ============
GROQ_API_KEY = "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"
GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
WHISPER_MODELS = ["whisper-large-v3-turbo", "whisper-large-v3"]
WHISPER_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

SYSTEM_PROMPT = (
    "Kamu adalah JARVIS, asisten AI yang mengontrol laptop pengguna melalui tool. "
    "Selalu jawab singkat, natural, dan dalam bahasa Indonesia. "
    "Jika pengguna meminta sesuatu yang bisa dilakukan dengan tool, panggil tool-nya. "
    "Jika pengguna minta 'putar lagu X', panggil play_spotify dengan query X."
)
# ================================

app = FastAPI()
WEB_DIR = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

# ===== QR PAGE (dibuka otomatis di laptop) =====
@app.get("/qr", response_class=HTMLResponse)
async def qr_page():
    ip = get_local_ip()
    url = f"http://{ip}:8000/"
    img = qrcode.make(url)
    p = Path(__file__).parent / "_qr.png"
    img.save(p)
    qr_b64 = base64.b64encode(p.read_bytes()).decode()
    return f"""
    <html>
    <head><meta charset="utf-8"><title>JARVIS PC Receiver</title>
    <style>
      body {{ background:#0B0E14; color:#E6E8EF; font-family:Segoe UI,sans-serif;
             display:flex; align-items:center; justify-content:center; height:100vh; margin:0; }}
      .card {{ background:#141821; border-radius:24px; padding:40px 60px; text-align:center;
               box-shadow:0 10px 40px rgba(0,0,0,.5); }}
      h1 {{ margin:0 0 10px; font-size:28px; }}
      p {{ color:#8a93a6; margin:0 0 24px; }}
      img {{ width:260px; height:260px; border-radius:16px; background:#fff; padding:12px; }}
      .url {{ margin-top:18px; font-family:monospace; font-size:15px; color:#7C8CFF; }}
      .note {{ margin-top:20px; font-size:12px; color:#5a6376; }}
      .connected {{ color:#4ADE80; margin-top:10px; font-weight:600; }}
    </style></head>
    <body>
      <div class="card">
        <h1>JARVIS PC Receiver</h1>
        <p>Scan QR ini dari HP untuk mulai kontrol laptop</p>
        <img src="data:image/png;base64,{qr_b64}">
        <div class="url">{url}</div>
        <div class="note">Pastikan HP & laptop di Wi-Fi yang sama</div>
        <div class="connected" id="status"></div>
      </div>
      <script>
        const ws = new WebSocket("ws://{ip}:8000/ws");
        ws.onopen = () => document.getElementById("status").textContent = "Siap menerima koneksi HP";
        ws.onmessage = (e) => {{
          try {{
            const d = JSON.parse(e.data);
            if (d.type === "client_connected") {{
              document.getElementById("status").textContent = "HP Terhubung ✓";
            }}
          }} catch(_) {{}}
        }};
      </script>
    </body></html>
    """

@app.get("/")
async def index():
    return FileResponse(str(WEB_DIR / "index.html"))

# ---------- Groq ----------
async def groq_chat(messages):
    last_err = None
    async with httpx.AsyncClient(timeout=30) as client:
        for model in GROQ_MODELS:
            try:
                r = await client.post(
                    GROQ_URL,
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                    json={"model": model, "messages": messages, "tools": TOOL_DEFINITIONS,
                          "tool_choice": "auto", "temperature": 0.7},
                )
                if r.status_code == 200:
                    return r.json()
                last_err = f"Groq {r.status_code} [{model}]: {r.text[:200]}"
                if r.status_code == 404:
                    continue
                raise RuntimeError(last_err)
            except Exception as e:
                last_err = str(e)
    raise RuntimeError(last_err or "Semua model gagal")

async def groq_whisper(audio_bytes):
    last_err = None
    async with httpx.AsyncClient(timeout=60) as client:
        for model in WHISPER_MODELS:
            try:
                r = await client.post(
                    WHISPER_URL,
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    files={"file": ("audio.webm", audio_bytes, "audio/webm")},
                    data={"model": model, "language": "id"},
                )
                if r.status_code == 200:
                    return r.json()
                last_err = f"Whisper {r.status_code}: {r.text[:200]}"
            except Exception as e:
                last_err = str(e)
    raise RuntimeError(last_err or "Whisper gagal")

# ---------- WebSocket ----------
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    await ws.send_json({"type": "client_connected"})
    print("[WS] HP terhubung")
    try:
        while True:
            raw = await ws.receive_text()
            try:
                payload = json.loads(raw)
            except Exception:
                continue

            t = payload.get("type")
            if t == "ping":
                await ws.send_json({"type": "pong"})
                continue

            if t == "chat":
                await handle_chat(ws, payload)
                continue

            if t == "audio":
                try:
                    audio = base64.b64decode(payload.get("audio", ""))
                    res = await groq_whisper(audio)
                    await ws.send_json({"type": "transcript", "text": res.get("text", "")})
                except Exception as e:
                    await ws.send_json({"type": "error", "message": f"Whisper: {e}"})
                continue
    except WebSocketDisconnect:
        print("[WS] HP terputus")

async def handle_chat(ws, payload):
    text = (payload.get("text") or "").strip()
    if not text:
        return
    convo = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": text},
    ]
    try:
        first = await groq_chat(convo)
        msg = first["choices"][0]["message"]
        if msg.get("tool_calls"):
            convo.append({"role": "assistant", "content": None, "tool_calls": msg["tool_calls"]})
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except Exception:
                    args = {}
                await ws.send_json({"type": "tool_start", "tool": name})
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(None, execute_tool, name, args)
                print(f"[CMD] {name}({args}) -> {result.get('status')}")
                await ws.send_json({
                    "type": "tool_result",
                    "tool": name,
                    "message": result.get("message", "Selesai"),
                    "status": result.get("status", "ok"),
                    "image": result.get("image"),
                })
                convo.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result)})
            second = await groq_chat(convo)
            final = second["choices"][0]["message"]
            if final.get("content"):
                await ws.send_json({"type": "ai_reply", "text": final["content"]})
        else:
            await ws.send_json({"type": "ai_reply", "text": msg.get("content", "(kosong)")})
    except Exception as e:
        await ws.send_json({"type": "error", "message": f"AI error: {e}"})

def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()

def open_qr_browser():
    time.sleep(2)
    ip = get_local_ip()
    webbrowser.open(f"http://{ip}:8000/qr")

if __name__ == "__main__":
    # otomatis buka layar QR di laptop
    threading.Thread(target=open_qr_browser, daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")