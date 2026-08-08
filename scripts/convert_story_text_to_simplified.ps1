[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$StoryRoot = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName Microsoft.VisualBasic

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
if ([string]::IsNullOrWhiteSpace($StoryRoot)) {
    $StoryRoot = Join-Path $PSScriptRoot '..\upload\json'
}
$storyRootPath = [System.IO.Path]::GetFullPath($StoryRoot)
$files = @(Get-ChildItem -LiteralPath $storyRootPath -Recurse -File -Filter '*.json')

if (-not $files.Count) {
    throw "No JSON stories found under $storyRootPath"
}

function Convert-ToSimplifiedText {
    param([AllowEmptyString()][string]$Text)

    if ($null -eq $Text) {
        return $null
    }

    $converted = [Microsoft.VisualBasic.Strings]::StrConv(
        $Text,
        [Microsoft.VisualBasic.VbStrConv]::SimplifiedChinese,
        2052
    )

    # Windows NLS leaves these common traditional or compatibility forms unchanged.
    $replacements = [ordered]@{
        '後' = '后'
        '麽' = '么'
        '乾' = '干'
        '牠' = '它'
        '爲' = '为'
        '於' = '于'
        '牀' = '床'
        '锺' = '钟'
    }
    foreach ($entry in $replacements.GetEnumerator()) {
        $converted = $converted.Replace($entry.Key, $entry.Value)
    }
    return $converted
}

function Convert-Property {
    param(
        [Parameter(Mandatory)]$Object,
        [Parameter(Mandatory)][string]$Name
    )

    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property -or $null -eq $property.Value -or $property.Value -isnot [string]) {
        return $false
    }

    $converted = Convert-ToSimplifiedText $property.Value
    if ($converted -ceq $property.Value) {
        return $false
    }
    $property.Value = $converted
    return $true
}

$prepared = New-Object System.Collections.Generic.List[object]
$changedFiles = 0

# Parse and serialize every file before writing any of them.
foreach ($file in $files) {
    $raw = [System.IO.File]::ReadAllText($file.FullName)
    $story = $raw | ConvertFrom-Json
    $changed = $false

    $changed = (Convert-Property $story 'name') -or $changed
    $changed = (Convert-Property $story 'surface') -or $changed

    $dataProperty = $story.PSObject.Properties['data']
    if ($null -ne $dataProperty -and $null -ne $dataProperty.Value) {
        foreach ($field in @('surface', 'answer', 'additional', 'victory_condition')) {
            $changed = (Convert-Property $dataProperty.Value $field) -or $changed
        }
    }

    $serialized = $story | ConvertTo-Json -Depth 20
    $null = $serialized | ConvertFrom-Json
    $prepared.Add([pscustomobject]@{
        Path = $file.FullName
        Content = $serialized + [Environment]::NewLine
        Changed = $changed
    })
    if ($changed) {
        $changedFiles += 1
    }
}

foreach ($item in $prepared) {
    if ($item.Changed -and $PSCmdlet.ShouldProcess($item.Path, 'Convert story text to Simplified Chinese')) {
        [System.IO.File]::WriteAllText($item.Path, $item.Content, $utf8NoBom)
    }
}

Write-Output "Parsed: $($files.Count); changed: $changedFiles; root: $storyRootPath"
