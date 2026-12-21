# Register the Word/Excel -> PDF converter for the Chrome extension (current Windows user only, no admin needed).
# ASCII only on purpose.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$name = 'tw.edu.smes.gw_convert'
$regKeys = @(
  "HKCU:\Software\Google\Chrome\NativeMessagingHosts\$name",
  "HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\$name"
)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$manifestPath = Join-Path $here "$name.json"

# Chrome gives an unpacked extension (no "key" in manifest.json) an ID made from its folder path:
# SHA-256 of the UTF-16LE path (drive letter upper-cased), first 32 hex digits mapped 0-f -> a-p.
function Get-UnpackedId([string]$dir) {
  if ($dir.Length -ge 2 -and $dir[1] -eq ':') { $dir = $dir.Substring(0, 1).ToUpper() + $dir.Substring(1) }
  $sha = [Security.Cryptography.SHA256]::Create()
  $hash = $sha.ComputeHash([Text.Encoding]::Unicode.GetBytes($dir))
  $hex = -join ($hash[0..15] | ForEach-Object { $_.ToString('x2') })
  return -join ($hex.ToCharArray() | ForEach-Object { [char]([int][char]'a' + [Convert]::ToInt32([string]$_, 16)) })
}
$extDir = (Get-Item (Split-Path -Parent $here)).FullName.TrimEnd([char]92)
$extId = Get-UnpackedId $extDir

if ($Uninstall) {
  foreach ($k in $regKeys) { if (Test-Path $k) { Remove-Item $k -Force } }
  if (Test-Path $manifestPath) { Remove-Item $manifestPath -Force }
  Write-Host 'Converter removed.'
  exit 0
}

$manifest = [ordered]@{
  name            = $name
  description     = 'SMES gongwen: convert Office attachments to PDF with LibreOffice'
  path            = (Join-Path $here 'gw-convert-host.bat')
  type            = 'stdio'
  # Also allow the Chrome Web Store ID so a store-installed copy can call this host.
  allowed_origins = @("chrome-extension://$extId/", "chrome-extension://mgngigfchifffeiajgekeeadcoglcfbe/")
}
$json = $manifest | ConvertTo-Json -Depth 3
[IO.File]::WriteAllText($manifestPath, $json, (New-Object Text.UTF8Encoding($false)))
foreach ($k in $regKeys) {
  New-Item -Path $k -Force | Out-Null
  Set-ItemProperty -Path $k -Name '(default)' -Value $manifestPath
}

$lo = @(
  (Join-Path $env:ProgramFiles 'LibreOffice\program\soffice.com'),
  (Join-Path ${env:ProgramFiles(x86)} 'LibreOffice\program\soffice.com')
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
$hasWord = Test-Path 'HKLM:\SOFTWARE\Classes\Word.Application'
$hasExcel = Test-Path 'HKLM:\SOFTWARE\Classes\Excel.Application'

Write-Host 'Converter installed for Chrome and Edge.'
Write-Host "Manifest: $manifestPath"
Write-Host "Extension folder: $extDir"
Write-Host "Extension ID: $extId"
if ($lo) { Write-Host "Engine (primary): LibreOffice ($lo)" }
if ($hasWord -or $hasExcel) { Write-Host "Engine (Microsoft Office COM): Word=$hasWord, Excel=$hasExcel" }
if (-not $lo -and -not $hasWord -and -not $hasExcel) {
  Write-Host 'WARNING: Neither LibreOffice nor Microsoft Office found. Install LibreOffice (https://www.libreoffice.org/) or Microsoft Office.'
}
Write-Host 'If you move the extension folder, run this installer again.'
