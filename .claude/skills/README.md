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
