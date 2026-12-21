# Native messaging host: convert Office files (doc/docx/xls/xlsx/ppt/pptx/rtf) to PDF with LibreOffice.
# Protocol (Chrome native messaging, 4-byte little-endian length + UTF-8 JSON):
#   in : {"type":"convert","ext":".doc","data":"<base64>"}
#   out: {"type":"chunk","i":0,"n":2,"data":"<base64 part>"} ... then {"type":"done","size":12345}
#        or {"type":"error","code":"NO_LIBREOFFICE|BAD_INPUT|TIMEOUT|FAILED","message":"..."}
# ASCII only on purpose (Windows PowerShell 5.1 reads scripts in the ANSI code page).
$ErrorActionPreference = 'Stop'
$stdin = [Console]::OpenStandardInput()
$stdout = [Console]::OpenStandardOutput()

function Read-Exact([int]$count) {
  $buf = New-Object byte[] $count
  $n = 0
  while ($n -lt $count) {
    $r = $stdin.Read($buf, $n, $count - $n)
    if ($r -le 0) { return $null }
    $n += $r
  }
  return ,$buf
}

function Send-Raw([string]$json) {
  $bytes = [Text.Encoding]::UTF8.GetBytes($json)
  $stdout.Write([BitConverter]::GetBytes([int]$bytes.Length), 0, 4)
  $stdout.Write($bytes, 0, $bytes.Length)
  $stdout.Flush()
}

function Send-Error([string]$code, [string]$message) {
  $m = ($message -replace '[\\"]', ' ' -replace '[\r\n\t]', ' ')
  Send-Raw ('{"type":"error","code":"' + $code + '","message":"' + $m + '"}')
}

function Find-Soffice {
  $cands = @(
    (Join-Path $env:ProgramFiles 'LibreOffice\program\soffice.com'),
    (Join-Path ${env:ProgramFiles(x86)} 'LibreOffice\program\soffice.com')
  )
  foreach ($k in @('HKLM:\SOFTWARE\LibreOffice\UNO\InstallPath', 'HKLM:\SOFTWARE\WOW6432Node\LibreOffice\UNO\InstallPath')) {
    try {
      $v = (Get-ItemProperty -Path $k -ErrorAction Stop).'(default)'
      if ($v) { $cands += (Join-Path $v 'soffice.com') }
    } catch { }
  }
  foreach ($c in $cands) { if ($c -and (Test-Path $c)) { return $c } }
  return $null
}

function Convert-WithOffice([string]$ext, [string]$inPath, [string]$pdfPath) {
  if ($ext -in @('.doc', '.docx', '.rtf', '.odt')) {
    $app = $null; $doc = $null
    try {
      $app = New-Object -ComObject Word.Application
      $app.Visible = $false
      $app.DisplayAlerts = 0
      $doc = $app.Documents.Open($inPath, $false, $true)
      $doc.ExportAsFixedFormat($pdfPath, 17)
      return (Test-Path $pdfPath)
    } finally {
      if ($doc) { try { $doc.Close($false) } catch { }; try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($doc) } catch { } }
      if ($app) { try { $app.Quit() } catch { }; try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) } catch { } }
    }
  }
  if ($ext -in @('.xls', '.xlsx', '.ods')) {
    $app = $null; $wb = $null
    try {
      $app = New-Object -ComObject Excel.Application
      $app.Visible = $false
      $app.DisplayAlerts = $false
      $wb = $app.Workbooks.Open($inPath, 0, $true)
      $wb.ExportAsFixedFormat(0, $pdfPath)
      return (Test-Path $pdfPath)
    } finally {
      if ($wb) { try { $wb.Close($false) } catch { }; try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($wb) } catch { } }
      if ($app) { try { $app.Quit() } catch { }; try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) } catch { } }
    }
  }
  if ($ext -in @('.ppt', '.pptx', '.odp')) {
    $app = $null; $pres = $null
    try {
      $app = New-Object -ComObject PowerPoint.Application
      $pres = $app.Presentations.Open($inPath, -1, 0, 0)
      $pres.SaveAs($pdfPath, 32)
      return (Test-Path $pdfPath)
    } finally {
      if ($pres) { try { $pres.Close() } catch { }; try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($pres) } catch { } }
      if ($app) { try { $app.Quit() } catch { }; try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) } catch { } }
    }
  }
  return $false
}

