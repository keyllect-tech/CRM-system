# Tauri desktop shell

The Windows app is a thin Tauri 2 shell around the shared React frontend. It does not create or bundle a local business-data database. Configure the store server's HTTPS LAN URL at build time; all installed clients use the same backend and PostgreSQL database.

## Development

Install Rust stable, Microsoft C++ Build Tools, and WebView2 Runtime. Install Tauri CLI:

```powershell
cargo install tauri-cli --version "^2"
cd frontend
npm install
cd ..\desktop
cargo tauri dev
```

## Windows installer

Build a release from the repository root with the API HTTPS origin:

```powershell
.\scripts\build-desktop.ps1 -ApiBaseUrl "https://<api-domain>"
```

For LAN, use the reserved store IP and trust its verified Caddy CA on each client. For Koyeb, use the Service's HTTPS public domain. The build script rejects HTTP, loopback, URL paths, and credentials. See `docs/DEPLOYMENT.md` and `docs/KOYEB_DEPLOYMENT.md`.

The NSIS installer is generated under `desktop\target\release\bundle\nsis`. Code signing, updater endpoint/public key and release automation must be configured before production distribution. Auto-update is intentionally not enabled without release infrastructure and signing keys.
