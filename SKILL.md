---
name: oracle-free-vps-slot-snag
description: Snag an Oracle Cloud Always Free Ampere A1 ARM instance by retrying the launch API until capacity appears, with Always-Free guards and notifications.
---
# Oracle free VPS Slot Snag — agent skill

For Claude, Codex or any coding agent helping a user get a free Oracle
ARM instance. Agent-agnostic: plain Markdown, standard shell commands,
no assistant-specific features required. Follow `AGENTS.md` for safety rules.

1. Confirm the user has an Oracle Cloud account and knows their home region
   (permanent choice; Always Free only exists there).
2. Never ask for private keys, fingerprints or tokens in chat. Credentials go
   in environment variables on the machine that runs the tool:
   OCI_TENANCY_OCID, OCI_USER_OCID, OCI_FINGERPRINT, OCI_PRIVATE_KEY_PATH.
3. Install: `pip install -r requirements.txt`
4. Discover OCIDs: `python3 oracle_free_vps_slot_snag.py discover-all`
5. Configure: `python3 oracle_free_vps_slot_snag.py init` (or copy config.example.json),
   then `check-config`, then `dry-run` before any live run.
6. Run 24/7 via Docker, systemd, or scripts/run.sh. Notify via Telegram,
   Discord or webhook env vars.
7. Safety: default refuses anything above Always Free (2 OCPU/12 GB).
   Only use --allow-paid if the user explicitly wants a paid instance and
   understands it bills. Auth errors mean stop and fix, never loop.
8. After success: remind the user Oracle may reclaim idle instances
   (<20% use over 7 days) — run a real workload, back up the boot volume.
