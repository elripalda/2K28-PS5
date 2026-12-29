# Run the Windows test for a limited time; log and frames go to logs\. Usage: .\run.ps1 [-Secs 25] [-Tag boot]
param([int]$Secs = 25, [string]$Tag = "boot", [string]$Game = "$PSScriptRoot\..\disc-modded", [hashtable]$Env = @{}, [string]$Save = "$PSScriptRoot\save")
$log = "$PSScriptRoot\logs\$Tag.log"; $shots = "$PSScriptRoot\logs\$Tag-frames"
New-Item -ItemType Directory -Force $shots, $Save | Out-Null
$env:PORT_SHOT = $shots
$exe = "nfl2k28_recomp.exe"; if ($Env.ContainsKey("PORT_EXE")) { $exe = $Env["PORT_EXE"] }   # another copy of the program
foreach ($k in $Env.Keys) { Set-Item "env:$k" $Env[$k] }
$p = Start-Process "$PSScriptRoot\build\$exe" -ArgumentList "`"$Game`"", "`"$Save`"" -PassThru -NoNewWindow -RedirectStandardError $log -RedirectStandardOutput "$log.out"
$null = $p.Handle
if ($p.WaitForExit($Secs * 1000)) { "exited by itself, code $($p.ExitCode)" } else { $p.Kill(); $p.WaitForExit(); "stopped after $Secs s" }
"log lines: $((Get-Content $log | Measure-Object).Count)"
