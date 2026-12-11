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
| `t` | TV mode: every page in turn, full screen. Any key or click leaves it |
| `m` | Music on or off |
| `a` | 4:3, the screen as broadcast, or Fill, stretched over the whole window |
| `x` | CRT: scanlines, glow and a curved-glass edge |
| `o` | Power: the picture shrinks to a bright line and a dot, as an old TV did. `o` or a number turns it back on |

You can also click a headline or a coloured link, or use the remote control under the screen.
**Full story** opens the original article.

## Pages

| Page | What |
|---|---|
| 100 | Index: the logo in block graphics, top stories and every section |
| 400 | Weather for your town, from [Open-Meteo](https://open-meteo.com/) |
| 600 | TV: what's on now on each channel; 601 onwards, each channel's next day |
| 700 | Fastext Quiz: 10 questions a round, answered with the coloured keys |
| 800 | Home: the states of the Home Assistant entities you choose |
| 850 | Now Playing: what's on Plex, with each poster in block graphics |
| others | Your feeds, each on its own block of pages |

## Music

**Music** plays original easy-listening jazz, made live in the browser: electric piano chords,
walking bass, brushed drums and a vibraphone tune. The progressions change every 8 bars and
the key every 32, so it doesn't loop. Browsers only play sound after a click or a key press, so
it starts on the first one if it was on last time.

**Style** (or the S key) changes what it plays, and the choice is kept in the browser:

| Style | What |
|---|---|
| Jazz | Electric piano, walking bass, brushes and vibes (the default) |
| Bossa | A bossa nova lilt: piano, bass on the off-beats, rim clicks |
| Synth | Pads, an arpeggio and a drum machine |
| Ambient | Slow pads and the odd note, no drums |
| Chip | Square-wave arpeggios, as a home computer would play them |

`?style=synth` (or any of the others) picks one from the address.

## Fastext Quiz

Page 700 is a quiz. Press red to start a round of 10 questions. Each has four answers, one on
each coloured key: press the key (or R, G, Y, C), or click the answer. You see
straight away whether you were right, and your score at the end. Number keys still go to
other pages.

## Home Assistant

On `/settings`, give the Home Assistant address (such as `http://192.168.1.10:8123`), a long-lived
access token and the entities to show, one per line. Make the token on a Home Assistant user
that isn't an administrator (Profile, Security tab). Page 800 then shows each entity's name and
state, read every 30 seconds. The token is kept in `settings.json` on the server and never sent
to the browser.

## Plex

On `/settings`, give the Plex address and a Plex token. If Plex requires secure connections,
use its `plex.direct` address (such as `https://192-168-1-20.<id>.plex.direct:32400`): a bare IP
address fails Plex's certificate. Page
850 then shows everything playing, one subpage each: the poster in teletext block graphics, the
title, who's watching on what, and a progress bar. It's read every 15 seconds.

With **A newsflash when something starts playing** ticked (the default), every screen flashes
"Heather is watching Bluey S02 E05: Sleepytime" for 20 seconds when a new stream starts.

The posters bend one rule: a real set could only change colour a few times a row, but here each
cell has its own two colours, so posters stay recognisable.

## Newsflash

Home Assistant can put a flashing message on every screen showing stevefax. The settings page
shows the token. In Home Assistant's `configuration.yaml`, with the token in `secrets.yaml`:

```yaml
rest_command:
  stevefax_flash:
    url: http://<stevefax address>/api/flash
    method: post
    headers:
      Authorization: !secret stevefax_flash
    content_type: application/json
    payload: '{"title": "{{ title }}", "text": "{{ text }}", "seconds": {{ seconds | default(30) }}}'
```

`secrets.yaml` holds `stevefax_flash: Bearer <token>`. Then call `rest_command.stevefax_flash`
from an automation with `title` and `text`. An empty `text` clears the flash. A tap or key
press closes it on that screen.

## Pop-out remote

In Edge and Chrome, **Pop out** (or the P key) moves the remote into a small window that floats
above everything else, so the screen can fill the main window. Close that window (or press
**Pop in**) to put the remote back. Other browsers don't have floating windows, so the button
isn't shown there.

## For a TV or a spare screen

Open `/?tv=1&crt=1` (add `&aspect=fill` for a widescreen). It goes through every page by
itself: 10 seconds a page, 8 seconds a subpage. Music needs one key press or click, unless the
browser is started with `--autoplay-policy=no-user-gesture-required`.

For a small screen of its own, such as a Raspberry Pi with the 7" touchscreen, give it a name
and start it in kiosk mode: `/?screen=flipboard&kiosk=1&aspect=fill#850`. Kiosk mode hides the
remote control and the other buttons and fills the display; tap the coloured Fastext row or a
headline to move around. Add `&tv=1` to have it go through the pages by itself.

The **Screens** section on `/settings` lists every named screen (browsers without a name share
"default") with two switches: the remote control (number pad and colour buttons) and the other
buttons (TV mode, Music, Style, 4:3, CRT, Pop out, Story, Settings). A screen picks up a change within 5 seconds,
so you can turn the Flipboard's remote on from your phone and off again. On short screens the
remote sits on one row under the page.

Each screen can also have its CRT filter, shape (4:3 or fill), TV mode, music and music style
fixed there, or left as "Screen's choice" so its own buttons decide. A fixed setting is applied
when it arrives or changes, so a screen in kiosk mode can be switched to CRT from your phone.
Music on a screen nobody touches needs its browser started with
`--autoplay-policy=no-user-gesture-required`.

## Feeds

Open **Settings** (`/settings`, or the Settings key on the remote) to add or remove feeds, set the town for the weather, and pick
the country and channels for the TV listings. Each feed uses its page for the headlines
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

## TV listings

Listings come from [epgshare01](https://epgshare01.online/)'s free XMLTV guides, fetched every 3
hours. Pick the channels on the settings page, using the guide's own names: your region's BBC One
is for example `BBC One S West HD` or `BBC One Lon HD`, and the page lists every name. The guide
has one schedule per region, not per county.

## Credits

The screen font is [Bedstead](https://bjh21.me.uk/bedstead/) by Ben Harris, which is in the
public domain (CC0).

Quiz questions come from [Open Trivia DB](https://opentdb.com/) under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). If it can't be reached,
stevefax uses a few questions of its own.
