# Read-only discovery for the pharmacy PC. Lists database services, listening ports and likely
# database files. It changes nothing, reads no file contents, and connects to no database.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\discovery.ps1 [-SearchRoot C:\,D:\]
param([string[]]$SearchRoot = @())

$ErrorActionPreference = "SilentlyContinue"
function Write-Section($title) { "`n== $title" }

Write-Section "Windows"
(Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version | Format-List | Out-String).Trim()

Write-Section "Database services"
Get-Service | Where-Object { $_.Name -match "MSSQL|SQLServer|MySQL|MariaDB|postgres|Firebird|Oracle|ibserver" } |
    Select-Object Name, DisplayName, Status | Format-Table -AutoSize | Out-String

Write-Section "Listening database ports (1433 SQL Server, 3306 MySQL, 5432 PostgreSQL, 3050 Firebird, 1521 Oracle)"
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 1433, 3306, 5432, 3050, 1521 } |
    Select-Object LocalAddress, LocalPort, @{n = "Process"; e = { (Get-Process -Id $_.OwningProcess).ProcessName } } |
    Sort-Object LocalPort -Unique | Format-Table -AutoSize | Out-String

if ($SearchRoot.Count -gt 0) {
    Write-Section "Database files (name, size, last written)"
    Get-ChildItem -Path $SearchRoot -Recurse -File -Include *.mdf, *.fdb, *.gdb, *.mdb, *.accdb, *.sqlite, *.db3 |
        Where-Object { $_.FullName -notmatch "\\Windows\\|\\AppData\\" } |
        Select-Object FullName, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } }, LastWriteTime |
        Format-Table -AutoSize | Out-String -Width 200
}
