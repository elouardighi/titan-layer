# TITAN LAYER - benchmark progress check
$root = "C:\Users\SAKISAKI\TITAN AI MODUL"
$out = Join-Path $root "data\bench"
Write-Host "=== markers ==="
Get-ChildItem $out -Filter "AUTO_*.txt" -ErrorAction SilentlyContinue | ForEach-Object {
  Write-Host ("{0}: {1}" -f $_.Name, (Get-Content $_.FullName -Raw).Trim())
}
Write-Host "=== python runner ==="
Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
  Where-Object { $_.CommandLine -like "*bench_matrix*" } |
  Select-Object ProcessId, CreationDate |
  Format-Table -AutoSize | Out-String -Width 100
Write-Host "=== llama-server ==="
Get-Process llama-server -ErrorAction SilentlyContinue |
  Select-Object Id, @{N='RAM_GB';E={[math]::Round($_.WorkingSet64/1GB,2)}}, StartTime |
  Format-Table -AutoSize | Out-String -Width 100
Write-Host "=== rows measured ==="
$j = Join-Path $out "benchmark_runs.jsonl"
if (Test-Path $j) { Write-Host ((Get-Content $j | Measure-Object -Line).Lines.ToString() + " runs") }
Write-Host "=== bench.log tail ==="
if (Test-Path (Join-Path $out "bench.log")) { Get-Content (Join-Path $out "bench.log") -Tail 25 }
