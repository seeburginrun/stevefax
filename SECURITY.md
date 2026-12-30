# Security

## What stevefax protects, and what it doesn't

Run stevefax on your own home network only, and don't open it to the internet.

- Anyone who can open stevefax can read every page and use the remote.
- Until you turn on sign-in, anyone who can open stevefax can also change every setting on
  `/settings`, including the feeds and the servers it reads.
- If you turn on **Show the most-blocked sites**, anyone who can open stevefax can read that list.
- Until you turn on HTTPS, stevefax sends the sign-in password over plain HTTP, so anyone who
  can watch your network traffic can read it.
- In reverse proxy mode, stevefax trusts `X-Forwarded` headers from any address, so keep its port
  closed to everything but the proxy.
- After 5 wrong passwords in a minute, sign-in pauses for everyone, so someone on your network
  can keep you out of `/settings` for a while.

stevefax keeps the keys, tokens and passwords for other services, and the newsflash token, in
`settings.json` on the server. The settings page shows the newsflash token only to a signed-in browser, and
never shows the others.

Please don't report these known gaps as vulnerabilities.

## Report a vulnerability

Report anything else privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability**. Please don't open a public issue for a security problem.

Include the stevefax version (on `/healthz` or in `pyproject.toml`), what you did, and what
happened. You'll get a reply within 14 days. stevefax is a hobby project, so fixes go into the
next release with no fixed timescale.

Only the latest release gets security fixes.
