import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

app = FastAPI(title="ASTRA VirtualPhone API", version="0.3.0")
_configured_token = os.environ.get("API_TOKEN", "").strip()
API_TOKEN = (
    _configured_token
    if len(_configured_token) >= 32 and _configured_token != "change-this-to-a-long-random-secret"
    else secrets.token_urlsafe(48)
)
ADB_SERVER_SOCKET = os.environ.get("ADB_SERVER_SOCKET", "").strip()
MAX_APK_BYTES = 300 * 1024 * 1024
UPLOAD_DIR = Path("/tmp/astra-virtualphone-uploads")
UI_FILE = Path(__file__).with_name("ui.html")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class TapRequest(BaseModel):
    x: int = Field(ge=0, le=10000)
    y: int = Field(ge=0, le=10000)


class SwipeRequest(BaseModel):
    x1: int = Field(ge=0, le=10000)
    y1: int = Field(ge=0, le=10000)
    x2: int = Field(ge=0, le=10000)
    y2: int = Field(ge=0, le=10000)
    duration_ms: int = Field(default=300, ge=50, le=5000)


class KeyRequest(BaseModel):
    key: Literal["HOME", "BACK", "ENTER", "MENU", "POWER", "VOLUME_UP", "VOLUME_DOWN"]


class TextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=256)


def require_token(request: Request) -> None:
    supplied = request.cookies.get("astra_session") or request.headers.get("x-api-token", "")
    if not supplied or not secrets.compare_digest(supplied, API_TOKEN):
        raise HTTPException(status_code=401, detail="Session expired. Reload the dashboard to reconnect.")


def adb(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    if ADB_SERVER_SOCKET:
        env["ADB_SERVER_SOCKET"] = ADB_SERVER_SOCKET
    try:
        result = subprocess.run(["adb", *args], capture_output=True, timeout=timeout, env=env)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="ADB platform-tools are unavailable in this runtime")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="ADB command timed out")
    if result.returncode:
        message = result.stderr.decode(errors="replace")[-1500:]
        raise HTTPException(status_code=502, detail=f"ADB failed: {message}")
    return result


def connected_devices() -> list[str]:
    result = adb("devices")
    lines = result.stdout.decode(errors="replace").splitlines()[1:]
    return [line.split()[0] for line in lines if len(line.split()) >= 2 and line.split()[1] == "device"]


def selected_device(device_id: str | None = None) -> str:
    devices = connected_devices()
    if device_id:
        if device_id not in devices:
            raise HTTPException(status_code=404, detail="Requested ADB device is not connected and authorized")
        return device_id
    if not devices:
        raise HTTPException(status_code=503, detail="No authorized Android device is connected yet")
    return devices[0]


@app.get("/")
def dashboard():
    if not UI_FILE.is_file():
        raise HTTPException(status_code=503, detail="Web dashboard is not installed")
    return FileResponse(UI_FILE, media_type="text/html")


@app.post("/session")
def create_session(request: Request, response: Response):
    # Codespaces port visibility must remain Private. The browser receives an
    # HttpOnly same-origin cookie, so users never copy or expose an API token.
    response.set_cookie(
        key="astra_session",
        value=API_TOKEN,
        httponly=True,
        secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
        samesite="strict",
        max_age=12 * 60 * 60,
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "connected", "auth": "session-cookie"}


@app.get("/health")
def health():
    return {"status": "ok", "service": "astra-virtualphone-api", "version": "0.3.0"}


@app.get("/devices")
def devices(request: Request):
    require_token(request)
    result = adb("devices", "-l")
    rows = [line for line in result.stdout.decode(errors="replace").splitlines()[1:] if line.strip()]
    ready = [line.split()[0] for line in rows if len(line.split()) >= 2 and line.split()[1] == "device"]
    return {"devices": rows, "ready": ready, "adb": "available"}


@app.post("/install")
async def install_apk(request: Request, file: UploadFile = File(...), device_id: str | None = Query(default=None)):
    require_token(request)
    if not file.filename or not file.filename.lower().endswith(".apk"):
        raise HTTPException(status_code=400, detail="Upload an .apk file")
    device = selected_device(device_id)
    fd, temp_name = tempfile.mkstemp(suffix=".apk", dir=UPLOAD_DIR)
    size = 0
    try:
        with os.fdopen(fd, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_APK_BYTES:
                    raise HTTPException(status_code=413, detail="APK exceeds 300 MB limit")
                out.write(chunk)
        result = adb("-s", device, "install", "-r", temp_name, timeout=180)
        return {"device": device, "result": result.stdout.decode(errors="replace").strip() or "Install complete"}
    finally:
        Path(temp_name).unlink(missing_ok=True)
        await file.close()


@app.get("/screenshot")
def screenshot(request: Request, device_id: str | None = Query(default=None)):
    require_token(request)
    device = selected_device(device_id)
    result = adb("-s", device, "exec-out", "screencap", "-p", timeout=30)
    if not result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=502, detail="ADB returned an invalid screenshot")
    return Response(content=result.stdout, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/control/tap")
def control_tap(request: Request, payload: TapRequest, device_id: str | None = Query(default=None)):
    require_token(request)
    device = selected_device(device_id)
    adb("-s", device, "shell", "input", "tap", str(payload.x), str(payload.y))
    return {"device": device, "action": "tap", "x": payload.x, "y": payload.y}


@app.post("/control/swipe")
def control_swipe(request: Request, payload: SwipeRequest, device_id: str | None = Query(default=None)):
    require_token(request)
    device = selected_device(device_id)
    adb("-s", device, "shell", "input", "swipe", str(payload.x1), str(payload.y1), str(payload.x2), str(payload.y2), str(payload.duration_ms))
    return {"device": device, "action": "swipe"}


@app.post("/control/key")
def control_key(request: Request, payload: KeyRequest, device_id: str | None = Query(default=None)):
    require_token(request)
    device = selected_device(device_id)
    keycodes = {"HOME": "KEYCODE_HOME", "BACK": "KEYCODE_BACK", "ENTER": "KEYCODE_ENTER", "MENU": "KEYCODE_MENU", "POWER": "KEYCODE_POWER", "VOLUME_UP": "KEYCODE_VOLUME_UP", "VOLUME_DOWN": "KEYCODE_VOLUME_DOWN"}
    adb("-s", device, "shell", "input", "keyevent", keycodes[payload.key])
    return {"device": device, "action": "key", "key": payload.key}


@app.post("/control/text")
def control_text(request: Request, payload: TextRequest, device_id: str | None = Query(default=None)):
    require_token(request)
    if not re.fullmatch(r"[A-Za-z0-9 .,!?@#_+\-]*", payload.text):
        raise HTTPException(status_code=422, detail="Text contains unsupported characters")
    device = selected_device(device_id)
    encoded = payload.text.replace(" ", "%s")
    adb("-s", device, "shell", "input", "text", encoded)
    return {"device": device, "action": "text", "characters": len(payload.text)}
