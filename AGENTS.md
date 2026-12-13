# AGENTS.md — Oracle free VPS Slot Snag

Instructions for any coding agent (Claude, Codex or any other) working in
this repository or helping a user run the tool. Plain Markdown, standard
shell commands, no assistant-specific features.

## What this is

A single-file Python CLI that retries Oracle Cloud Always Free Ampere A1
ARM instance launches across regions, availability domains and images
until capacity appears, then stops and notifies. Any available slot wins.

## Safety rules — never break these

1. **Never ask for secrets in chat.** OCI private keys, fingerprints and
   notification tokens go in environment variables on the machine that
   runs the tool (`OCI_TENANCY_OCID`, `OCI_USER_OCID`, `OCI_FINGERPRINT`,
   `OCI_PRIVATE_KEY_PATH`, `TELEGRAM_BOT_TOKEN`, `DISCORD_WEBHOOK_URL`,
   `SNAG_WEBHOOK_URL`). Never write them into config files, code, logs
   or commits.
2. **Always-Free guard stays on.** Default refuses anything above
   2 OCPU / 12 GB / 200 GB boot. Only pass `--allow-paid` (with the
   matching config opt-in) when the user explicitly wants a paid
   instance and understands it bills.
3. **Dry-run before live.** Run `check-config` and `dry-run` before any
   real `run`. Auth/config errors mean stop and fix — never loop on them.
4. **Poll politely.** 60s default interval, 10s floor, backoff on 429.
   Do not lower the floor or parallel-hammer the API.
5. **Home region is permanent.** Always Free resources exist only in the
   tenancy home region. Confirm the user knows theirs before a live run;
   extra regions are for PAYG/paid capacity hunting.
6. **No fake load.** Oracle may reclaim idle instances; advise running a
   real workload. Never install synthetic CPU burners.

## Helping a user run it

1. Confirm Oracle Cloud account + home region.
2. `pip install -r requirements.txt` (official OCI SDK, live runs only).
3. User sets the env vars above themselves; verify presence, never values.
4. `python3 oracle_free_vps_slot_snag.py discover-all` to list regions,
   availability domains, subnets and images.
5. `python3 oracle_free_vps_slot_snag.py init` (wizard) or copy
   `config.example.json`; then `check-config`, then `dry-run`.
6. Run 24/7 via Docker (`docker compose up -d`), the hardened systemd
   unit in `scripts/`, or `scripts/run.sh` / `scripts/run.ps1`.
7. On success (`result.json` written, notification sent): remind the
   user to back up the boot volume and run a real workload.

## Developing

- Tests: `python3 -m unittest discover -s tests -v` (mocked OCI, no
  account needed). Keep them green; add tests for behaviour changes.
- Keep the tool single-file and dependency-light; the OCI SDK is the
  only runtime dependency and is lazy-imported.
- Never commit `config.json`, `.env`, `*.pem`, state files or `dist/`
  build output beyond release assets.
