<#
.SYNOPSIS
Safely restore the verified StorePCShop backup into the Koyeb staging database.

.DESCRIPTION
Prompts for the database password as a SecureString and sends a temporary
Base64 representation through Docker's redirected stdin. The password is not
passed in Docker arguments, host environment variables, or files.

.EXAMPLE
Set-Location C:\Users\user\OneDrive\Desktop\Crm-система
.\scripts\restore_koyeb_staging.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$pgHost = [Environment]::GetEnvironmentVariable("STAGING_DB_HOST")
if (
    [string]::IsNullOrWhiteSpace($pgHost) -or
    [Uri]::CheckHostName($pgHost) -ne [UriHostNameType]::Dns -or
    -not $pgHost.EndsWith(".pg.koyeb.app", [StringComparison]::OrdinalIgnoreCase)
) {
    throw "STAGING_DB_HOST must be set to the approved Koyeb staging PostgreSQL hostname."
}

$databaseName = "storepcshop_staging"
$databaseUser = "storepcshop_app"
$backupDirectory = Join-Path $env:USERPROFILE "Desktop\StorePCShop-backups"
$backupPath = Join-Path $backupDirectory "storepcshop-staging-transfer.dump"

if (-not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
    throw "Backup file was not found at the expected location."
}

$backupItem = Get-Item -LiteralPath $backupPath
if ($backupItem.Length -le 0) {
    throw "Backup file is empty."
}

$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCommand) {
    throw "Docker CLI is not available."
}
$dockerPath = $dockerCommand.Source

$dockerEndpoint = & $dockerPath context inspect --format "{{.Endpoints.docker.Host}}" 2>$null
if ($LASTEXITCODE -ne 0 -or $dockerEndpoint -notlike "npipe://*") {
    throw "Docker context is not a local Windows named pipe; refusing to send credentials."
}

$dockerServerVersion = & $dockerPath info --format "{{.ServerVersion}}" 2>$null
if ($LASTEXITCODE -ne 0 -or -not $dockerServerVersion) {
    throw "Docker daemon is unavailable."
}

$imageId = & $dockerPath image inspect --format "{{.Id}}" postgres:16-alpine 2>$null
if ($LASTEXITCODE -ne 0 -or -not $imageId) {
    throw "Docker image postgres:16-alpine is not available locally."
}

$containerScript = @'
set -eu
set +x

IFS= read -r PGPASSWORD_BASE64 || {
    printf 'ERROR: password input was not received\n' >&2
    exit 64
}
[ -n "$PGPASSWORD_BASE64" ] || {
    printf 'ERROR: password input was empty\n' >&2
    exit 64
}

if ! PGPASSWORD=$(printf '%s' "$PGPASSWORD_BASE64" | base64 -d 2>/dev/null); then
    printf 'ERROR: password input could not be decoded\n' >&2
    exit 64
fi
unset PGPASSWORD_BASE64
[ -n "$PGPASSWORD" ] || {
    printf 'ERROR: decoded password was empty\n' >&2
    exit 64
}
export PGPASSWORD
trap 'unset PGPASSWORD' EXIT

if ! archive_listing=$(pg_restore --list /backup/storepcshop-staging-transfer.dump 2>&1); then
    printf 'ERROR: pg_restore --list failed\n' >&2
    exit 65
fi
ARCHIVE_TABLES=$(printf '%s\n' "$archive_listing" | awk '/^[0-9]+;[[:space:]]+[0-9]+[[:space:]]+[0-9]+[[:space:]]+TABLE[[:space:]]+public[[:space:]]/ { n++ } END { print n+0 }')
unset archive_listing
printf 'ARCHIVE_TABLES=%s\n' "$ARCHIVE_TABLES"
[ "$ARCHIVE_TABLES" = "35" ] || {
    printf 'ERROR: archive public table count is not 35\n' >&2
    exit 65
}

DB_ID=$(psql -X -v ON_ERROR_STOP=1 -Atc \
    "SELECT current_database() || '|' || current_user;")
