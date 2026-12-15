# Claude skills

These skills come from https://github.com/jeffallan/claude-skills
(commit 06f89ec, MIT license, see `LICENSE-claude-skills`).
Claude Code loads them automatically when it works in this repo.

Only the `plugin/skills/` folders were copied: 71 of the 72 skills.
Left out on purpose:

- `ticket-guard`: it needs the plugin's hooks and a bundled program (`guard.pyz`) to run, which were not copied.
- The plugin's hooks, commands, agents and runtime: they run scripts and change how sessions behave.

All copied files are Markdown text only. No scripts.
