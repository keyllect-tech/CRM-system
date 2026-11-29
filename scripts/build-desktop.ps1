param(
    [Parameter(Mandatory = $true)]
    [string]$ApiBaseUrl
)

$ErrorActionPreference = "Stop"

try {
    $apiUri = [Uri]::new($ApiBaseUrl, [UriKind]::Absolute)
}
catch {
    throw "ApiBaseUrl must be an absolute HTTPS origin for the CRM API."
}

if (
    $apiUri.Scheme -ne "https" -or
    $apiUri.UserInfo -or
    $apiUri.AbsolutePath -ne "/" -or
    $apiUri.Query -or
    $apiUri.Fragment -or
    $apiUri.Host -match '(^|\.)localhost\.?$' -or
    $apiUri.IsLoopback
) {
    throw "ApiBaseUrl must be a non-loopback HTTPS origin with no path or credentials."
}

$root = Split-Path -Parent $PSScriptRoot
$env:VITE_API_BASE_URL = $apiUri.GetLeftPart([UriPartial]::Authority)

Push-Location (Join-Path $root "desktop")
try {
    cargo tauri build
    if ($LASTEXITCODE -ne 0) { throw "Tauri Windows installer build failed." }
}
finally {
    Pop-Location
}
