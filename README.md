# ASTRA VirtualPhone V2

ASTRA is a separate Android-device dashboard project. It is independent of McDroid.

## V2 mobile experience

- Opens the dashboard without asking the user to copy an API token.
- Creates a random server-side token automatically and gives the browser a short-lived HttpOnly, same-origin session cookie.
- Automatically checks ADB and connected Android devices.
- Mobile-friendly screen, touch/swipe controls, key controls, text input, and APK upload.
- Keeps the API token out of the page and browser JavaScript.

## Security requirement

**Keep the GitHub Codespaces forwarded port Private.** The automatic browser-session bootstrap relies on the Codespaces private-port access gate. Do not change the forwarded port to Public or expose the service directly to the internet. The session cookie expires after 12 hours. An optional strong `API_TOKEN` environment variable can still be supplied for external API clients.

## Run in Codespaces

1. Open this branch in a GitHub Codespace.
2. Wait for the API container to start.
3. Open the forwarded port 8000. Keep its visibility set to **Private**.
4. The dashboard creates its browser session automatically; no token copy/paste is needed.

If port 8000 is already occupied by an older server, stop the older process/container or rebuild/restart the Codespace container so the V2 code is loaded. Do not start a second Uvicorn process on the same port.

## Current runtime limitation

V2 automates the dashboard session and ADB discovery. It does **not** create an Android 14 emulator by itself. An authorized Android device or an Android emulator reachable by ADB is still required. Codespaces does not guarantee nested virtualization/KVM, so a cloud Android emulator host may still be needed. Never expose ADB port 5037 publicly.

## API

- `GET /health` — health status
- `POST /session` — creates a 12-hour HttpOnly browser session cookie
- `GET /devices` — ADB-connected devices
- `POST /install` — upload and install an APK
- `GET /screenshot` — capture the connected device screen
- `POST /control/tap`, `/control/swipe`, `/control/key`, `/control/text` — restricted device controls

The API does not expose an arbitrary shell endpoint. Touch coordinates are bounded, keys are allowlisted, and text rejects shell metacharacters.

## Tests

```bash
pip install -r requirements.txt
pytest -q
```
