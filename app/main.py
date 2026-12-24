import os
import secrets
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

app = FastAPI(title="ASTRA VirtualPhone API", version="0.2.0")
API_TOKEN = os.environ.get("API_TOKEN", "")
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


def require_token(x_api_token: str | None) -> None:
    if not API_TOKEN or API_TOKEN == "change-this-to-a-long-random-secret":
        raise HTTPException(status_code=503, detail="Set a strong API_TOKEN in .env first")
    if not x_api_token or not secrets.compare_digest(x_api_token, API_TOKEN):
        raise HTTPException(status_code=401, detail="Invalid API token")


def adb(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    if ADB_SERVER_SOCKET:
        env["ADB_SERVER_SOCKET"] = ADB_SERVER_SOCKET
    try:
        result = subprocess.run(["adb", *args], capture_output=True, timeout=timeout, env=env)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="ADB platform-tools are unavailable")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="ADB command timed out")
    if result.returncode:
        message = result.stderr.decode(errors="replace")[-1500:]
        raise HTTPException(status_code=502, detail=f"ADB failed: {message}")
    return result


def connected_devices() -> list[str]:
    result = adb("devices")
    lines = result.stdout.decode(errors="replace").splitlines()[1:]
    return [
        line.split()[0]
        for line in lines
        if len(line.split()) >= 2 and line.split()[1] == "device"
    ]


def selected_device(device_id: str | None = None) -> str:
    devices = connected_devices()
    if device_id:
        if device_id not in devices:
            raise HTTPException(status_code=404, detail="Requested ADB device is not connected and authorized")
        return device_id
    if not devices:
        raise HTTPException(status_code=503, detail="No authorized ADB device connected")
    return devices[0]


@app.get("/")
def dashboard():
    if not UI_FILE.is_file():
        raise HTTPException(status_code=503, detail="Web dashboard is not installed")
    return FileResponse(UI_FILE, media_type="text/html")


@app.get("/health")
def health():
    return {"status": "ok", "service": "astra-virtualphone-api", "version": "0.2.0"}


@app.get("/devices")
def devices(x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    result = adb("devices", "-l")
    return {"devices": result.stdout.decode(errors="replace").splitlines()[1:]}


@app.post("/install")
async def install_apk(
    file: UploadFile = File(...),
    device_id: str | None = Query(default=None),
    x_api_token: str | None = Header(default=None),
):
    require_token(x_api_token)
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
def screenshot(
    device_id: str | None = Query(default=None),
    x_api_token: str | None = Header(default=None),
):
    require_token(x_api_token)
    device = selected_device(device_id)
    result = adb("-s", device, "exec-out", "screencap", "-p", timeout=30)
    if not result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=502, detail="ADB returned an invalid screenshot")
    return Response(content=result.stdout, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/control/tap")
def control_tap(request: TapRequest, device_id: str | None = Query(default=None), x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    device = selected_device(device_id)
    adb("-s", device, "shell", "input", "tap", str(request.x), str(request.y))
    return {"device": device, "action": "tap", "x": request.x, "y": request.y}


@app.post("/control/swipe")
def control_swipe(request: SwipeRequest, device_id: str | None = Query(default=None), x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    device = selected_device(device_id)
    adb("-s", device, "shell", "input", "swipe", str(request.x1), str(request.y1), str(request.x2), str(request.y2), str(request.duration_ms))
    return {"device": device, "action": "swipe"}


@app.post("/control/key")
def control_key(request: KeyRequest, device_id: str | None = Query(default=None), x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    device = selected_device(device_id)
    keycodes = {
        "HOME": "KEYCODE_HOME",
        "BACK": "KEYCODE_BACK",
        "ENTER": "KEYCODE_ENTER",
        "MENU": "KEYCODE_MENU",
        "POWER": "KEYCODE_POWER",
        "VOLUME_UP": "KEYCODE_VOLUME_UP",
        "VOLUME_DOWN": "KEYCODE_VOLUME_DOWN",
    }
    adb("-s", device, "shell", "input", "keyevent", keycodes[request.key])
    return {"device": device, "action": "key", "key": request.key}


@app.post("/control/text")
def control_text(request: TextRequest, device_id: str | None = Query(default=None), x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    device = selected_device(device_id)
    # Encode characters that have special meaning to Android's input command.
    encoded = request.text.replace("%", "%25").replace(" ", "%s").replace("&", "%26").replace("<", "%3C").replace(">", "%3E")
    adb("-s", device, "shell", "input", "text", encoded)
    return {"device": device, "action": "text", "characters": len(request.text)}
