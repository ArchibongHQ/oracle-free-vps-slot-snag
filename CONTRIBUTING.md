# Contributing

Thanks for helping improve Oracle free VPS Slot Snag.

## Before you start

- Run the test suite: `python3 -m unittest discover -s tests -v`
  (mocked OCI; no Oracle account or SDK needed).
- Keep the tool single-file and dependency-light. The official OCI SDK is
  the only runtime dependency and stays lazy-imported.

## Rules that do not bend

- The Always Free guard stays on by default. Paid sizes keep needing both
  opt-ins: `allow_paid` in config **and** `--allow-paid` on the CLI.
- The polling floor stays at 10 seconds, and rate limits keep backing off.
- Secrets stay in environment variables only — never in config, code, logs,
  issues or pull requests. Redact OCIDs, fingerprints and tokens from
  anything you paste.
- Auth and config errors keep stopping the run immediately.

## Making a change

1. Open an issue first for anything larger than a small fix, describing the
   problem and the behaviour you expect.
2. Branch from `main` with a descriptive name (`fix/…`, `feat/…`, `docs/…`).
3. Add or update tests for behaviour changes; keep the suite green.
4. Open a pull request explaining what changed and why, and link the issue.

## Reporting bugs

Include the command you ran, the tool version (`version` command), your
Python version, and the error output with secrets and OCIDs redacted.
Capacity errors from Oracle are expected behaviour, not a bug; a hunt that
stops, loops wrongly, or misclassifies an error is worth reporting.
