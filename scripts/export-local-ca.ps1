param(
    [string]$Destination = (Join-Path (Split-Path -Parent $PSScriptRoot) "storepcshop-local-root.crt")
)

$ErrorActionPreference = "Stop"
$destinationPath = [System.IO.Path]::GetFullPath($Destination)
if (Test-Path $destinationPath) {
    throw "Destination already exists. Choose a new path; the existing file was not changed."
}

docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt $destinationPath
if ($LASTEXITCODE -ne 0) {
    throw "Could not export the local Caddy root certificate. Check that the caddy service is running."
}

Write-Output "Exported the public local CA certificate to $destinationPath"
Write-Output "Install it on each client PC only after verifying its fingerprint with the server administrator."
