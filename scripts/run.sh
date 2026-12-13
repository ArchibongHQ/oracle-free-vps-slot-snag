#!/bin/sh
# start|stop|status|logs helper (Linux/macOS)
set -eu
cd "$(dirname "$0")/.."
case "${1:-status}" in
  start) nohup python3 oracle_free_vps_slot_snag.py run --config config.json --state-dir . >snag.out 2>&1 & echo $! > snag.pid; echo started ;;
  stop) kill "$(cat snag.pid)" && echo stopped ;;
  status) python3 oracle_free_vps_slot_snag.py status --state-dir . ;;
  logs) tail -f snag.out ;;
  *) echo "usage: $0 start|stop|status|logs"; exit 2 ;;
esac
