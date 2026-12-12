# Security

## What stevefax protects, and what it doesn't

stevefax has no password or sign-in yet. Run it on your own home network only, and don't open it
to the internet. Anyone who can open it can:

- read every page and use the remote
- change every setting on `/settings`, including the feeds, Home Assistant and Plex
- read the newsflash token that `POST /api/flash` asks for

stevefax keeps the Home Assistant and Plex tokens in `settings.json` on the server and never sends
them to the browser. It serves plain HTTP. HTTPS and sign-in are on the
[roadmap](README.md#roadmap).

Please don't report these known gaps as vulnerabilities.

## Report a vulnerability

Report anything else privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability**. Please don't open a public issue for a security problem.

Include the stevefax version (on `/healthz` or in `pyproject.toml`), what you did, and what
happened. You'll get a reply within 14 days. stevefax is a hobby project, so fixes go into the
next release with no fixed timescale.

Only the latest release gets security fixes.
