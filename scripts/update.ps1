<#
Update this installation to the code that is now in this folder, or go back to the version before it.
The same steps as scripts/update.sh, for Windows PowerShell 5.1 and later (see docs/RUNBOOK.md):

  powershell -ExecutionPolicy Bypass -File scripts\update.ps1
  powershell -ExecutionPolicy Bypass -File scripts\update.ps1 -Rollback

  -AgeKey FILE                private key, when backups are encrypted (used to verify and restore, not stored)
  -AcceptUnverifiedBackup     go on with an encrypted backup that cannot be checked without its key
  -YesRestore                 do not ask before the pre-update backup takes the place of the database

On failure it returns to the previous version by itself. It never deletes a volume, a backup or a database: when the
database must go back too, the current one is renamed and kept.
Exit: 0 done, 1 failed and back on the previous version (or nothing was changed), 2 needs a person.
#>
param([switch]$Rollback, [string]$AgeKey = "", [switch]$AcceptUnverifiedBackup, [switch]$YesRestore)
$ErrorActionPreference = "Stop"
if ($AgeKey) { $AgeKey = (Resolve-Path -LiteralPath $AgeKey).Path }
Set-Location (Join-Path $PSScriptRoot "..")
$EnvFile = if ($env:ENV_FILE) { $env:ENV_FILE } else { ".env" }
$State = ".update-state"
$KeyMount = @(); if ($AgeKey) { $KeyMount = @("-v", "${AgeKey}:/age-key.txt:ro") }

function Step($text) { Write-Host "`n== $text" }
function Stop-Here($text, $code = 1) { Write-Host "`nSTOPPED: $text"; exit $code }
function Test-Ok { return ($LASTEXITCODE -eq 0) }
function Invoke-Compose { & docker compose --env-file $EnvFile @args }
# A one-off container of the version that was built last. It does not start or touch other services.
function Invoke-Tool { & docker compose --env-file $EnvFile run --rm --no-deps -T @KeyMount backend @args }
function Get-ImageOf($service) {
  $id = @(Invoke-Compose ps -aq $service)[0]
  return (& docker inspect -f '{{.Config.Image}}' $id)
}
function Get-Layers($image) { return (& docker image inspect -f '{{.RootFS.Layers}}' $image) }

function Test-Healthy($version = "any") {
  $code = "import json,sys,urllib.request as u; d=json.load(u.urlopen('http://localhost:8000/health',timeout=5)); sys.exit(d['status']!='ok' or sys.argv[1] not in ('any',d.get('version')))"
  Invoke-Compose exec -T backend python -c $code $version | Out-Host
  if (-not (Test-Ok)) { return $false }
  Invoke-Compose exec -T frontend wget -q -O /dev/null http://127.0.0.1/api/health | Out-Host
  return (Test-Ok)
}
function Start-Site {
  foreach ($service in "backend", "frontend") {
    Invoke-Compose up -d --no-build --no-deps --wait $service | Out-Host
    if (-not (Test-Ok)) { return $false }
  }
  return $true
}

function Stop-ByHand {
  Write-Host @"

The dashboard is stopped. Nothing was deleted. To go back to the previous version by hand:
  1. Its images are kept as $($info.BACKEND_IMAGE):previous and $($info.FRONTEND_IMAGE):previous.
  2. The backup taken before the update is $($info.BACKUP_FILE) (volume "backups", /app/backups).
  3. Run: scripts\update.ps1 -Rollback      (it asks before it changes the database)
"@
  exit 2
}

function Undo-Update {
  Step "going back to version $($info.OLD_VERSION)"
  Invoke-Compose stop frontend backend
  $now = Invoke-Tool python -m app.backup revision
  if (-not (Test-Ok)) { Stop-ByHand }
  if ("$now".Trim() -ne $info.OLD_REVISION) {
    Write-Host "The database was changed by the update (schema $now, the previous version needs $($info.OLD_REVISION))."
    Write-Host "Going back puts the backup $($info.BACKUP_FILE) in its place. What was entered in the app after that backup will"
    Write-Host "not be visible; the current database is kept beside it under another name."
    if (-not $YesRestore) {
      $answer = ""
      try { $answer = Read-Host "Type RESTORE to go on" } catch { Write-Host "Not asked, because nobody is at the keyboard." }
      if ($answer -cne "RESTORE") { Stop-ByHand }
    }
    $stamp = Get-Date -Format "yyyyMMddHHmmss"
    $restore = @("python", "-m", "app.backup", "restore-new", "/app/backups/$($info.BACKUP_FILE)", "restored_$stamp")
    if ($AgeKey) { $restore += "/age-key.txt" }
    Invoke-Tool @restore | Out-Host
    if (-not (Test-Ok)) { Stop-ByHand }
    Invoke-Tool python -m app.backup swap "restored_$stamp" "replaced_$stamp" | Out-Host
    if (-not (Test-Ok)) { Stop-ByHand }
  }
  foreach ($image in $info.BACKEND_IMAGE, $info.FRONTEND_IMAGE) {
    & docker tag "${image}:previous" $image
    if (-not (Test-Ok)) { Stop-ByHand }
  }
  if (-not (Start-Site)) { Stop-ByHand }
  if (-not (Test-Healthy)) { Stop-ByHand }
  Move-Item -Force $State "$State.undone"
  Write-Host "Version $($info.OLD_VERSION) is running again."
  Write-Host "This folder still holds the new files: put the previous ones back before the next 'docker compose up --build'."
}

