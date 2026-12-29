# Normal play mode (no test settings): reports the window's size and presses Enter in our own window. Usage: playtest.ps1 RES FULL SECS [exe]
param([string]$Res='1440',[string]$Full='0',[int]$Secs=45,[string]$Exe='nfl2k28_recomp.exe')
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class W { public struct R { public int L,T,Rt,B; }
[DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out R r);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
'@
[void][W]::SetProcessDPIAware()
$port=Split-Path -Parent $MyInvocation.MyCommand.Path; $root=Split-Path -Parent $port
$env:PORT_RES=$Res; $env:PORT_FULLSCREEN=$Full; $env:PORT_PEEK='A84C18'
New-Item -ItemType Directory -Force "$port\save-playtest" | Out-Null
$p=Start-Process "$port\build\$Exe" -ArgumentList "`"$root\disc-modded`"","`"$port\save-playtest`"" -WorkingDirectory $port -RedirectStandardError "$port\logs\playtest-$Res-$Full.log" -RedirectStandardOutput "$port\logs\playtest.out" -PassThru
$t=0; while($t -lt $Secs -and -not $p.HasExited){ Start-Sleep 1; $t++; $p.Refresh(); $h=$p.MainWindowHandle
 if($h -ne 0){ if($t -in 6,($Secs-2)){ $c=New-Object W+R; $w=New-Object W+R; [void][W]::GetClientRect($h,[ref]$c); [void][W]::GetWindowRect($h,[ref]$w); "t=$t picture $($c.Rt)x$($c.B) window $($w.L),$($w.T) to $($w.Rt),$($w.B)" }
  if($t -gt 25 -and $t%5 -eq 0){ [void][W]::PostMessage($h,0x100,[IntPtr]13,[IntPtr]0x1C0001) }
  if($t -gt 25 -and $t%5 -eq 1){ [void][W]::PostMessage($h,0x101,[IntPtr]13,[IntPtr]0xC01C0001L) } } }
"exited early: $($p.HasExited)"; if(-not $p.HasExited){ Stop-Process -Id $p.Id }
