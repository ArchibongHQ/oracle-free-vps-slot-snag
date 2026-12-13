# Windows helper
param([string]$Action = "status")
switch ($Action) {
  "start" { Start-Process python -ArgumentList "oracle_free_vps_slot_snag.py","run","--config","config.json","--state-dir","." -RedirectStandardOutput snag.out; "started" }
  "status" { python oracle_free_vps_slot_snag.py status --state-dir . }
  "logs" { Get-Content snag.out -Wait }
  default { "usage: run.ps1 start|status|logs" }
}
