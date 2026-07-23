# Skill Compass

[简体中文](README.zh-CN.md)

Skill Compass is a local-first personal launchpad for Agent Skills on macOS.
Describe a task instead of memorizing a Skill name, browse public Skills, and
keep private notes about the tools you actually use.

![Skill Compass launchpad](docs/images/launchpad.png)

## Highlights

- **Task-first local search** — find an installed Skill by intent, aliases, use
  cases, examples, tags, or category.
- **Public Skill Store** — browse rankings and ecosystem categories or search
  the public directory.
- **Safe lifecycle previews** — inspect source, target agents, file changes,
  size limits, and static risk before install, update, or uninstall.
- **Manual fallback for complex suites** — show bounded upstream requirements
  and commands without auto-running setup scripts.
- **Personal memory** — favorites, notes, recent use, usage count, and known
  status stay in this browser.
- **Bilingual interface** — switch between Simplified Chinese and English
  without losing the current page or search.
- **Dependency-light** — Python standard library backend and browser-native
  JavaScript; no frontend build step.

## Requirements

- macOS 13 or later
- Python 3.11 or later
- Node.js 18 or later only for Store install, update, and uninstall actions
- Git for cloning the repository

Without Node.js, local search, the launchpad, notes, and public browsing remain
available; lifecycle buttons explain why they are disabled.

## Install

```bash
git clone https://github.com/YOUR_ACCOUNT/skill-compass.git
cd skill-compass
./install.sh --dry-run
./install.sh
```

Then open [http://127.0.0.1:48765](http://127.0.0.1:48765), or run:

```bash
skill-compass
skill-compass api
skill-compass --url
```

The legacy `skill-help` command remains available.

### Existing Skill Help users

If the installer detects the old `com.codex.skill-help-server` LaunchAgent, it
stops without changing anything. Review the dry run, then migrate explicitly:

```bash
./install.sh --dry-run --migrate-legacy
./install.sh --migrate-legacy
```

The browser migrates old favorites, notes, and locale preference on first load.
Installer backups are stored under
`~/.local/share/skill-compass/installer-backups/`.

### Custom port

```bash
./install.sh --port 49123
```

## Upgrade

```bash
git pull --ff-only
./install.sh
```

A reinstall creates a recoverable backup before replacing installed program
files. Personal metadata lives outside the installation and is not overwritten.

## Uninstall

Preview and then confirm:

```bash
./uninstall.sh --dry-run --yes
./uninstall.sh --yes
```

Uninstall removes only a verified Skill Compass directory, its two command
links, and the `dev.skillcompass.server` LaunchAgent. It preserves personal
metadata and lifecycle/installer backups.

## Configuration

New variables take precedence over the legacy aliases.

| Preferred | Legacy alias | Purpose |
| --- | --- | --- |
| `SKILL_COMPASS_PORT` | `SKILL_HELP_PORT` | Local HTTP port |
| `SKILL_COMPASS_ROOTS` | `SKILL_HELP_ROOTS` | Colon-separated Skill roots |
| `SKILL_COMPASS_BIN_DIRS` | `SKILL_HELP_BIN_DIRS` | Colon-separated command directories |
| `SKILL_COMPASS_METADATA_FILE` | `SKILL_HELP_METADATA_FILE` | Personal Chinese metadata override |
| `SKILL_COMPASS_URL` | `SKILL_HELP_URL` | Terminal command URL override |

The default personal metadata file is
`~/.config/skill-compass/summaries.local.zh.json`. It is never written into the
Git repository and is preserved during upgrades.

## Store and installation safety

![Public Skill Store](docs/images/store.png)

Standard public Skills use the pinned `skills` CLI workflow after a two-stage
preview and confirmation. Multi-Skill repositories are inspected only for the
selected Skill directory. Root-level suites or custom setup flows fall back to
a manual guide:

![Manual installation guide](docs/images/manual-install.png)

Skill Compass treats upstream README text as untrusted, limits extracted
content, flags risky commands, and never auto-executes complex setup. A static
audit is assistance, not a guarantee; review third-party code before running it.

See [SECURITY.md](SECURITY.md) for the complete security model.

## Privacy

- The server listens only on `127.0.0.1`.
- Favorites and notes stay in browser local storage.
- Skill Compass does not read Codex chat history.
- Personal memory is not uploaded or synchronized.
- Network access is used only for public discovery and requested lifecycle
  operations.

## Known limitations

- The first release supports macOS only.
- Public GitHub HTTPS sources only; no private repository, token, or SSH flow.
- Complex tool suites are guided manually rather than installed automatically.
- Skill Compass does not update itself automatically and is not distributed
  through Homebrew in v1.0.0.

## Development

```bash
make verify
```

The suite uses only Python and Node built-in test runners. Automated tests never
install or remove a real Skill.

## License

[MIT](LICENSE) © 2026 wang shaobo
