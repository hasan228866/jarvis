import os
import sys
import time
import base64
import io
import platform
import subprocess
import webbrowser
import pyautogui
import pyperclip
from PIL import ImageGrab
import requests

# ============ SPOTIFY (opsional) ============
SPOTIFY_CLIENT_ID = "GANTI_CLIENT_ID"
SPOTIFY_CLIENT_SECRET = "GANTI_CLIENT_SECRET"
# =============================================

TOOL_DEFINITIONS = [
    {"type": "function", "function": {
        "name": "open_app",
        "description": "Buka aplikasi apa pun di komputer. Bisa nama pendek (chrome, notepad, spotify, explorer, cmd, code) atau path lengkap .exe.",
        "parameters": {"type": "object", "properties": {
            "target": {"type": "string", "description": "Nama aplikasi atau path lengkap"}
        }, "required": ["target"]}
    }},
    {"type": "function", "function": {
        "name": "open_url",
        "description": "Buka URL di browser default",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"}
        }, "required": ["url"]}
    }},
    {"type": "function", "function": {
        "name": "type_text",
        "description": "Ketik teks di jendela yang sedang aktif",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string"}
        }, "required": ["text"]}
    }},
    {"type": "function", "function": {
        "name": "press_key",
        "description": "Tekan tombol atau kombinasi. Contoh: 'enter', 'esc', 'ctrl+c', 'alt+tab', 'win+d', 'ctrl+shift+t'.",
        "parameters": {"type": "object", "properties": {
            "keys": {"type": "string"}
        }, "required": ["keys"]}
    }},
    {"type": "function", "function": {
        "name": "click",
        "description": "Klik mouse di posisi tertentu atau di posisi sekarang. button: left/right/double.",
        "parameters": {"type": "object", "properties": {
            "x": {"type": "integer"},
            "y": {"type": "integer"},
            "button": {"type": "string", "enum": ["left", "right", "double"]}
        }}
    }},
    {"type": "function", "function": {
        "name": "scroll",
        "description": "Scroll ke atas atau bawah. amount positif = bawah, negatif = atas.",
        "parameters": {"type": "object", "properties": {
            "amount": {"type": "integer"}
        }, "required": ["amount"]}
    }},
    {"type": "function", "function": {
        "name": "screenshot",
        "description": "Ambil screenshot layar. Hasilnya akan ditampilkan di HP.",
        "parameters": {"type": "object", "properties": {}}
    }},
    {"type": "function", "function": {
        "name": "volume",
        "description": "Atur volume (0-100), atau mute/unmute.",
        "parameters": {"type": "object", "properties": {
            "level": {"type": "integer"},
            "mute": {"type": "boolean"}
        }}
    }},
    {"type": "function", "function": {
        "name": "media_control",
        "description": "Kontrol pemutar musik: play_pause, next, prev, stop.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["play_pause", "next", "prev", "stop"]}
        }, "required": ["action"]}
    }},
    {"type": "function", "function": {
        "name": "play_spotify",
        "description": "Cari dan putar lagu di Spotify. Contoh query: 'Hindia', 'Evaluasi Hindia'.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}
        }, "required": ["query"]}
    }},
    {"type": "function", "function": {
        "name": "clipboard",
        "description": "Baca atau tulis clipboard. action: 'get' atau 'set'.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["get", "set"]},
            "text": {"type": "string"}
        }, "required": ["action"]}
    }},
    {"type": "function", "function": {
        "name": "lock",
        "description": "Kunci layar komputer",
        "parameters": {"type": "object", "properties": {}}
    }},
    {"type": "function", "function": {
        "name": "run_command",
        "description": "Jalankan perintah shell di komputer. Bisa untuk buka file, cek info, dll.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"}
        }, "required": ["command"]}
    }},
]

APP_ALIASES = {
    "chrome": "chrome", "google chrome": "chrome",
    "notepad": "notepad", "calc": "calc", "calculator": "calc",
    "cmd": "cmd", "command prompt": "cmd",
    "explorer": "explorer", "file explorer": "explorer",
    "spotify": "spotify",
    "code": "code", "vscode": "code", "vs code": "code",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "edge": "msedge", "firefox": "firefox",
    "paint": "mspaint", "task manager": "taskmgr",
}

_spotify_cache = {"token": None, "expires": 0}

def _spotify_token():
    if _spotify_cache["token"] and time.time() < _spotify_cache["expires"] - 60:
        return _spotify_cache["token"]
    try:
        import base64
        auth = base64.b64encode(f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}".encode()).decode()
        r = requests.post("https://accounts.spotify.com/api/token",
                          headers={"Authorization": f"Basic {auth}"},
                          data={"grant_type": "client_credentials"}, timeout=10)
        d = r.json()
        if "access_token" in d:
            _spotify_cache["token"] = d["access_token"]
            _spotify_cache["expires"] = time.time() + d.get("expires_in", 3600)
            return d["access_token"]
    except Exception:
        pass
    return None

