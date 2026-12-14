# Oracle free VPS Slot Snag

**Oracle Free VPS Slot Snag is a command-line tool to help developers waiting for Oracle Cloud free ARM capacity get an instance when a slot opens with polite retries across configured regions and a guard that refuses paid sizes by default.**

Agent-agnostic: works with Claude, Codex or any coding agent.

**Status:** active · v0.1.0 · Python 3.12 (tested) · Linux, macOS and Windows runners included

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/ArchibongHQ/oracle-free-vps-slot-snag)](https://github.com/ArchibongHQ/oracle-free-vps-slot-snag/releases/latest)

Oracle's Always Free Ampere A1 capacity is often unavailable when you first ask for it. The launch fails with an out-of-host-capacity error, and the only way through is to ask again later — politely, for as long as it takes, without accidentally creating something that bills. This tool does that asking for you: it rotates through the regions, availability domains and images **you configure**, stops at the first success, and notifies you.

**Try it without an Oracle account first** — the dry run uses a mock client and makes no Oracle calls:

```bash
git clone https://github.com/ArchibongHQ/oracle-free-vps-slot-snag.git
cd oracle-free-vps-slot-snag
cp config.example.json config.json
python3 oracle_free_vps_slot_snag.py check-config
python3 oracle_free_vps_slot_snag.py dry-run
```

Expected dry-run result (mock instance, no Oracle call made):

```json
{
  "status": "success",
  "attempts": 3,
  "instance_id": "ocid1.instance.mock",
  "lifecycle_state": "PROVISIONING",
  "region": "eu-frankfurt-1",
  "shape": "VM.Standard.A1.Flex",
  "ocpus": 2,
  "memory_gb": 12
}
```

> **Safety line:** by default this tool refuses any shape or size above the Always Free ceiling (2 OCPU / 12 GB / 200 GB boot volume). A paid size needs two separate opt-ins — `allow_paid` in the config **and** `--allow-paid` on the command line — so neither a copied config nor a stray flag can spend money on its own. A live run needs an Oracle Cloud account and an API key; the tool itself is free and MIT-licensed.

## Contents

- [What It Does](#what-it-does) · [Why I Built It](#why-i-built-it) · [Workflow](#workflow) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Standard Procedure](#standard-procedure) · [Agent Skill](#agent-skill) · [Configuration, Privacy and Safety](#configuration-privacy-and-safety) · [Commands](#commands) · [Honest Limits](#honest-limits) · [Repository Map](#repository-map) · [Development](#development) · [Status and Roadmap](#status-and-roadmap) · [Contributing](#contributing) · [Legal](#legal) · [Licence](#licence)

## What It Does

- **Retries the launch API on a polite interval** (60 seconds by default, 10-second floor enforced in code) until capacity appears or a time budget runs out (7 days by default).
- **Rotates every combination you configure** — region × availability domain × image, round-robin. First success wins and the hunt stops. The hunt covers configured targets only; `discover-all` lists what your tenancy can see so you can choose targets, it does not add them for you.
- **Classifies every error before deciding what to do next:**

  | Error kind | Behaviour |
  |---|---|
  | Out of host capacity | Wait one interval (with jitter), try the next combination |
  | Rate limit (HTTP 429) | Exponential backoff, capped at 900 seconds |
  | Auth (401/403) or config (400/404, limit, invalid parameter) | **Stop immediately** and notify — retrying cannot fix credentials or config |
  | Anything else | Retry, but stop after 10 consecutive errors for human review |

- **Guards the free ceiling by default.** Shape must be `VM.Standard.A1.Flex`, at most 2 OCPU, 12 GB memory and 200 GB boot volume, unless both paid opt-ins are present.
- **Notifies on start, success, stop and timeout** — always to a local `notifications.log`, and optionally to Telegram, Discord or a generic webhook.
- **Records every attempt** in `metrics.jsonl` and writes `result.json` on success, so a hunt that ran for days is auditable afterwards.
- **Runs unattended** via Docker Compose, a hardened systemd unit, or shell/PowerShell helpers.

**What it deliberately does not do:** it does not create accounts, choose your home region, open firewall ports, install software on the instance, keep the instance busy to dodge idle reclamation, or guarantee that capacity will ever appear. It launches one instance and stops.

**Who it is for:** anyone with an Oracle Cloud tenancy who wants the Always Free ARM instance and is tired of clicking "create" into a capacity error. **Who should use something else:** if you need a server today, on a deadline, buy capacity (Oracle PAYG or another provider) — a capacity hunt has no timeframe anyone can promise.

## Why I Built It

**Problem.** The Always Free A1 instance is genuinely useful — 2 OCPU and 12 GB of ARM compute at no cost — but in busy regions the first launch attempts usually fail on capacity. The manual loop (retry in the console, check back hours later, repeat) wastes attention, and the obvious scripts people pass around tend to poll one region aggressively, embed credentials in config files, or quietly accept sizes that bill.

**Decisions.**

1. **Guard first, hunt second.** The default configuration cannot create a paid instance: shape, OCPU, memory and boot volume are validated against the Always Free ceiling before any API call, and exceeding it needs the config opt-in *and* the CLI flag. The rejected alternative — a warning you can click past — fails exactly when someone copies a config from the internet.
2. **Configured rotation, not blind region-hopping.** Always Free resources exist only in the tenancy home region, so automatically hunting every subscribed region would be wrong for the free case and surprising for the paid case. The tool therefore hunts only the targets in your config, and ships `discover` / `discover-all` to show you the regions, availability domains, subnets and ARM images you can choose from. Multi-region hunting is available the moment you configure it — for example on a PAYG tenancy — but it is your explicit choice.
3. **Error classification over blind retry.** Capacity errors are the only ones worth retrying at full pace. Auth and config errors stop the run immediately, because looping on bad credentials helps nobody and can lock accounts. Rate limits back off exponentially instead of hammering.
4. **Single file, one dependency.** The whole tool is one Python file; the official OCI SDK is the only runtime dependency and is imported lazily, so `check-config`, `dry-run`, `status` and the test suite work with no SDK and no account. The rejected alternative — a packaged application with a database and a web UI — would be more to install, more to trust and more to break on the small machine this usually runs on.
5. **Secrets in environment variables only.** Credentials and notification tokens are read from the environment at runtime, never from the config file, never logged. A config file can be shared for debugging without sharing the keys to the tenancy.

**Outcome.** v0.1.0 shipped with the guard, rotation, classification, notifications, Docker/systemd/shell runners, an agent skill, and a mocked-OCI test suite (15 tests, no account needed). It is a new tool with no user or success numbers to report yet — capacity outcomes depend on Oracle, and this README will not invent a track record.

**What it taught / what is next.** The hard part is not the retry loop; it is refusing to do the dangerous thing by default while staying useful unattended. Next intentions are listed under [Status and Roadmap](#status-and-roadmap), separated from what already ships.

## Workflow

```mermaid
flowchart TD
    A[Discover: regions, ADs, subnets, images] --> B[Configure targets + SSH public key]
    B --> C[check-config: guard + required fields]
    C --> D[dry-run: mock client, no Oracle calls]
    D --> E{Human decision: go live?}
    E -- No --> B
    E -- Yes --> F[run: rotate configured targets]
    F --> G{Launch result}
    G -- Capacity error --> H[Wait interval + jitter] --> F
    G -- Rate limit --> I[Exponential backoff] --> F
    G -- Auth / config error --> J[Stop + notify]
    G -- Success --> K[result.json + notify + stop]
    G -- Time budget exhausted --> L[Stop + notify]
```

In words, for readers who cannot see the diagram: discover what your tenancy offers, write those choices into the config, validate the config, prove the loop with a mock dry run, then — only on your decision — run it live. Capacity errors wait and rotate; rate limits back off; auth and config errors stop; success writes `result.json`, notifies, and stops.

The human gates are the two decisions no automation should take for you: choosing the targets (including knowing your home region, which is permanent) and choosing to go live after the dry run.

## Architecture

One Python file, small single-purpose parts, no framework:

| Part | Responsibility |
|---|---|
| `validate_config` | The Always Free guard, required-field checks, polling floor |
| `classify` | Maps an OCI error to capacity / rate / auth / config / other |
| `run_loop` | Rotation, waiting, backoff, error limits, time budget, result writing |
| `MockClient` | Dry-run client: capacity errors, then a mock success |
| `OciSdkClient` | Official OCI SDK wrapper; per-region compute clients, discovery |
| `Notifier` | File log always; Telegram / Discord / webhook when env tokens exist |
| `Metrics` | One JSON line per attempt in `metrics.jsonl` |

**Stack choices, one line each:** Python because it is already on the machines this runs on; the official OCI SDK because hand-rolled request signing is a liability; JSON config because it diffs and shares safely once secrets are kept out of it; JSONL metrics because appending one line per attempt survives crashes and needs no database.

**Data flow.** In: your config file and environment variables. Out to Oracle: launch requests for the configured targets, and read-only discovery calls when you ask for them. Out to notification channels, only if you configured them: short status messages (start, success with instance ID and region, stop reason). Stored locally in the state directory: `result.json`, `metrics.jsonl`, `notifications.log`, `snag.log`. Nothing else leaves the machine; there is no telemetry.

**Principles, and where each is enforced:**

- *Never spend by accident* — `validate_config` plus the two paid opt-ins.
- *Never loop on a human problem* — auth/config classification stops the run.
- *Poll politely* — 10-second interval floor in validation, backoff on 429.
- *Secrets never touch disk in this tool* — environment-only credentials, placeholder-only example config.
- *Prove it before you run it* — `check-config` and mock `dry-run` need no account.

## Quick Start

**Prerequisites:** Python 3.12 (the version this release was tested on), `pip`, and — for live runs only — an Oracle Cloud account with an API key. The dry run and tests need neither the account nor the SDK.

No Oracle account yet? Sign up at [oracle.com/cloud/free](https://www.oracle.com/cloud/free/). **Your home region choice is permanent**, and Always Free resources exist only there, so choose it deliberately; larger regions tend to free up sooner, though nothing is guaranteed. Create an API key under Profile → User Settings → API Keys, and keep the private key out of chat, repos and screenshots.

```bash
git clone https://github.com/ArchibongHQ/oracle-free-vps-slot-snag.git
cd oracle-free-vps-slot-snag
pip install -r requirements.txt   # official OCI SDK, live runs only

export OCI_TENANCY_OCID=... OCI_USER_OCID=... OCI_FINGERPRINT=...
export OCI_PRIVATE_KEY_PATH=/path/to/oci_api_key.pem   # chmod 600

python3 oracle_free_vps_slot_snag.py discover-all   # list subscribed regions and their ADs/subnets/images
python3 oracle_free_vps_slot_snag.py init           # wizard writes config.json (chmod 600)
python3 oracle_free_vps_slot_snag.py check-config   # guard + required fields
python3 oracle_free_vps_slot_snag.py dry-run        # mock loop, no Oracle calls
python3 oracle_free_vps_slot_snag.py run            # hunt for real
```

Prefer not to clone? Download the [latest release](https://github.com/ArchibongHQ/oracle-free-vps-slot-snag/releases/latest) archive (`.zip` or `.tar.gz`, with `SHA256SUMS.txt`) and run the same commands inside it.

**The first failure most people hit:** `config error: missing credential env vars` on a live command, or an auth stop on the first attempt. That means one of the four `OCI_*` variables is unset in the shell that launched the tool, or the fingerprint does not match the uploaded public key. Fix the environment, re-run `discover` for your region to prove the credentials work read-only, then `check-config` and `dry-run` again before `run`. The tool stops on auth errors by design; it will not loop until the credentials fix themselves.

## Standard Procedure

A typical hunt:

1. `discover-all` (or `discover --region <your-home-region>`) and note the availability domains, a subnet OCID and an ARM image OCID for each region you want to hunt.
2. `init` for the wizard, or copy `config.example.json` to `config.json` and edit it. Put your SSH **public** key in `ssh_public_key`. Never put private keys or tokens in the config.
3. `check-config` — expect one line naming your targets, size, interval and `Always Free only` (or `PAID opt-in` if you deliberately set both opt-ins).
4. `dry-run` — expect a mock success on attempt 3 and a `result.json` in the state directory. Delete that mock `result.json` before a live run so `status` never confuses the two.
5. `run` in the foreground for a first live attempt, or start it unattended (below) once you trust the config.
6. While it hunts: `python3 oracle_free_vps_slot_snag.py status` shows attempts logged and the last events. On success you get a notification and `result.json` with the instance ID, region and availability domain.
7. After success: SSH in with the key pair you configured, back up the boot volume, and run a real workload (see [Honest Limits](#honest-limits) on idle reclamation).

**Run it unattended:**

- **Docker:** `cp config.example.json state/config.json`, fill it in, put the `OCI_*` variables in `.env`, then `docker compose up -d`. State persists in `./state`.
- **systemd:** the hardened unit in `scripts/oracle-free-vps-slot-snag.service` (`ProtectSystem=strict`, dedicated state directory) — adjust the paths to where you installed the tool.
- **Shell / PowerShell:** `scripts/run.sh start|stop|status|logs` on Linux/macOS; `scripts/run.ps1` on Windows.

## Agent Skill

This repo ships an agent skill so a coding agent can set the tool up with you, under the same safety rules:

- **`SKILL.md`** — the task playbook: confirm account and home region, never ask for secrets in chat, install, discover, configure, `check-config`, `dry-run`, then run; paid sizes only on explicit instruction.
- **`AGENTS.md`** — the safety rules for any agent working in this repo or helping a user run the tool.

Point Claude, Codex or any coding agent at this repo and ask it to follow `SKILL.md`. Both files are plain Markdown with standard shell commands; there is no proprietary tooling, and every step also works by hand from the Quick Start. There is no MCP server in this release. Compatibility claim, stated exactly: the skill is agent-agnostic Markdown, written to be followed by Claude, Codex or any coding agent; it has not been separately certified against each agent.

## Configuration, Privacy and Safety

Configuration lives in `config.json` (see [`config.example.json`](config.example.json) for the shape, placeholders only):

| Option | Default | Effect |
|---|---|---|
| `shape` | `VM.Standard.A1.Flex` | Instance shape; anything else needs both paid opt-ins |
| `ocpus` / `memory_gb` | `2` / `12` | Size; above the free ceiling needs both paid opt-ins |
| `boot_volume_gb` | `50` | Boot volume; capped at 200 without paid opt-in |
| `interval_seconds` | `60` | Wait between capacity retries; minimum 10, enforced |
| `max_duration_seconds` | `604800` (7 days) | Hunt time budget, then stop and notify |
| `display_name` | `oracle-free-vps-slot-snag` | Instance name in Oracle Cloud |
| `ssh_public_key` | — (required) | Public key installed on the instance |
| `assign_public_ip` | `true` | Whether the VNIC gets a public IP |
| `allow_paid` | absent/false | Config half of the paid opt-in; `--allow-paid` is the other half |
| `notifications` | file always | `telegram` / `discord` / `webhook` booleans |
| `targets[]` | — (required) | Per region: `region`, `compartment_id`, `subnet_id`, `image_id` or `image_ids`, `availability_domains` |

A single-region shorthand (top-level `region`, `compartment_id`, `subnet_id`, `image_id`, `availability_domains`, no `targets`) is also accepted.

**Secrets.** Read from the environment only: `OCI_TENANCY_OCID`, `OCI_USER_OCID`, `OCI_FINGERPRINT`, `OCI_PRIVATE_KEY_PATH`, and optionally `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL`, `SNAG_WEBHOOK_URL`. With no credential variables set, live commands refuse to start and name what is missing; `check-config`, `dry-run`, `status` and `version` still work. Secrets are never written to config, logs or metrics by this tool.

**Privacy.** The tool talks to Oracle Cloud (your tenancy, your credentials) and, only if you enable them, your notification endpoints. Status messages contain the instance ID, region and availability domain on success. There is no analytics, no telemetry and no third-party service in between. Local state files stay in the state directory you choose; `config.json`, `.env`, `*.pem` and state files are git-ignored so they are not committed by accident.

**Safety gates, restated in full:** Always Free guard on by default; paid sizes need config **and** CLI opt-in; auth/config errors stop immediately; 10 consecutive unknown errors stop for review; rate limits back off to a 900-second cap; polling floor of 10 seconds; time budget always finite. There is no undo for a launched instance — termination is yours to do in Oracle Cloud — which is why the guard and the dry run come first.

## Commands

| Command | What it does | Needs credentials? |
|---|---|---|
| `version` | Print the tool version | No |
| `init` | Config wizard; writes `config.json` with mode 600 | No |
| `check-config` | Validate config and guard; print a one-line summary | No |
| `dry-run` | Full loop against a mock client; no Oracle calls | No |
| `status` | Show `result.json` and recent metric events from the state dir | No |
| `discover --region <region>` | List ADs, compartments, subnets and ARM images in one region | Yes |
| `discover-all` | Same listing for every region subscribed in the tenancy | Yes |
| `run` | Hunt live across the configured targets | Yes |

Global options: `--config <path>` (default `config.json`), `--state-dir <path>` (default `.`), `--region <region>` (for `discover`), `--allow-paid` (the CLI half of the paid opt-in). Exit codes: `0` on success, `1` when a hunt ends without an instance, `2` on a config error.

<details>
<summary>Notifications in detail</summary>

Set the channel booleans in config and the matching environment variables:

- **File:** always on — `notifications.log` in the state directory.
- **Telegram:** `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
- **Discord:** `DISCORD_WEBHOOK_URL`.
- **Generic webhook:** `SNAG_WEBHOOK_URL`, receives JSON `{"text": ..., "at": ...}`.

If a notification channel fails, the failure is logged by type in `snag.log` and the hunt continues; a broken webhook never stops a launch.

</details>

## Honest Limits

- **Capacity is Oracle's to give.** No tool can guarantee a slot or a timeframe, and this one does not claim to.
- **The free ceiling is 2 OCPU / 12 GB total** for Always Free tenancies since June 2026 (older guides say 4/24). Oracle's own wording is in [Always Free Resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm?Highlight=always+free); re-check it before relying on any number here, because free tiers change. Exceeding the allowance can get A1 instances disabled and deleted.
- **Always Free lives in your home region.** Extra configured regions only make sense for paid/PAYG hunting; the guard still applies unless you opt in twice.
- **Idle instances may be reclaimed.** Oracle may reclaim Always Free instances that stay under its idle thresholds over 7 days. Run something real on it; this tool deliberately installs no fake load.
- **PAYG changes the trade-off.** Paid accounts often see capacity sooner and Always Free resources stay free on PAYG, but anything beyond them bills — which is exactly why the guard defaults on.
- **One instance, then stop.** Splitting the allowance across two smaller instances means configuring and running the hunt again for the second one.

## Repository Map

| Path | What it owns |
|---|---|
| `oracle_free_vps_slot_snag.py` | The whole tool: guard, loop, clients, notifier, CLI |
| `config.example.json` | Placeholder config shape; copy and fill |
| `requirements.txt` | The one runtime dependency (official OCI SDK) |
| `SKILL.md` / `AGENTS.md` | Agent playbook and safety rules |
| `scripts/` | `run.sh`, `run.ps1`, hardened systemd unit |
| `Dockerfile` / `docker-compose.yml` | Container run with persistent state volume |
| `tests/test_snag.py` | Mocked-OCI unit suite; no account needed |
| `LICENSE` | MIT licence text |

## Development

```bash
python3 -m unittest discover -s tests -v
python3 oracle_free_vps_slot_snag.py version
```

The suite covers rotation across regions/ADs/images, auth and config stops, rate-limit backoff, the error limit, timeout, every guard refusal, the two-opt-in rule, the polling floor, error classification, the mock dry run and the single-region shorthand — all against scripted fake clients, so it runs anywhere with no account and no SDK. Keep the tool single-file and dependency-light; behaviour changes come with tests. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Status and Roadmap

| Item | State |
|---|---|
| Version | v0.1.0 |
| State | Active; first release 13 December 2026 |
| Release | [Latest release](https://github.com/ArchibongHQ/oracle-free-vps-slot-snag/releases/latest) — `.zip` and `.tar.gz` archives plus `SHA256SUMS.txt` |
| Platforms | Linux, macOS, Windows (runner scripts); Docker and systemd for unattended runs |
| Agents | Agent-agnostic skill (`SKILL.md`); no MCP server in this release |

**Roadmap intentions** (not shipped, no dates promised): clearer first-run guidance for choosing a home region; a `--once` single-attempt mode for cron-style use; release archives built and checksummed by CI. Shipped behaviour is what the sections above describe; if it is not described there, it does not exist yet.

## Contributing

Bug reports and small, focused pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md): run the test suite, never include credentials or real OCIDs in an issue, and keep the guard and polling floor intact — changes that weaken either will not be merged. Security concerns: see [SECURITY.md](SECURITY.md). Conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Legal

This is an independent open-source tool. It is not affiliated with, endorsed by or supported by Oracle. Oracle Cloud, OCI and Ampere are names belonging to their respective owners; they are used here only to say what the tool talks to. You are responsible for your tenancy, your credentials, anything you launch, and for respecting Oracle's terms and acceptable-use policies — including polling politely, which this tool enforces but you can still misconfigure around. Always Free limits are Oracle's to change; the guard reflects the limits as documented when this release was made.

## Licence

MIT. You may use, copy, modify and distribute this software, including commercially, provided the copyright and permission notices are kept. Full text in [LICENSE](LICENSE).

Maintained by Peter Archibong (ArchibongHQ) — contact via [GitHub profile](https://github.com/ArchibongHQ).

If this saved you time, a star helps others find it.
