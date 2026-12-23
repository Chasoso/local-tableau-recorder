param(
    [string]$RepositoryPath = $env:TABLEAU_RECORDER_REPOSITORY
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$source = Join-Path $repoRoot 'extension\local.tableau.recorder'
if (-not (Test-Path -LiteralPath $source -PathType Container)) {
    throw "拡張機能パッケージが見つかりません: $source"
}

if (-not $RepositoryPath) {
    $documents = [Environment]::GetFolderPath('MyDocuments')
    $candidates = @(
        (Join-Path $documents 'My Tableau Repository'),
        (Join-Path $documents 'マイ Tableau リポジトリ')
    )
    $RepositoryPath = $candidates | Where-Object {
        Test-Path -LiteralPath $_ -PathType Container
    } | Select-Object -First 1
    if (-not $RepositoryPath) {
        $RepositoryPath = $candidates[0]
        New-Item -ItemType Directory -Path $RepositoryPath -Force | Out-Null
    }
} elseif (-not (Test-Path -LiteralPath $RepositoryPath -PathType Container)) {
    throw "Tableau リポジトリが見つかりません: $RepositoryPath"
}
$RepositoryPath = (Resolve-Path -LiteralPath $RepositoryPath).Path

$runtime = Join-Path $repoRoot 'runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$keyPath = Join-Path $runtime 'recorder.key'
$packages = Join-Path $RepositoryPath 'Packages'
New-Item -ItemType Directory -Path $packages -Force | Out-Null
$target = Join-Path $packages 'local.tableau.recorder'

if ((Test-Path -LiteralPath $target) -and
    ((Get-Item -LiteralPath $target -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw "更新先がリンクまたはジャンクションです。安全のため中止しました: $target"
}

if (-not (Test-Path -LiteralPath $keyPath -PathType Leaf)) {
    $legacyKeyPath = Join-Path $target 'recorder.key'
    if (Test-Path -LiteralPath $legacyKeyPath -PathType Leaf) {
        $key = (Get-Content -LiteralPath $legacyKeyPath -Raw).Trim()
    } else {
        $bytes = New-Object byte[] 32
        $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
        $key = ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
    }
    if ($key -notmatch '^[a-f0-9]{64}$') {
        throw '既存のペアリングキーが不正です。runtime\recorder.key を確認してください。'
    }
    [IO.File]::WriteAllText($keyPath, $key + "`n", (New-Object Text.UTF8Encoding($false)))
}

$key = (Get-Content -LiteralPath $keyPath -Raw).Trim()
if ($key -notmatch '^[a-f0-9]{64}$') {
    throw 'runtime\recorder.key が不正です。内容を確認してください。'
}

# The pairing key must only be readable by the account that runs the recorder.
$userSid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$account = $userSid.Translate([Security.Principal.NTAccount]).Value
& icacls.exe $keyPath /inheritance:r /grant:r "${account}:(F)" | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw 'ペアリングキーのアクセス権を限定できませんでした。runtime フォルダの場所を確認してください。'
}

$stage = Join-Path $packages ('.local.tableau.recorder.stage.' + [Guid]::NewGuid().ToString('N'))
$backup = $null
try {
    New-Item -ItemType Directory -Path $stage | Out-Null
    Get-ChildItem -LiteralPath $source -Force | Copy-Item -Destination $stage -Recurse
    $stageContent = Join-Path $stage 'content'
    $utf8 = New-Object Text.UTF8Encoding($false)
    $keyJson = ConvertTo-Json -InputObject $key -Compress
    $folderJson = ConvertTo-Json -InputObject $repoRoot -Compress
    $pair = "window.recorderKey=$keyJson;`nwindow.recorderStartFolder=$folderJson;`n"
    [IO.File]::WriteAllText((Join-Path $stageContent 'pair.js'), $pair, $utf8)

    if (Test-Path -LiteralPath $target) {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $backup = Join-Path $RepositoryPath ("RecorderBackup-$stamp-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
        Move-Item -LiteralPath $target -Destination $backup
    }
    try {
        Move-Item -LiteralPath $stage -Destination $target
    } catch {
        if ($backup -and (Test-Path -LiteralPath $backup) -and -not (Test-Path -LiteralPath $target)) {
            Move-Item -LiteralPath $backup -Destination $target
            $backup = $null
        }
        throw
    }
} finally {
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}

Write-Output "導入先: $target"
if ($backup) { Write-Output "更新前の保存先: $backup" }
Write-Output 'Start.cmd を実行すると詳細記録が始まります。Tableau Desktop は再起動してください。'
