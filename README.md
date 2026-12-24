# ASTRA VirtualPhone

A separate Android 14 virtual-device control project. This repository is independent of McDroid.

## Current status

- [x] Initial FastAPI control backend
- [x] ADB device discovery
- [x] APK installation endpoint
- [x] Screenshot endpoint
- [ ] Android 14 emulator runtime
- [ ] Browser-based remote screen and touch controls
- [ ] End-to-end testing in the selected cloud host

**Important:** The API backend does not itself provide an Android emulator. It connects to an Android device/emulator exposed through ADB. GitHub Codespaces may not provide the KVM/nested-virtualization support needed to run the Android Emulator locally, so the emulator runtime will be a separate service if required.

## Run in Codespaces

1. Open this repository in a GitHub Codespace.
2. Copy `.env.example` to `.env` and set a long random `API_TOKEN`.
3. Run `docker compose up --build`.
4. Keep forwarded port 8000 **Private**.
5. Check `/health`; API documentation is at `/docs`.

## API

All routes except `/health` require the `X-API-Token` header.

- `GET /health` — backend health
- `GET /devices` — ADB-connected devices
- `POST /install` — upload and install an APK (multipart field: `file`)
- `GET /screenshot` — capture the first connected device's screen as PNG

The backend intentionally does not expose an unrestricted shell endpoint.

## ADB connection

Set `ADB_SERVER_SOCKET` to the reachable ADB server socket if your emulator host exposes one (for example, `tcp:host.docker.internal:5037`). Network reachability and ADB authentication must be configured on the emulator host. Never expose an unauthenticated ADB port to the public internet.
