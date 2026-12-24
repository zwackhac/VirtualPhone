# ASTRA VirtualPhone

A separate Android 14 virtual-device control project. This repository is independent of McDroid.

## Current status

- [x] FastAPI control backend and ADB device discovery
- [x] APK installation and screenshot endpoints
- [x] Browser dashboard with screen refresh, tap/swipe, key and text controls
- [x] Automated API tests and GitHub Actions CI workflow
- [ ] Android 14 emulator runtime provisioning
- [ ] End-to-end test against a real Android 14 emulator

**Important:** The API backend does not itself provide an Android emulator. It controls an Android device/emulator exposed through ADB. GitHub Codespaces does not guarantee KVM/nested-virtualization support, so the Android 14 emulator should run on a separate Linux VM with KVM. See [the emulator runtime guide](docs/emulator-runtime.md).

## Run the API in Codespaces

1. Open this repository in a GitHub Codespace.
2. Copy `.env.example` to `.env` and set a long random `API_TOKEN`.
3. Run `docker compose up --build`.
4. Keep forwarded port 8000 **Private**.
5. Open the forwarded port root URL for the dashboard, or `/docs` for API documentation.
6. Enter the API token in the dashboard. The page keeps it in memory only.

## API

All device/control routes require the `X-API-Token` header. `/health`, the static dashboard, and FastAPI documentation routes are public.

- `GET /health` — backend health
- `GET /devices` — ADB-connected devices
- `POST /install` — upload and install an APK (multipart field: `file`)
- `GET /screenshot` — capture a connected device's screen as PNG
- `POST /control/tap` — tap screen coordinates
- `POST /control/swipe` — swipe between coordinates
- `POST /control/key` — send an allowlisted key
- `POST /control/text` — type a limited safe character set

The API intentionally does not expose an unrestricted shell endpoint. Touch coordinates are bounded, keys are allowlisted, and typed text rejects shell metacharacters.

## Tests

Run locally with `pip install -r requirements.txt` followed by `pytest -q`. GitHub Actions runs the test suite on pushes and pull requests.

## ADB connection

Set `ADB_SERVER_SOCKET` to the private reachable ADB server socket if your emulator host exposes one (for example, `tcp:adb-host.internal:5037`). Never expose an unauthenticated ADB port to the public internet. See [docs/emulator-runtime.md](docs/emulator-runtime.md).
