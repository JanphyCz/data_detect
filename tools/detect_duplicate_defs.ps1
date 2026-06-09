param(
    [string]$Root = "."
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-PythonDuplicateTopLevelDefs {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath
    )

    $items = @()
    $lineNo = 0
    Get-Content -LiteralPath $FilePath | ForEach-Object {
        $lineNo++
        if ($_ -match '^def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(') {
            $items += [PSCustomObject]@{
                Name = $matches[1]
                Line = $lineNo
                Kind = "def"
            }
        } elseif ($_ -match '^class\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(') {
            $items += [PSCustomObject]@{
                Name = $matches[1]
                Line = $lineNo
                Kind = "class"
            }
        }
    }

    return $items
}

function Get-JsGlobalFunctionDefs {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath
    )

    $items = @()
    $lineNo = 0
    Get-Content -LiteralPath $FilePath | ForEach-Object {
        $lineNo++
        if ($_ -match '^\s*function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(') {
            $items += [PSCustomObject]@{
                Name = $matches[1]
                Line = $lineNo
                Kind = "function"
            }
        } elseif ($_ -match '^\s*window\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*function\s*\(') {
            $items += [PSCustomObject]@{
                Name = $matches[1]
                Line = $lineNo
                Kind = "window.fn"
            }
        }
    }

    return $items
}

function Write-Duplicates {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Title,
        [Parameter(Mandatory = $true)]
        [array]$Items
    )

    Write-Host ""
    Write-Host "[$Title]"

    $dupes = $Items | Group-Object -Property Name | Where-Object { $_.Count -gt 1 } | Sort-Object -Property Count -Descending
    if (-not $dupes) {
        Write-Host "No duplicates."
        return
    }

    foreach ($group in $dupes) {
        $positions = ($Items | Where-Object { $_.Name -eq $group.Name } | ForEach-Object { "$($_.Kind)@L$($_.Line)" }) -join ", "
        Write-Host ("- {0} (count={1}): {2}" -f $group.Name, $group.Count, $positions)
    }
}

$rootPath = (Resolve-Path -LiteralPath $Root).Path
$pyMain = Join-Path $rootPath "app\main.py"
$pyModels = Join-Path $rootPath "app\models.py"
$jsMain = Join-Path $rootPath "static\js\app.js"

if (-not (Test-Path -LiteralPath $pyMain)) { throw "Missing file: $pyMain" }
if (-not (Test-Path -LiteralPath $pyModels)) { throw "Missing file: $pyModels" }
if (-not (Test-Path -LiteralPath $jsMain)) { throw "Missing file: $jsMain" }

$mainItems = Get-PythonDuplicateTopLevelDefs -FilePath $pyMain
$modelsItems = Get-PythonDuplicateTopLevelDefs -FilePath $pyModels
$jsItems = Get-JsGlobalFunctionDefs -FilePath $jsMain

Write-Host "Duplicate definition report"
Write-Host "Root: $rootPath"

Write-Duplicates -Title "app/main.py top-level defs/classes" -Items $mainItems
Write-Duplicates -Title "app/models.py top-level defs/classes" -Items $modelsItems
Write-Duplicates -Title "static/js/app.js global function assignments" -Items $jsItems
