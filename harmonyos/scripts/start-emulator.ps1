#!/usr/bin/env powershell
# Start the NOM HarmonyOS API 22 emulator ("nova 15 Pro").
# The system image lives under the DevEco user SDK directory, not the IDE SDK.
$ErrorActionPreference = 'Stop'
$exe = 'D:\ruanjian\DevEco Studio\tools\emulator\Emulator.exe'
$arguments = '-hvd "nova 15 Pro" -path "D:\Emulator\nova 15 Pro" -imageRoot "C:\Users\33078\AppData\Local\Huawei\Sdk"'
Write-Host "Starting emulator: $exe $arguments"
Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory (Split-Path -Path $exe)
Start-Sleep -Seconds 15
$running = Get-Process | Where-Object { $_.ProcessName -match 'mulator|qemu' }
if ($null -eq $running) {
    Write-Host 'EMULATOR_NOT_RUNNING'
    exit 1
}
$running | Select-Object Id, ProcessName | Format-Table -AutoSize
Write-Host 'EMULATOR_STARTED'