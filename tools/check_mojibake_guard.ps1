Param(
  [string]$Root = "."
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $Root

$includeExt = @("*.js", "*.md", "*.md", "*.py", "*.sh")
$excludeDirs = @(
  "\.git\",
  "\node_modules\",
  "\uploads\",
  "\TaskLog\",
  "\99_BACKUP\",
  "\docs\backup\"
)

function IsExcluded([string]$path) {
  foreach ($d in $excludeDirs) {
    if ($path -like "*$d*") { return $true }
  }
  return $false
}

$mojibakeCodePoints = @(
  0x951B,
  0x93C2,
  0x9359,
  0x935A,
  0x95C2,
  0x7F02,
  0x9286
)
$mojibakeChars = $mojibakeCodePoints | ForEach-Object { [char]$_ }

$replacementChar = [char]0xFFFD

$suspiciousRegex = @(
  '(^|[^<])/(h[1-6]|div|span|label|button|li|ul|ol|p|td|th|tr|table|section|article|header|footer)>',
  '\uFFFD'
)

$files = @()
foreach ($ext in $includeExt) {
  $files += Get-ChildItem -Path . -Recurse -File -Filter $ext
}
$files = $files | Where-Object { -not (IsExcluded($_.FullName)) }

$issues = New-Object System.Collections.Generic.List[object]

foreach ($f in $files) {
  $lines = @()
  try {
    $lines = Get-Content -LiteralPath $f.FullName -Encoding UTF8
  } catch {
    $issues.Add([pscustomobject]@{
      File = $f.FullName
      Line = 1
      Type = "EncodingReadError"
      Pattern = "UTF8"
      Snippet = $_.Exception.Message
    })
    continue
  }

  for ($i = 0; $i -lt $lines.Count; $i++) {
    $line = [string]$lines[$i]
    $lineNo = $i + 1

    $markerHits = 0
    foreach ($c in $mojibakeChars) {
      if ($line.Contains($c)) { $markerHits++ }
    }

    if ($line.Contains($replacementChar) -or $markerHits -ge 2) {
      $issues.Add([pscustomobject]@{
        File = $f.FullName
        Line = $lineNo
        Type = "MojibakeHeuristic"
        Pattern = "marker_hits=$markerHits"
        Snippet = $line.Trim()
      })
    }

    foreach ($r in $suspiciousRegex) {
      if ($line -match $r) {
        $issues.Add([pscustomobject]@{
          File = $f.FullName
          Line = $lineNo
          Type = "SuspiciousToken"
          Pattern = $r
          Snippet = $line.Trim()
        })
      }
    }
  }
}

if ($issues.Count -gt 0) {
  Write-Host "FAILED: Potential mojibake/suspicious content detected." -ForegroundColor Red
  $issues | Select-Object -First 200 | ForEach-Object {
    Write-Host ("[{0}] {1}:{2} | {3} | {4}" -f $_.Type, $_.File, $_.Line, $_.Pattern, $_.Snippet)
  }
  if ($issues.Count -gt 200) {
    Write-Host ("... truncated, total issues: {0}" -f $issues.Count) -ForegroundColor Yellow
  }
  exit 2
}

Write-Host "PASS: No obvious mojibake/suspicious content found." -ForegroundColor Green
exit 0
