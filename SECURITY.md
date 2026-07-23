# Security Policy

## Supported version

Security fixes are provided for the latest published release.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting or Security Advisory flow.
Do not include credentials, private Skill contents, access tokens, or personal
filesystem data in a public issue.

Please include:

- the affected Skill Compass version;
- the macOS and Python versions;
- a minimal reproduction using a temporary HOME when possible;
- the expected and observed security behavior.

## Security model

Skill Compass binds to `127.0.0.1`, requires same-origin JSON and a session CSRF
token for mutations, and runs subprocesses with argument arrays rather than a
shell. Public repositories are inspected in a temporary directory with path,
symlink, file-size, total-size, and static-risk checks.

Static inspection reduces risk but cannot prove that a third-party Skill is
safe. High-risk automatic installs are blocked. Complex setup scripts are shown
as manual upstream instructions and are never executed by Skill Compass.

Personal notes and favorites stay in browser local storage. Skill Compass does
not read Codex chat history and does not sync personal memory.
