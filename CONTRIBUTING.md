# Contributing

Thank you for helping improve Skill Compass.

## Development setup

Requirements:

- macOS 13 or later;
- Python 3.11 or later;
- Node.js 18 or later for JavaScript tests and Skill lifecycle features.

Clone the repository and run:

```bash
make verify
./install.sh --dry-run
```

The application has no Python package dependencies and no frontend build step.

## Change guidelines

1. Keep the local launchpad usable without network access.
2. Add a focused failing test before changing behavior.
3. Run tests with a temporary HOME and fake `launchctl`.
4. Never perform a real Skill install, update, or removal in automated tests.
5. Preserve the documented legacy aliases unless a major release deprecates
   them explicitly.
6. Do not commit private Skill content, personal metadata, logs, backups,
   browser artifacts, credentials, or absolute user paths.

Open a pull request with a concise description, verification commands, and
screenshots for visible UI changes.
