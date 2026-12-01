# 在每台 Windows 服务器上以管理员身份运行：
#   powershell -ExecutionPolicy Bypass -File install-windows.ps1
# 安装 windows_exporter（默认监听 9182）
#Requires -RunAsAdministrator

$ErrorActionPreference = 'Stop'
$version = '0.28.1'
$url = "https://github.com/prometheus-community/windows_exporter/releases/download/v$version/windows_exporter-$version-amd64.msi"
$msi = Join-Path $env:TEMP "windows_exporter-$version.msi"

Write-Host "==> 下载 windows_exporter v$version"
Invoke-WebRequest -Uri $url -OutFile $msi -UseBasicParsing

Write-Host "==> 安装（采集器: cpu, cs, logical_disk, net, os, system, memory）"
$argList = "/i `"$msi`" /qn ENABLED_COLLECTORS=cpu,cs,logical_disk,net,os,system,memory,textfile"
Start-Process msiexec.exe -ArgumentList $argList -Wait

if (-not (Get-NetFirewallRule -DisplayName 'windows_exporter' -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName 'windows_exporter' -Direction Inbound -Protocol TCP -LocalPort 9182 -Action Allow | Out-Null
  Write-Host "==> 已添加防火墙入站规则 9182/tcp"
}

Start-Sleep -Seconds 3
try {
  $status = (Invoke-WebRequest -Uri 'http://127.0.0.1:9182/metrics' -UseBasicParsing).StatusCode
  if ($status -eq 200) {
    Write-Host "==> 安装完成，windows_exporter 正常监听 :9182"
  } else {
    Write-Warning "自检返回 $status，请检查服务状态：Get-Service windows_exporter"
  }
} catch {
  Write-Warning "自检失败，请检查服务状态：Get-Service windows_exporter"
}
