<#
.SYNOPSIS
    把 CRX 版扩展的 ID 追加进本地消息宿主白名单（当前用户，不需要管理员）。

.DESCRIPTION
    CRX 安装包由本项目自己的密钥签名，扩展 ID 与原厂不同。
    本地消息宿主 dogauthentication-win.json 用 allowed_origins 白名单锁死扩展 ID，
    ID 不在白名单里，扩展会报：
        Access to the specified native messaging host is forbidden.

    本脚本不改原厂文件（那需要管理员），而是在当前用户目录生成一份补好白名单的副本，
    并写 HKCU 注册表让 Chrome / Edge 优先读到它。原厂 ID 全部保留，不影响原有安装。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\setup-native-host.ps1 -ExtensionId mljegaimflmpiooolblkdjodecladnik

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\setup-native-host.ps1 -Uninstall
#>

[CmdletBinding()]
param(
    [string]$ExtensionId,
    [string]$HostName = 'dogauthentication',
    [string]$SourceManifest = 'C:\Program Files (x86)\Common Files\Gemalto Dog\SuperDog Auth\dogauthentication-win.json',
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

$TargetDir  = Join-Path $env:LOCALAPPDATA 'SuperDogAuth'
$TargetFile = Join-Path $TargetDir "$HostName-win.json"
$RegRoots   = @(
    'HKCU:\SOFTWARE\Microsoft\Edge\NativeMessagingHosts',
    'HKCU:\SOFTWARE\Google\Chrome\NativeMessagingHosts'
)

function Remove-Registration {
    foreach ($root in $RegRoots) {
        $key = Join-Path $root $HostName
        if (Test-Path $key) {
            Remove-Item $key -Recurse -Force
            Write-Host "已删除注册表项：$key"
        }
    }
    if (Test-Path $TargetFile) {
        Remove-Item $TargetFile -Force
        Write-Host "已删除补丁清单：$TargetFile"
    }
    Write-Host '已恢复为仅使用原厂注册项。'
}

if ($Uninstall) {
    Remove-Registration
    return
}

# 没传 ID 时，从 dist\BUILD-INFO.txt 里读
if (-not $ExtensionId) {
    $buildInfo = Join-Path (Split-Path -Parent $PSScriptRoot) 'dist\BUILD-INFO.txt'
    if (Test-Path $buildInfo) {
        $m = Select-String -Path $buildInfo -Pattern '扩展 ID：([a-p]{32})' | Select-Object -First 1
        if ($m) { $ExtensionId = $m.Matches[0].Groups[1].Value }
    }
}
if (-not $ExtensionId) {
    throw '未指定扩展 ID。请加 -ExtensionId <32位ID>，或先运行 tools\build-crx.py 生成 dist\BUILD-INFO.txt。'
}
if ($ExtensionId -notmatch '^[a-p]{32}$') {
    throw "扩展 ID 格式不对（应为 32 个 a-p 字符）：$ExtensionId"
}

if (-not (Test-Path $SourceManifest)) {
    throw "找不到原厂宿主清单：$SourceManifest`n请先安装原厂 SuperDog Auth 客户端，或用 -SourceManifest 指定路径。"
}

$src = Get-Content $SourceManifest -Raw -Encoding UTF8 | ConvertFrom-Json

# 原厂清单里的 path 常写成相对路径（doghost.exe），相对清单所在目录解析
$hostPath = $src.path
if (-not [System.IO.Path]::IsPathRooted($hostPath)) {
    $hostPath = Join-Path (Split-Path -Parent $SourceManifest) $hostPath
}
if (-not (Test-Path $hostPath)) {
    throw "宿主程序不存在：$hostPath`n请确认原厂客户端已正确安装。"
}

$origins = @()
if ($src.allowed_origins) { $origins = @($src.allowed_origins) }
$newOrigin = "chrome-extension://$ExtensionId/"
if ($origins -notcontains $newOrigin) { $origins += $newOrigin }

$patched = [ordered]@{
    name            = $src.name
    description     = $src.description
    path            = $hostPath
    type            = $src.type
    allowed_origins = $origins
}

if (-not (Test-Path $TargetDir)) { New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null }
$json = $patched | ConvertTo-Json -Depth 5
# 必须是无 BOM 的 UTF-8：Chrome / Edge 解析宿主清单时不接受 BOM
[System.IO.File]::WriteAllText($TargetFile, $json, (New-Object System.Text.UTF8Encoding($false)))

foreach ($root in $RegRoots) {
    $key = Join-Path $root $HostName
    if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
    Set-ItemProperty -Path $key -Name '(default)' -Value $TargetFile
    Write-Host "已注册：$key"
}

Write-Host ''
Write-Host "补丁清单：$TargetFile"
Write-Host "宿主程序：$hostPath"
Write-Host "白名单："
$origins | ForEach-Object { Write-Host "  $_" }
Write-Host ''
Write-Host '完成。重启浏览器后，CRX 版扩展即可连接本地宿主。'
Write-Host '撤销：powershell -ExecutionPolicy Bypass -File tools\setup-native-host.ps1 -Uninstall'