$work = $null
try {
  $lenBuf = Read-Exact 4
  if ($null -eq $lenBuf) { exit 0 }
  $len = [BitConverter]::ToInt32($lenBuf, 0)
  $msgBuf = Read-Exact $len
  if ($null -eq $msgBuf) { exit 0 }
  $text = [Text.Encoding]::UTF8.GetString($msgBuf)
  # ConvertFrom-Json in PowerShell 5.1 fails on large strings, so pick fields with regex.
  $ext = ([regex]::Match($text, '"ext"\s*:\s*"(\.[A-Za-z0-9]{2,5})"')).Groups[1].Value.ToLower()
  $data = ([regex]::Match($text, '"data"\s*:\s*"([A-Za-z0-9+/=]*)"')).Groups[1].Value
  if ($ext -notin @('.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.rtf', '.odt', '.ods', '.odp') -or -not $data) {
    Send-Error 'BAD_INPUT' 'unsupported file'
    exit 0
  }

  $work = Join-Path $env:TEMP ('gw-convert-' + [guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $work | Out-Null
  $in = Join-Path $work ('in' + $ext)
  $pdf = Join-Path $work 'in.pdf'
  [IO.File]::WriteAllBytes($in, [Convert]::FromBase64String($data))

  $soffice = Find-Soffice
  $converted = $false
  $loErr = ''
  if ($soffice) {
    # Separate profile so an open LibreOffice window does not block the conversion.
    $profileDir = Join-Path $env:LOCALAPPDATA 'gw-lo-profile'
    $profileUrl = 'file:///' + ($profileDir -replace '\\', '/')
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $soffice
    $psi.Arguments = '"-env:UserInstallation=' + $profileUrl + '" --headless --norestore --nolockcheck --convert-to pdf --outdir "' + $work + '" "' + $in + '"'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $p = [Diagnostics.Process]::Start($psi)
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit(120000)) {
      try { $p.Kill() } catch { }
      Send-Error 'TIMEOUT' 'LibreOffice did not finish in 120 seconds'
      exit 0
    }
    $converted = Test-Path $pdf
    if (-not $converted) { $loErr = $errTask.Result }
  }
  if (-not $converted) {
    # Fallback to installed Microsoft Office (Word / Excel / PowerPoint COM) so school PCs without LibreOffice still work.
    try {
      $converted = Convert-WithOffice $ext $in $pdf
    } catch {
      if (-not $soffice) {
        Send-Error 'NO_LIBREOFFICE' ('Neither LibreOffice nor Microsoft Office could convert: ' + $_.Exception.Message)
        exit 0
      }
      Send-Error 'FAILED' ('Conversion failed: ' + $loErr + ' / ' + $_.Exception.Message)
      exit 0
    }
  }
  if (-not $converted -or -not (Test-Path $pdf)) {
    if (-not $soffice) {
      Send-Error 'NO_LIBREOFFICE' 'Neither LibreOffice nor Microsoft Office found'
    } else {
      Send-Error 'FAILED' ('no pdf produced ' + $loErr)
    }
    exit 0
  }
  $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($pdf))
  $size = (Get-Item $pdf).Length
  $chunk = 600000   # multiple of 4; Chrome limits host->extension messages to 1 MB
  $n = [Math]::Max(1, [Math]::Ceiling($b64.Length / $chunk))
  for ($i = 0; $i -lt $n; $i++) {
    $start = $i * $chunk
    $part = $b64.Substring($start, [Math]::Min($chunk, $b64.Length - $start))
    Send-Raw ('{"type":"chunk","i":' + $i + ',"n":' + $n + ',"data":"' + $part + '"}')
  }
  Send-Raw ('{"type":"done","size":' + $size + '}')
} catch {
  try { Send-Error 'FAILED' $_.Exception.Message } catch { }
} finally {
  if ($work -and (Test-Path $work)) { Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue }
}