def _play_spotify(query):
    if SPOTIFY_CLIENT_ID.startswith("GANTI"):
        return {"status": "error", "message": "Spotify belum diset. Isi SPOTIFY_CLIENT_ID dan SPOTIFY_CLIENT_SECRET di tools.py."}
    token = _spotify_token()
    if not token:
        return {"status": "error", "message": "Gagal auth ke Spotify"}
    try:
        r = requests.get("https://api.spotify.com/v1/search",
                         headers={"Authorization": f"Bearer {token}"},
                         params={"q": query, "type": "track", "limit": 1}, timeout=10)
        items = r.json().get("tracks", {}).get("items", [])
        if not items:
            return {"status": "error", "message": f"Lagu '{query}' tidak ditemukan"}
        t = items[0]
        uri = t["uri"]
        if platform.system() == "Windows":
            os.startfile(uri)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", uri])
        else:
            subprocess.Popen(["xdg-open", uri])
        artist = ", ".join(a["name"] for a in t["artists"])
        return {"status": "ok", "message": f"Memutar '{t['name']}' oleh {artist}"}
    except Exception as e:
        return {"status": "error", "message": f"Spotify: {e}"}

def _open_app(target):
    t = target.strip()
    # kalau path file ada langsung
    if os.path.exists(t):
        if platform.system() == "Windows":
            os.startfile(t)
        else:
            subprocess.Popen([t])
        return {"status": "ok", "message": f"Membuka {t}"}
    low = t.lower()
    exe = APP_ALIASES.get(low, t)
    try:
        if platform.system() == "Windows":
            subprocess.Popen(exe, shell=True)
        else:
            subprocess.Popen(exe, shell=True)
        return {"status": "ok", "message": f"Membuka {target}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def _press(keys):
    parts = [p.strip().lower() for p in keys.split("+")]
    if len(parts) == 1:
        pyautogui.press(parts[0])
    else:
        pyautogui.hotkey(*parts)
    return {"status": "ok", "message": f"Tombol ditekan: {keys}"}

def _click(x=None, y=None, button="left"):
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.2)
    if button == "double":
        pyautogui.doubleClick()
    elif button == "right":
        pyautogui.rightClick()
    else:
        pyautogui.click()
    return {"status": "ok", "message": "Klik"}

def _scroll(amount):
    pyautogui.scroll(int(amount))
    return {"status": "ok", "message": f"Scroll {amount}"}

def _screenshot():
    img = ImageGrab.grab()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    return {"status": "ok", "message": "Screenshot diambil",
            "image": "data:image/png;base64," + b64}

def _volume(level=None, mute=None):
    if mute is True:
        pyautogui.press("volumemute")
        return {"status": "ok", "message": "Volume di-mute"}
    if level is not None:
        for _ in range(50):
            pyautogui.press("volumedown")
        for _ in range(int(level / 2)):
            pyautogui.press("volumeup")
        return {"status": "ok", "message": f"Volume ~{level}%"}
    return {"status": "error", "message": "Butuh level atau mute"}

def _media(action):
    m = {"play_pause": "playpause", "next": "nexttrack", "prev": "prevtrack", "stop": "stop"}
    key = m.get(action)
    if not key:
        return {"status": "error", "message": f"Aksi tidak dikenal: {action}"}
    pyautogui.press(key)
    return {"status": "ok", "message": f"Media: {action}"}

def _clipboard(action, text=None):
    if action == "get":
        return {"status": "ok", "message": "Isi clipboard", "text": pyperclip.paste()}
    if action == "set":
        pyperclip.copy(text or "")
        return {"status": "ok", "message": "Clipboard ditulis"}
    return {"status": "error", "message": "Aksi tidak valid"}

def _lock():
    if platform.system() == "Windows":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
    elif platform.system() == "Darwin":
        subprocess.Popen(["/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession", "-suspend"])
    else:
        subprocess.Popen(["loginctl", "lock-session"])
    return {"status": "ok", "message": "Layar dikunci"}

def execute_tool(name, args):
    try:
        if name == "open_app": return _open_app(args["target"])
        if name == "open_url":
            webbrowser.open(args["url"])
            return {"status": "ok", "message": f"Membuka {args['url']}"}
        if name == "type_text":
            pyautogui.write(args["text"], interval=0.03)
            return {"status": "ok", "message": "Teks diketik"}
        if name == "press_key": return _press(args["keys"])
        if name == "click": return _click(args.get("x"), args.get("y"), args.get("button", "left"))
        if name == "scroll": return _scroll(args["amount"])
        if name == "screenshot": return _screenshot()
        if name == "volume": return _volume(args.get("level"), args.get("mute"))
        if name == "media_control": return _media(args["action"])
        if name == "play_spotify": return _play_spotify(args["query"])
        if name == "clipboard": return _clipboard(args["action"], args.get("text"))
        if name == "lock": return _lock()
        if name == "run_command":
            r = subprocess.run(args["command"], shell=True, capture_output=True, text=True, timeout=30)
            return {"status": "ok", "message": f"Command: {args['command'][:40]}",
                    "stdout": r.stdout[:1500], "stderr": r.stderr[:300]}
        return {"status": "error", "message": f"Tool tidak dikenal: {name}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}