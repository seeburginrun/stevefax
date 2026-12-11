# stevefax

Teletext-style pages from your RSS feeds. Each feed gets a block of page numbers, like the TV
text services of the 1980s and 90s: its headlines on one page and a page for each story after it.

![Page 101](docs/page-101.png)

## Use it

| Key | What it does |
|---|---|
| `0`–`9` | Type a 3-digit page number (`100` is the index) |
| Left / Right, Page Up / Page Down | The previous or next page |
| Up / Down | The previous or next subpage (`1/3`), which otherwise turn every 12 seconds |
| `r` `g` `y` `c`, or F1–F4 | The red, green, yellow and cyan links on the bottom row |

You can also click a headline or a coloured link, or use the remote control under the screen.
**Full story** opens the original article.

## Feeds

Open **Feeds** (`/settings`) to add or remove feeds. Each feed uses its page for the headlines
and the 29 pages after it for its stories, so leave 30 pages between feeds. Feeds are fetched
every 5 minutes, and the last stories are kept if a fetch fails.

The first start has BBC News (101), World (140), Sport (301) and Technology (501). RSS gives
a headline and a summary of one or two sentences, so story pages are short, as they were on TV.

## Run it

```bash
uv sync
uv run stevefax          # http://localhost:8750
uv run pytest
```

| Setting | Default | |
|---|---|---|
| `STEVEFAX_DATA` | `data` | where `feeds.json` and `cache.json` live |
| `STEVEFAX_PORT` | `8750` | |
| `STEVEFAX_HOST` | `0.0.0.0` | |

There's no sign-in, and anyone who can open it can change the feeds. Keep it on your LAN.

## On Unraid

1. Make the data folder: `mkdir -p /mnt/user/appdata/stevefax && chown 99:100 /mnt/user/appdata/stevefax`
2. Copy `deploy/stevefax.xml` to `/boot/config/plugins/dockerMan/templates-user/my-stevefax.xml`.
3. **Docker > Add Container**, pick the **stevefax** template, **Apply**.

A version tag (`v0.1.0`) builds the image `ghcr.io/seeburginrun/stevefax` through GitHub Actions.

## Credits

The screen font is [Bedstead](https://bjh21.me.uk/bedstead/) by Ben Harris, which is in the
public domain (CC0).
