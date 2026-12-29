# Thread states of every running test copy, asked from Windows (nothing is paused). Writes logs\states.txt
$out = foreach ($n in 1..2) { foreach ($p in Get-Process nfl2k28_recomp -ErrorAction SilentlyContinue) {
  "== sample $n pid $($p.Id) base $($p.BasePriority) boost $($p.PriorityBoostEnabled)"
  $p.Threads | Sort-Object StartTime | ForEach-Object { $w = if ($_.ThreadState -eq 'Wait') { $_.WaitReason } else { '' }
    "{0,7} {1,-10} {2,-18} base {3,2} now {4,2} cpu {5,8:n0} ms" -f $_.Id, $_.ThreadState, $w, $_.BasePriority, $_.CurrentPriority, $_.TotalProcessorTime.TotalMilliseconds } }
  Start-Sleep -Milliseconds 700 }
$out | Out-File -Encoding ascii "$PSScriptRoot\logs\states.txt"