# Without PHARMACY_TZ every docker compose command fails, so say first what to do.
if (-not (Test-Path $EnvFile)) { Stop-Here "$EnvFile is missing" }
if (-not $env:PHARMACY_TZ -and -not (Select-String -Path $EnvFile -Pattern '^PHARMACY_TZ=[^\s#]' -Quiet)) {
  Stop-Here @"
PHARMACY_TZ is not set in $EnvFile. Nothing was changed.
Add one line with the pharmacy's own time zone (an IANA name), for example:
  PHARMACY_TZ=Africa/Cairo
It must be the zone the pharmacy system records its sales in: with another one, sales land in the wrong day or shift.
Then run this script again, and afterwards use Admin > Data source > Check the connection, which compares the clocks.
"@
}

if ($Rollback) {
  if (-not (Test-Path $State)) { Stop-Here "there is no update to undo ($State is missing)" }
  $info = @{}
  foreach ($line in Get-Content $State) { $key, $value = $line -split "=", 2; if ($key) { $info[$key] = $value } }
  Undo-Update
  exit 0
}

Step "check that the current version is running"
foreach ($service in "db", "backend", "frontend") {
  if (-not (Invoke-Compose ps -q --status running $service)) { Stop-Here "$service is not running. Start the current version first: docker compose up -d" }
}
$info = [ordered]@{ OLD_VERSION = "unknown"; OLD_REVISION = ""; BACKUP_FILE = ""; BACKEND_IMAGE = (Get-ImageOf backend); FRONTEND_IMAGE = (Get-ImageOf frontend) }
$found = Invoke-Compose exec -T backend python -c "from app.version import VERSION; print(VERSION)"
if (Test-Ok) { $info.OLD_VERSION = "$found".Trim() }
$NewVersion = [regex]::Match((Get-Content -Raw backend\app\version.py), 'VERSION = "([^"]+)"').Groups[1].Value
Write-Host "running: $($info.OLD_VERSION), in this folder: $NewVersion"
$images = @($info.BACKEND_IMAGE, $info.FRONTEND_IMAGE)
foreach ($image in $images) { & docker tag $image "${image}:before-update"; if (-not (Test-Ok)) { Stop-Here "could not tag $image" } }
function Reset-Tags { foreach ($image in $images) { & docker tag "${image}:before-update" $image } }
function Undo-Build($text) { Reset-Tags; Stop-Here "$text. The current version was not changed." }

Step "build the new version (the current one keeps running)"
Invoke-Compose build backend frontend
if (-not (Test-Ok)) { Undo-Build "the build failed" }
# an unknown zone name would silently mean UTC
Invoke-Tool python -c "import os,zoneinfo; zoneinfo.ZoneInfo(os.environ['TZ'])"
if (-not (Test-Ok)) { Undo-Build "PHARMACY_TZ in $EnvFile is not a known time zone (example: Africa/Cairo)" }
$revision = Invoke-Tool python -m app.backup revision
if (-not (Test-Ok)) { Undo-Build "could not read the database" }
$info.OLD_REVISION = "$revision".Trim()

$changed = $images | Where-Object { (Get-Layers $_) -ne (Get-Layers "${_}:before-update") }
if (-not $changed) { Reset-Tags; Write-Host "This version is already running. Nothing to do."; exit 0 }

Step "back up and verify (the dashboard is closed from here on)"
function Undo-Backup($text) { Invoke-Compose start frontend; Undo-Build $text }
Invoke-Compose stop frontend
$out = Invoke-Compose exec -T backend python -m app.backup run
if (-not (Test-Ok)) { Undo-Backup "the backup failed" }
$info.BACKUP_FILE = [regex]::Match("$out", "'file_name': '([^']+)'").Groups[1].Value
if (-not $info.BACKUP_FILE) { Undo-Backup "the backup failed" }
Write-Host $out
$verify = @("python", "-m", "app.backup", "verify", "/app/backups/$($info.BACKUP_FILE)")
if ($info.BACKUP_FILE.EndsWith(".age") -and -not $AgeKey) {
  if (-not $AcceptUnverifiedBackup) { Undo-Backup "the backup is encrypted: give -AgeKey FILE, or -AcceptUnverifiedBackup" }
  Write-Host "NOT VERIFIED: the backup is encrypted and no key was given."
} else {
  if ($info.BACKUP_FILE.EndsWith(".age")) { $verify += "/age-key.txt" }
  Invoke-Tool @verify
  if (-not (Test-Ok)) { Undo-Backup "the backup could not be verified" }
}

foreach ($image in $images) { & docker tag "${image}:before-update" "${image}:previous" }
($info.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) | Set-Content -Encoding ascii $State
function Stop-Failed($text) {
  Write-Host "`nFAILED: $text"
  Invoke-Compose logs --tail 30 backend
  Undo-Update
  Stop-Here "the update failed ($text); the previous version is running"
}

Step "migrate the database"
Invoke-Compose stop backend
Invoke-Tool alembic upgrade head
if (-not (Test-Ok)) { Stop-Failed "the migration failed" }

Step "start and check version $NewVersion"
if (-not (Start-Site)) { Stop-Failed "the new version did not start" }
if (-not (Test-Healthy $NewVersion)) { Stop-Failed "the health check failed" }

Step "done: version $NewVersion is running"
Write-Host "To return to $($info.OLD_VERSION): scripts\update.ps1 -Rollback   (kept: its images and the backup $($info.BACKUP_FILE))"
