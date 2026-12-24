import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import Response

app = FastAPI(title="ASTRA VirtualPhone API", version="0.1.0")
API_TOKEN = os.environ.get("API_TOKEN", "")
ADB_SERVER_SOCKET = os.environ.get("ADB_SERVER_SOCKET", "").strip()
MAX_APK_BYTES = 300 * 1024 * 1024
UPLOAD_DIR = Path("/app/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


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


def first_device() -> str:
    result = adb("devices")
    lines = result.stdout.decode(errors="replace").splitlines()[1:]
    devices = [line.split()[0] for line in lines if len(line.split()) >= 2 and line.split()[1] == "device"]
    if not devices:
        raise HTTPException(status_code=503, detail="No authorized ADB device connected")
    return devices[0]


@app.get("/health")
def health():
    return {"status": "ok", "service": "astra-virtualphone-api", "version": "0.1.0"}


@app.get("/devices")
def devices(x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    result = adb("devices", "-l")
    return {"devices": result.stdout.decode(errors="replace").splitlines()[1:]}


@app.post("/install")
async def install_apk(file: UploadFile = File(...), x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    if not file.filename or not file.filename.lower().endswith(".apk"):
        raise HTTPException(status_code=400, detail="Upload an .apk file")
    device = first_device()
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
def screenshot(x_api_token: str | None = Header(default=None)):
    require_token(x_api_token)
    device = first_device()
    result = adb("-s", device, "exec-out", "screencap", "-p", timeout=30)
    return Response(content=result.stdout, media_type="image/png", headers={"Cache-Control": "no-store"})
