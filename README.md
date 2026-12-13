# Oracle free VPS Slot Snag

**Snag Oracle Cloud's free ARM server the moment capacity appears — safely.**

Oracle's Always Free tier includes an Ampere A1 ARM instance (since June 2026:
**2 OCPU / 12 GB total**, home region only). In popular regions, creating one
usually fails with *"Out of host capacity"* — for days. This tool retries the
launch API on a polite interval, rotating across **every region you configure — by default all regions subscribed
in your tenancy** — every availability domain and image. **Any available slot
wins; first success stops the hunt** and notifies you. Not Frankfurt-only, not
single-region: region-agnostic by design.

Agent-agnostic by design: use it with Claude, Codex or any coding agent
(see `SKILL.md` and `AGENTS.md`), or run it yourself — it's a single
dependency-light Python file with no agent-specific steps.

## Why this one

| Feature | oracle-free-vps-slot-snag |
|---|---|
| Always-Free guard | **Default refuses** any shape/size above 2 OCPU / 12 GB / 200 GB boot. Paid sizes need *two* explicit opt-ins (config + CLI flag) |
| Rotation | **Any-slot**: all subscribed regions (default) × multi-AD × multi-image, first success wins — vs single-region grabbers |
| Error handling | Capacity → retry · 429 → exponential backoff · auth/config → **stop immediately** · unknown → bounded |
| Notifications | File + Telegram + Discord + generic webhook (tokens via env only) |
| Setup | `init` wizard, `discover` (lists your ADs/subnets/images), `check-config`, `dry-run` with mock OCI |
| Observability | `metrics.jsonl` per attempt, `status` command, `result.json` on success |
| Run anywhere | Linux/macOS/Windows scripts, systemd unit (hardened), Docker + Compose |
| Secrets | Environment variables only. Never in config, never logged, never in chat |
| Tests | Mocked-OCI unit suite, no account needed |

## Quick start

```bash
git clone https://github.com/ArchibongHQ/oracle-free-vps-slot-snag.git
cd oracle-free-vps-slot-snag
pip install -r requirements.txt        # official OCI SDK, only needed for live runs

export OCI_TENANCY_OCID=... OCI_USER_OCID=... OCI_FINGERPRINT=...
export OCI_PRIVATE_KEY_PATH=/path/to/oci_api_key.pem   # chmod 600

python3 oracle_free_vps_slot_snag.py discover-all                       # every subscribed region: ADs/subnets/images
python3 oracle_free_vps_slot_snag.py discover --region eu-frankfurt-1   # or one region
python3 oracle_free_vps_slot_snag.py init                               # wizard -> config.json
python3 oracle_free_vps_slot_snag.py check-config
python3 oracle_free_vps_slot_snag.py dry-run                            # mock, no Oracle calls
python3 oracle_free_vps_slot_snag.py run                                # hunt for real
```

No Oracle account yet? Sign up at oracle.com/cloud/free — **your home region
choice is permanent**, and Always Free resources only exist there — so for a
free instance, configure that home region (add more targets for PAYG/paid
capacity hunting in any region). Pick a home region with capacity (large
regions tend to free up sooner),
create an API key under Profile → User Settings → API Keys, and keep the
private key out of chat, repos and screenshots.

## Notifications

Set in config (`notifications`) + environment:

- Telegram: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- Discord: `DISCORD_WEBHOOK_URL`
- Webhook: `SNAG_WEBHOOK_URL` (receives JSON `{"text": ..., "at": ...}`)
- File: always, `notifications.log` in the state dir

## Run it 24/7

- **Docker:** `cp config.example.json state/config.json`, fill it, put env vars
  in `.env`, `docker compose up -d`
- **systemd:** unit in `scripts/oracle-free-vps-slot-snag.service` (hardened,
  `ProtectSystem=strict`)
- **Shell/PowerShell:** `scripts/run.sh start|stop|status|logs`,
  `scripts/run.ps1`

## Honest limits

- Capacity is Oracle's to give; no tool can guarantee a slot or a timeframe.
- Always Free A1 is **2 OCPU / 12 GB total** since June 2026 (older guides say
  4/24). Exceeding it on a free tenancy can get instances disabled/deleted.
- Oracle may reclaim instances idle (<20% CPU/network/memory) over 7 days.
  Run something real on it; this tool deliberately installs no fake load.
- Poll politely: 60s default, 10s floor enforced, backoff on rate limits.
- PAYG accounts often get capacity priority; Always Free resources stay free
  on PAYG, but anything beyond them bills — that's why the guard defaults on.

## Using with a coding agent

This project is not tied to any one assistant. Point Claude, Codex or any
coding agent at this repo and ask it to follow `SKILL.md` (the task
playbook) and `AGENTS.md` (the safety rules). Both are plain Markdown;
no proprietary tooling is required, and every step also works by hand
from the Quick start above.

## Development

```bash
python3 -m unittest discover -s tests -v
```

## Maintainer

Peter Archibong (ArchibongHQ)

## License

MIT — see [LICENSE](LICENSE).
