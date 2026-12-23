# Dazai CLI Reference

Live sources when anything looks stale: `dazai --help`, `dazai <command> --help`,
https://github.com/haiderbyte/dazai-agent/docs/reference/cli-commands

### Global Flags

```
dazai [flags] [command]        (no subcommand = interactive chat)

  --version, -V             Show version
  -z, --oneshot PROMPT      One-shot: print ONLY the final response (for scripts/pipes)
  -m MODEL  --provider P    Model/provider override for this invocation
  -t, --toolsets LIST       Comma-separated toolsets for this invocation
  --resume, -r SESSION      Resume session by ID or title
  --continue, -c [NAME]     Resume by name, or most recent session
  --worktree, -w            Isolated git worktree mode (parallel agents)
  --skills, -s SKILL        Preload skills (comma-separate or repeat)
  --profile, -p NAME        Use a named profile
  --yolo                    Skip dangerous command approval
  --tui / --cli             Force the Ink TUI / classic REPL
  --ignore-rules            Skip AGENTS.md/SOUL.md/memory/skill injection
  --safe-mode               Disable ALL customizations (troubleshooting)
  --pass-session-id         Include session ID in system prompt
```

### Chat

```
dazai chat [flags]
  -q, --query TEXT          Single query, non-interactive
  --image PATH              Attach a local image to a single query
  -Q, --quiet               Suppress banner, spinner, tool previews
  --checkpoints             Enable filesystem checkpoints (/rollback)
  --max-turns N             Cap tool-calling iterations
  --source TAG              Session source tag (default: cli)
```
(plus the global flags above)

### Configuration

```
dazai setup [section]      Wizard (model|tts|terminal|gateway|tools|agent)
dazai model                Interactive model/provider picker
dazai fallback [add|remove|list]  Fallback provider chain
dazai config [show|edit|get|set|unset|path|env-path|check|migrate]
dazai login / logout       OAuth sign-in / clear stored auth
dazai doctor [--fix]       Check dependencies and config
dazai status [--full]      Component summary (--full: every section)
```

### Tools & Skills

```
dazai tools [list|enable NAME|disable NAME]   Per-platform toolsets (curses UI with no args)

dazai skills list|browse|search QUERY|inspect ID
dazai skills install ID    Hub identifier OR a direct https://…/SKILL.md URL
dazai skills config        Enable/disable skills per platform
dazai skills check|update|uninstall|publish PATH
dazai skills tap add REPO  Add a GitHub repo as a skill source
dazai bundles              Skill bundles (one /<name> alias loads several skills)
```

### MCP Servers

```
dazai mcp add NAME (--url or --command) | remove | list | test NAME
dazai mcp add NAME --url URL --auth oauth   Remote server with OAuth sign-in
dazai mcp configure NAME             Toggle tool selection
dazai mcp-serve                      Run Dazai as an MCP server (mcp-serve plugin)
```
Details (transport, tool discovery): `references/native-mcp.md`.

### Gateway (Messaging Platforms)

```
dazai gateway run|install|start|stop|restart|status|setup
```

20+ platforms: Telegram, Discord, Slack, WhatsApp (Baileys + Business Cloud API), iMessage (Photon — `dazai photon setup`), Signal, Email, SMS, Matrix, Mattermost, Teams, LINE, SimpleX, ntfy, Google Chat, Home Assistant, DingTalk, Feishu, WeCom, Weixin, API Server, Webhooks. Open WebUI connects via the API Server adapter. Most adapters ship under `plugins/platforms/`.
Docs: https://github.com/haiderbyte/dazai-agent/docs/user-guide/messaging/

### Sessions

```
dazai sessions list|browse|rename ID TITLE|delete ID|export OUT|prune|stats
```

### Cron / Webhooks

```
dazai cron list|create SCHED|edit ID|pause|resume|run ID|remove|status
    Schedules: '30m', 'every 2h', '0 9 * * *', ISO timestamp
dazai webhook subscribe NAME|list|remove NAME|test NAME
```
Webhook payloads/routes: `references/webhooks.md`.

### Profiles

```
dazai profile list|create NAME (--clone|--clone-all|--clone-from)|use|show|delete
dazai profile rename A B | alias NAME | export NAME | import FILE
dazai profile migrate-identity A B   Retry a completed rename's session/routing identity migration
```

### Credentials & Pools

```
dazai auth                 Interactive credential manager
dazai auth add [PROVIDER]  Add OAuth or API-key credential (nous, openai-codex, qwen-oauth, …)
dazai auth list|remove P IDX|reset PROVIDER|status
```
Multiple credentials per provider form a pool that rotates automatically and skips exhausted keys.

### Other

```
dazai desktop / gui        Native desktop app
dazai dashboard            Web admin panel + embedded chat (--stop / --status)
dazai proxy                OpenAI-compatible local proxy backed by an OAuth provider
dazai portal               Quick setup / sign in via Nous Portal
dazai kanban <verb>        Multi-agent work-queue board
dazai project              Named multi-folder workspaces (see references/projects-and-folders.md)
dazai skin list|use|set    Switch/tweak skins (see references/themes.md)
dazai pets <verb>          Pet mascots (see references/petdex.md)
dazai memory setup|status|off|reset   Memory provider
dazai secrets bitwarden|onepassword   External secret stores
dazai moa                  Mixture-of-Agents slots
dazai hooks / security / backup / import / checkpoints / console
dazai logs [-f] [errors]   View agent/error logs
dazai send                 One-off message through a gateway platform
dazai pairing / plugins / insights / journey / computer-use
dazai acp                  ACP server (IDE integration)
dazai completion bash|zsh|fish
dazai update / uninstall
```

Plugin- and provider-supplied subcommands (e.g. `dazai photon setup`) only appear once their plugin is installed/active. Importing from OpenClaw, Claude Code, Codex CLI or Cursor (`dazai import-agent <agent>`, plus the older `dazai claw migrate|cleanup`) comes from the `agent-importers` plugin; a fresh `dazai setup` that finds one of those agents offers to install it.

### Where to Find Things

| Looking for... | Location |
|---|---|
| Config options | `dazai config edit` · [Configuration docs](https://github.com/haiderbyte/dazai-agent/docs/user-guide/configuration) |
| Tools / toolsets | `dazai tools list` · [Tools reference](https://github.com/haiderbyte/dazai-agent/docs/reference/tools-reference) |
| Skills catalog | `dazai skills browse` · [Skills catalog](https://github.com/haiderbyte/dazai-agent/docs/reference/skills-catalog) |
| Provider setup | `dazai model` · [Providers guide](https://github.com/haiderbyte/dazai-agent/docs/integrations/providers) |
| Env variables | `dazai config env-path` · [Env vars reference](https://github.com/haiderbyte/dazai-agent/docs/reference/environment-variables) |
| Gateway logs | `~/.dazai/logs/gateway.log` (or `dazai logs`) |
| Sessions | `dazai sessions browse` (reads state.db) |
