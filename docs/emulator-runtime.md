# Android 14 emulator runtime

## Why it is separate

The API container is an ADB client, not an Android operating system. A full Android Emulator needs a compatible Linux host with hardware virtualization/KVM. GitHub Codespaces does not guarantee nested virtualization or `/dev/kvm`, so an emulator inside the Codespace may fail or be very slow.

## Supported topology

Run an Android 14 (API 34) AVD on a trusted Linux VM with KVM enabled. Keep the ADB server reachable only through a private network or SSH tunnel. Never publish TCP 5037 to the public internet.

1. Install Android SDK command-line tools and platform-tools on the Linux VM.
2. Create an AVD named `astra_api34` using an Android 14 / API 34 system image.
3. Verify KVM is available to the VM and the emulator user.
4. Start the emulator headlessly:

```bash
emulator -avd astra_api34 -no-window -no-audio -gpu swiftshader_indirect -no-boot-anim
```

5. Confirm boot and API level:

```bash
adb devices
adb -s emulator-5554 shell getprop ro.build.version.sdk
```

The SDK level should report `34`. Configure the API container `ADB_SERVER_SOCKET` to a private reachable ADB server endpoint (for example `tcp:adb-host.internal:5037`). Keep the ADB server private; use a private network or SSH tunnel.

## Security checklist

- Never expose an unauthenticated ADB port to the public internet.
- Keep the API port private and set a long random `API_TOKEN`.
- Use a dedicated VM/account for emulator testing.
- Do not add an unrestricted shell endpoint to the API.

## Current limitation

This repository does not provision a paid VM or create an AVD automatically. The project owner must supply the emulator host. Once private ADB connectivity is available, the dashboard can discover the emulator, display screenshots, send touch/key/text input, and install APKs.