printf 'DATABASE_IDENTITY=%s\n' "$DB_ID"
[ "$DB_ID" = "storepcshop_staging|storepcshop_app" ] || {
    printf 'ERROR: database identity mismatch; restore stopped\n' >&2
    exit 66
}

PG_VERSION=$(psql -X -v ON_ERROR_STOP=1 -Atc "SHOW server_version;")
printf 'POSTGRES_VERSION=%s\n' "$PG_VERSION"
case "$PG_VERSION" in
    16.*) ;;
    *)
        printf 'ERROR: target is not PostgreSQL 16; restore stopped\n' >&2
        exit 66
        ;;
esac

TABLES_BEFORE=$(psql -X -v ON_ERROR_STOP=1 -Atc \
    "SELECT count(*) FROM pg_tables WHERE schemaname='public';")
printf 'PUBLIC_TABLES_BEFORE=%s\n' "$TABLES_BEFORE"
[ "$TABLES_BEFORE" = "0" ] || {
    printf 'ERROR: target public schema is not empty; restore stopped\n' >&2
    exit 67
}

if ! pg_restore --no-owner --no-acl --exit-on-error --single-transaction \
    --dbname="$PGDATABASE" \
    /backup/storepcshop-staging-transfer.dump; then
    printf 'ERROR: pg_restore failed; restore transaction was rolled back\n' >&2
    exit 68
fi

TABLES_AFTER=$(psql -X -v ON_ERROR_STOP=1 -Atc \
    "SELECT count(*) FROM pg_tables WHERE schemaname='public';")
MIGRATIONS=$(psql -X -v ON_ERROR_STOP=1 -Atc \
    "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='django_migrations');")
SELECT_RESULT=$(psql -X -v ON_ERROR_STOP=1 -Atc "SELECT 1;")

printf 'PUBLIC_TABLES_AFTER=%s\n' "$TABLES_AFTER"
printf 'DJANGO_MIGRATIONS_EXISTS=%s\n' "$MIGRATIONS"
printf 'SELECT_1=%s\n' "$SELECT_RESULT"

[ "$TABLES_AFTER" = "$ARCHIVE_TABLES" ] || {
    printf 'ERROR: restored public table count differs from archive\n' >&2
    exit 69
}
[ "$MIGRATIONS" = "t" ] || {
    printf 'ERROR: django_migrations table is missing\n' >&2
    exit 69
}
[ "$SELECT_RESULT" = "1" ] || {
    printf 'ERROR: SELECT 1 did not return 1\n' >&2
    exit 69
}

printf 'RESTORE_CHECKS_PASSED\n'
'@

$securePassword = $null
$passwordPointer = [IntPtr]::Zero
$passwordCharacters = $null
$passwordBytes = $null
$encodedPassword = $null
$process = $null
$processStarted = $false
$processCompleted = $false

