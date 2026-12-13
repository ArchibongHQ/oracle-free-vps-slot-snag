# Security

## Reporting a vulnerability

Please do not open a public issue for a security problem. Contact the
maintainer privately through the GitHub profile linked in the README,
with enough detail to reproduce the issue. Never include real credentials,
private keys, fingerprints or tokens in a report.

## Security model

- Credentials and notification tokens are read from environment variables
  only. They are never read from the config file and never logged.
- The Always Free guard refuses paid shapes and sizes by default; exceeding
  the ceiling requires `allow_paid` in config **and** `--allow-paid` on the
  command line.
- Auth and config errors stop the run immediately instead of retrying.
- Polling has an enforced 10-second floor and exponential backoff on rate
  limits (capped at 900 seconds).
- `config.json`, `.env`, `*.pem` and state files are git-ignored.

## Your responsibilities

Keep your OCI private key private (file mode 600, never in chat, repos or
screenshots), use a least-privilege API user where practical, and terminate
any instance you no longer want — this tool launches and stops; it does not
manage the instance afterwards.
