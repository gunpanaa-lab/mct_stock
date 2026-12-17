# Claude skills

These skills come from https://github.com/jeffallan/claude-skills
(commit 06f89ec, MIT license, see `LICENSE-claude-skills`).
Claude Code loads them automatically when it works in this repo.

Only the `plugin/skills/` folders were copied: 71 of the 72 skills.
Left out on purpose:

- `ticket-guard`: it needs the plugin's hooks and a bundled program (`guard.pyz`) to run, which were not copied.
- The plugin's hooks, commands, agents and runtime: they run scripts and change how sessions behave.

All copied files are Markdown text only. No scripts.

## Ponytail

The 7 `ponytail*` skills come from https://github.com/dietrichgebert/ponytail
(commit c018488, MIT license, see `LICENSE-ponytail`). Only the `skills/` folders
were copied. Left out: the hooks, scripts and status line, which run code on their own.
Without the hooks, ponytail is not switched on automatically; Claude uses it on coding
tasks when it fits, or when you type `/ponytail`. `/ponytail-task-to-pr` pushes and
posts on GitHub, so it only runs when you call it by name.

## Cybersecurity

39 skills come from https://github.com/mukul975/anthropic-cybersecurity-skills
(commit 87435c9, Apache-2.0 license, see `LICENSE-cybersecurity-skills` and each skill's `LICENSE`).
Only the ones that fit this app were picked out of 818: a Flask web app with staff
logins, on an Ubuntu server with nginx, certbot and Cloudflare, code on GitHub, and
database backups. Copied per skill: `SKILL.md`, `LICENSE`, and the Markdown files in
`references/` and `assets/`.

Left out: every `scripts/` folder (some skills still mention `scripts/agent.py`; that
file is not here), the plugin manifest, `tools/`, and the other 779 skills (cloud
platforms, Windows and Active Directory, malware analysis, OT/ICS, red-team attack
tooling and so on).

Picked skills, by area:

- Testing the web app: testing-for-broken-access-control, exploiting-idor-vulnerabilities,
  testing-for-xss-vulnerabilities, exploiting-sql-injection-vulnerabilities,
  performing-csrf-attack-simulation, performing-security-headers-audit,
  testing-for-sensitive-data-exposure, testing-for-business-logic-vulnerabilities,
  performing-directory-traversal-testing, testing-for-open-redirect-vulnerabilities,
  exploiting-mass-assignment-in-rest-apis, testing-api-authentication-weaknesses,
  testing-cors-misconfiguration, performing-web-application-vulnerability-triage
- Staff logins: hunting-credential-stuffing-attacks, implementing-api-rate-limiting-and-throttling
- Ubuntu server: hardening-linux-endpoint-with-cis-benchmark, detecting-port-scanning-with-fail2ban,
  analyzing-web-server-logs-for-intrusion, analyzing-linux-audit-logs-for-intrusion,
  implementing-file-integrity-monitoring-with-aide, analyzing-persistence-mechanisms-in-linux,
  performing-linux-log-forensics-investigation, hunting-for-webshell-activity
- HTTPS and remote access: configuring-tls-1-3-for-secure-communications,
  performing-ssl-tls-security-assessment, performing-ssl-certificate-lifecycle-management,
  deploying-cloudflare-access-for-zero-trust, implementing-ddos-mitigation-with-cloudflare,
  deploying-tailscale-for-zero-trust-vpn
- Backups: implementing-immutable-backup-with-restic, validating-backup-integrity-for-recovery,
  implementing-ransomware-backup-strategy
- Code and dependencies: implementing-secret-scanning-with-gitleaks, securing-github-actions-workflows,
  detecting-typosquatting-packages-in-npm-pypi, implementing-semgrep-for-custom-sast-rules
- When something goes wrong: triaging-security-incident, building-incident-response-playbook