try {
    $securePassword = Read-Host "Koyeb staging database password" -AsSecureString
    if ($securePassword.Length -eq 0) {
        throw "Password cannot be empty."
    }

    $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToGlobalAllocUnicode($securePassword)
    $passwordCharacters = New-Object "char[]" $securePassword.Length
    [Runtime.InteropServices.Marshal]::Copy(
        $passwordPointer,
        $passwordCharacters,
        0,
        $passwordCharacters.Length
    )

    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    $passwordBytes = $utf8.GetBytes($passwordCharacters)
    $encodedLength = [int](4 * [Math]::Ceiling($passwordBytes.Length / 3.0))
    $encodedPassword = New-Object "char[]" $encodedLength
    [void][Convert]::ToBase64CharArray(
        $passwordBytes,
        0,
        $passwordBytes.Length,
        $encodedPassword,
        0
    )

    [Runtime.InteropServices.Marshal]::ZeroFreeGlobalAllocUnicode($passwordPointer)
    $passwordPointer = [IntPtr]::Zero
    [Array]::Clear($passwordCharacters, 0, $passwordCharacters.Length)
    $passwordCharacters = $null
    [Array]::Clear($passwordBytes, 0, $passwordBytes.Length)
    $passwordBytes = $null
    $securePassword.Dispose()
    $securePassword = $null

    $dockerArguments = @(
        "run",
        "--rm",
        "--pull=never",
        "-i",
        "--mount",
        "type=bind,source=$backupDirectory,target=/backup,readonly",
        "--env",
        "PGHOST=$pgHost",
        "--env",
        "PGPORT=5432",
        "--env",
        "PGUSER=$databaseUser",
        "--env",
        "PGDATABASE=$databaseName",
        "--env",
        "PGSSLMODE=require",
        "--env",
        "PGCONNECT_TIMEOUT=10",
        "postgres:16-alpine",
        "sh",
        "-c",
        $containerScript
    )

    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $dockerPath
    $startInfo.UseShellExecute = $false
    $startInfo.RedirectStandardInput = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $startInfo.CreateNoWindow = $true

    $argumentListProperty = $startInfo.GetType().GetProperty("ArgumentList")
    if ($argumentListProperty) {
        $argumentList = $argumentListProperty.GetValue($startInfo, $null)
        foreach ($argument in $dockerArguments) {
            [void]$argumentList.Add($argument)
        }
    }
    else {
        function ConvertTo-WindowsCommandLineArgument {
            param([AllowEmptyString()][string]$Value)

            if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') {
                return $Value
            }

            $builder = New-Object System.Text.StringBuilder
            [void]$builder.Append([char]34)
            $backslashCount = 0
            foreach ($character in $Value.ToCharArray()) {
                if ($character -eq [char]92) {
                    $backslashCount++
                    continue
                }
                if ($character -eq [char]34) {
                    if ($backslashCount -gt 0) {
                        [void]$builder.Append(([string][char]92) * (2 * $backslashCount))
                    }
                    [void]$builder.Append([char]92)
                    [void]$builder.Append([char]34)
                    $backslashCount = 0
                    continue
                }
                if ($backslashCount -gt 0) {
                    [void]$builder.Append(([string][char]92) * $backslashCount)
                    $backslashCount = 0
                }
                [void]$builder.Append($character)
            }
            if ($backslashCount -gt 0) {
                [void]$builder.Append(([string][char]92) * (2 * $backslashCount))
            }
            [void]$builder.Append([char]34)
            return $builder.ToString()
        }

        $startInfo.Arguments = (($dockerArguments | ForEach-Object {
            ConvertTo-WindowsCommandLineArgument $_
        }) -join " ")
    }

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $startInfo
    if (-not $process.Start()) {
        throw "Could not start Docker restore process."
    }
    $processStarted = $true

    $stdoutTask = $process.StandardOutput.ReadToEndAsync()
    $stderrTask = $process.StandardError.ReadToEndAsync()
    $process.StandardInput.Write($encodedPassword, 0, $encodedPassword.Length)
    $process.StandardInput.WriteLine()
    $process.StandardInput.Flush()
    $process.StandardInput.Close()
    [Array]::Clear($encodedPassword, 0, $encodedPassword.Length)
    $encodedPassword = $null

    $process.WaitForExit()
    $processCompleted = $true
    $stdout = $stdoutTask.GetAwaiter().GetResult()
    $stderr = $stderrTask.GetAwaiter().GetResult()

    if ($stdout) {
        Write-Output $stdout.TrimEnd()
    }
    if ($stderr) {
        [Console]::Error.WriteLine($stderr.Replace($pgHost, "<host>").TrimEnd())
    }
    if ($process.ExitCode -ne 0) {
        throw "Staging restore script failed with exit code $($process.ExitCode)."
    }
}
finally {
    if ($passwordPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeGlobalAllocUnicode($passwordPointer)
    }
    if ($passwordCharacters) {
        [Array]::Clear($passwordCharacters, 0, $passwordCharacters.Length)
    }
    if ($passwordBytes) {
        [Array]::Clear($passwordBytes, 0, $passwordBytes.Length)
    }
    if ($encodedPassword) {
        [Array]::Clear($encodedPassword, 0, $encodedPassword.Length)
    }
    if ($securePassword) {
        $securePassword.Dispose()
    }
    if ($processStarted -and -not $processCompleted -and -not $process.HasExited) {
        $process.Kill()
        $process.WaitForExit()
    }
    if ($process) {
        $process.Dispose()
    }
}
