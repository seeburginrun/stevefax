# stevefax

> [!NOTE]
> stevefax is a flippant hobby project, named after a friend's nickname from 20 years ago. It was
> built with the help of AI (Claude, by Anthropic). Don't use it in production.

stevefax turns your RSS feeds into teletext pages, like the TV text services of the 1980s and
90s. Each feed gets a block of page numbers: its headlines on the first page, then one page per
story.

![The index on page 100](docs/page-100.png)

> [!WARNING]
> Until you turn on sign-in, anyone who can open stevefax can change the feeds and settings. The
> pages and the remote never need a password. Run it on your own network only. See [Security](#security).

## Built with

| Part | What it uses |
|---|---|
| Server | Python 3.12, [FastAPI](https://fastapi.tiangolo.com/) run by [uvicorn](https://www.uvicorn.org/) |
| Fetching | [httpx](https://www.python-httpx.org/) for feeds, weather, TV listings, Home Assistant, Plex, Jellyfin and the other servers at home |
| Feeds | [feedparser](https://feedparser.readthedocs.io/) |
| Posters | [Pillow](https://python-pillow.org/) turns Plex and Jellyfin posters into block graphics |
| Forms | python-multipart, for the settings page |
| Browser | Plain HTML, CSS and JavaScript, with no framework and no build step |
| Music | The Web Audio API, playing notes it makes up as it goes |
| Font | [Bedstead](https://bjh21.me.uk/bedstead/), a teletext font |
| Storage | JSON files in the data folder, with no database |
| Tooling | [uv](https://docs.astral.sh/uv/), hatchling, ruff and pytest |
| Image | Docker, built from `python:3.12-slim` by GitHub Actions |

Outside services: [Open-Meteo](https://open-meteo.com/) for weather,
[epgshare01](https://epgshare01.online/) for TV listings, [Open Trivia DB](https://opentdb.com/)
for quiz questions and [Wikipedia](https://en.wikipedia.org/) for On This Day. Home Assistant, Plex,
Jellyfin, Mealie, Speedtest Tracker, AdGuard Home, Pi-hole and Unraid are optional and stay on your
own network. The diary reads the calendar addresses you give it.

## Run it

```bash
uv sync
uv run stevefax          # http://localhost:8750
uv run pytest
```

| Environment variable | Default | What |
|---|---|---|
| `STEVEFAX_DATA` | `data` | The folder for `feeds.json`, `settings.json` and the caches |
| `STEVEFAX_PORT` | `8750` | The port stevefax listens on |
| `STEVEFAX_HOST` | `0.0.0.0` | The address stevefax listens on (`0.0.0.0` for every network interface) |

## Install on Unraid

1. Copy `deploy/stevefax.xml` to `/boot/config/plugins/dockerMan/templates-user/my-stevefax.xml`.
2. Open **Docker > Add Container**, pick the **stevefax** template and click **Apply**.

## Use it

| Key | What it does |
|---|---|
| `0`–`9` | Type a three-digit page number (`100` is the index) |
| Left / Right, Page Up / Page Down | Previous or next page |
| Up / Down | Previous or next subpage (`1/3`). Subpages also turn every 12 seconds |
| `r` `g` `y` `c`, or F1–F4 | The red, green, yellow and cyan links on the bottom row |
| `h` | Hold: this page stays as it is, with no new subpage and no update, until you press it again or change page |
| `v` | Reveal: shows the hidden answers on the jokes page. You can tap the gap instead |
| `t` | TV mode: every page in turn, full screen. Any key or click leaves it |
| `m` | Music on or off |
| `s` | Music style |
| `a` | 4:3 as broadcast, or Fill to stretch over the whole window |
| `x` | CRT: scanlines, glow and a curved-glass edge |
| `p` | Pop the remote out into a floating window |
| `z` | Sleep: powers the screen off after 15, 30, 60 or 90 minutes. Each press asks for longer, then turns it off |
| `o` | Power off: the picture shrinks to a bright line and a dot, like an old TV. `o` or a number turns it back on |

You can also click a headline or a coloured link, or use the remote. The remote sits under the
screen, or beside it on a wide window. **Full story** opens the original article.

## Pages

| Page | What |
|---|---|
| 100 | Index: the logo, top stories and every section |
| 400 | Weather for your town |
| 470 | Horoscopes, one sign a subpage |
| 471 | Games: Button Basher, with reviews, letters and cheats for games that don't exist |
| 472 | Recipes: tonight's meal from Mealie, with its ingredients and method |
| 473 | Broadband: your latest speed test and the week's daily averages, from Speedtest Tracker |
| 474 | Ad blocking: the last day's queries and the share blocked, from AdGuard Home or Pi-hole |
| 475 | Diary: the next 7 days from your calendars |
| 476 | Jokes and riddles, with the answers hidden until you press Reveal |
| 477 | Home server: your Unraid array, disks and containers |
| 478 | On This Day, from Wikipedia |
| 480 | Pop charts: your week's top 10 songs and artists, from Last.fm or Libre.fm |
| 600 | TV: what's on now on each channel. 601 onwards: each channel's next day |
| 700 | Fastext Quiz: 10 questions a round, answered with the coloured keys |
| 800 | Home: the Home Assistant entities you choose |
| 850 | Now Playing: what's on Plex and Jellyfin, each poster drawn in block graphics |
| others | Your feeds, each on its own block of pages |

Every page except the index and your feeds has a switch in **Settings > Pages**. A page that's off
disappears from the index, the Fastext keys and TV mode, and stevefax stops asking the server
behind it. The index lists a page only once it's set up, so Weather appears
after you set a town.

When a feed or the weather hasn't updated for an hour, its pages keep the last version and show a
red line at the top with the time of the last update.

## TV listings

stevefax reads the free XMLTV guides from [epgshare01](https://epgshare01.online/) every 3
hours. Pick channels on the settings page by the guide's own names, such as `BBC One Yorks HD`.
The page lists every name. The guide has one schedule per region, not per county.

![A channel's day on page 601, with the CRT filter on](docs/page-601-crt.png)

## Horoscopes

Page 470 shows the day's horoscope for each star sign, one sign a subpage, turning over by itself
as teletext's did. stevefax writes them itself from its own phrases, so they need no setting up
and no outside service. Everyone sees the same reading all day, and a new one the next day.
They're for fun.

## Games

Page 471 is Button Basher, a games magazine in five subpages: the news, two reviews, letters and
cheats. stevefax writes it from its own phrases, like the horoscopes, with a new issue each day. It
made up the games, the readers and the staff (The Moth, Uncle Cartridge, Gran Pixel and Professor Lag).

For real games news, add a games site's RSS feed under **Settings > Feeds**.

## Recipes

Page 472 shows today's dinner from your [Mealie](https://mealie.io/) meal plan: the ingredients,
then the method, over as many subpages as they need. With no dinner planned, it shows the day's
other meals.

1. In Mealie, open your profile and make an API token.
2. On `/settings`, under **Recipes**, enter your Mealie address and the token.

stevefax reads the plan every 15 minutes. It needs a Mealie version with households (2.0 or later).

![A made-up recipe on page 472](docs/page-472-recipe.png)

## Broadband

Page 473 shows the latest download, upload and ping from
[Speedtest Tracker](https://docs.speedtest-tracker.dev/), then the last week as bars, one for each
day's average.

1. In Speedtest Tracker, make an API token that can read results and nothing else.
2. On `/settings`, under **Broadband**, enter the address and the token.

stevefax reads the results every 15 minutes and never starts a speed test.

![Made-up speeds on page 473](docs/page-473-broadband.png)

## Ad blocking

Page 474 shows how many DNS queries your blocker answered in the last day and the share it blocked.
On `/settings`, under **Ad blocking**, pick one:

- **AdGuard Home** needs its address, username and password.
- **Pi-hole** needs version 6, its address and an app password.

stevefax reads the numbers every 5 minutes.

**Show the most-blocked sites** adds the top 10. That list hints at what people on your network
browse, and anyone who can open stevefax can read it, so it starts off.

## Diary

Page 475 shows the next 7 days from up to 5 calendars. On `/settings`, under **Diary**, enter each
calendar's iCal (`.ics`) address, one per line. In Google Calendar, that's the **Secret address in
iCal format** in the calendar's settings. Other calendar apps call it a share or subscribe link.

> [!WARNING]
> Anyone who can open stevefax can read this page.

An iCal address works like a password, so the settings page never shows the ones you saved. To
change one, enter them all again. stevefax reads the calendars every 15 minutes and keeps the last
events if a calendar stops answering.

## Jokes and riddles

Page 476 has nine jokes and riddles a day over three subpages. Press **Reveal** (or `v`) to see the
answers, or tap the gap under a question. stevefax picks them from its own list, with no outside
service.

## Home server

Page 477 shows your Unraid server's array, how full it is, each disk's temperature and errors, and
which containers are running. Stopped containers come first. It needs Unraid 7.2 or later, or the
Unraid Connect plugin.

1. In Unraid, go to **Settings > Management Access > API Keys** and make a key. Give it read-only
   permission for the array, disks, info and Docker.
2. On `/settings`, under **Home server**, enter Unraid's address and the key.

stevefax reads the server every 5 minutes and never changes anything on it.

## On This Day

Page 478 shows up to 10 things that happened on today's date, from
[Wikipedia](https://en.wikipedia.org/wiki/Wikipedia:On_this_day/Today). Wikipedia's list has many
wars and disasters, so stevefax leaves out events that mention one. It checks for words, so an odd
one may get through.

## Pop charts

Page 480 shows the songs and artists you played most in the last 7 days, as a top 10, from your
scrobbles on Last.fm or Libre.fm. On `/settings`, under **Pop charts**, pick the service and enter
your username:

- **Last.fm** also needs a free API key. Make one at
  [last.fm/api/account/create](https://www.last.fm/api/account/create).
- **Libre.fm** needs only your username.

stevefax reads your charts once an hour and keeps the key in `settings.json` on the server. Leave
the username empty to turn the charts off. Anything that scrobbles works, such as Navidrome, or
Apple Music through a scrobbling app.

## Fastext Quiz

Go to page 700 and press red to start a round of 10 questions. Each answer sits on a coloured
key: press the key (or R, G, Y, C), or click the answer. You see each result straight away and
your score at the end. Number keys still take you to other pages.

## Home Assistant

On `/settings`, enter your Home Assistant address (such as `http://192.168.1.10:8123`), a
long-lived access token and the entities to show, one per line. Make the token as a Home
Assistant user who isn't an administrator (in Home Assistant, go to **Profile > Security**). Page 800 shows each entity's
name and state and reads them every 30 seconds. stevefax keeps the token in `settings.json` on
the server and never sends it to the browser.

![Home Assistant entities on page 800, with made-up states](docs/page-800-home.png)

## Plex

On `/settings`, enter your Plex address and a Plex token. If your Plex server requires secure
connections, use its `plex.direct` address (such as
`https://192-168-1-20.<id>.plex.direct:32400`). A bare IP address fails Plex's certificate check.

Page 850 shows everything playing, one subpage each: the poster in block graphics, the title,
who's watching on what, and a progress bar. stevefax checks Plex every 15 seconds.

Select **A newsflash on every screen when something starts playing** (on by default) and every screen shows
"Sam is watching Bluey S02 E05: Sleepytime" for 20 seconds when a stream starts.

## Jellyfin

On `/settings`, enter your Jellyfin address (such as `http://192.168.1.20:8096`) and an API key.
To make the key in Jellyfin, go to **Dashboard > API Keys** and click **+**. Page 850 shows what's
playing on Jellyfin after anything on Plex, with the same posters, progress bar and newsflash.

Real teletext sets could only change colour a few times per row. stevefax gives each block its
own two colours, so you can still tell the posters apart.

![Big Buck Bunny on page 850, its poster in block graphics](docs/page-850-now-playing.png)

## Newsflash

Home Assistant can flash a message on every screen showing stevefax. The settings page never
shows the token, so read it on the server:

```bash
docker exec stevefax grep flash_token /data/settings.json
```

Put it in `secrets.yaml` as `stevefax_flash: Bearer <token>`, then add this to
`configuration.yaml`:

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

Call `rest_command.stevefax_flash` from an automation with a `title` and `text`. Send an empty
`text` to clear the flash. A tap or key press closes it on that screen. A flash still showing
comes back after a restart.

## Feeds

Open **Settings** (`/settings`, or the Settings key on the remote) to add or remove feeds, set
the weather town, and pick the country and channels for the TV listings. Each feed takes its
page for headlines and the 29 pages after it for stories, so leave 30 pages between feeds.
stevefax fetches feeds every 5 minutes and keeps the last stories if a fetch fails.

A new install starts with BBC News (101), World (140), Sport (301) and Technology (501). RSS
gives a headline and a one- or two-sentence summary, so story pages are short, as they were on
TV.

## Music

**Music** plays easy-listening tunes that your browser makes up as it goes: chords, a bass line,
drums and a melody. The chords change every eight bars and the key every 32, so you won't hear a
loop. Browsers only play sound after a click or a key press, so the music starts on your first
one if you left it on last time.

**Style** (or `s`) picks what it plays. Your browser remembers the choice.

| Style | Sound |
|---|---|
| Jazz | Electric piano, walking bass, brushes and vibes (the default) |
| Bossa | Piano, bass on the off-beats and rim clicks |
| Synth | Pads, an arpeggio and a drum machine |
| Ambient | Slow pads and the odd note, with no drums |
| Chip | Square-wave arpeggios, like an 80s home computer |

Add `?style=synth` (or another style) to the address to choose one there.

## Pop-out remote

Click **Pop out** (or press `p`) to move the remote into its own small window, so the screen fills the
main window. Close the small window, or click **Pop in**, to put the remote back.

Over plain HTTP the remote opens in a normal pop-up window. Allow pop-ups for stevefax if your
browser blocks it. Edge and Chrome can float the remote above everything else, but only on an
HTTPS address: see [Turn on HTTPS](#turn-on-https).

## Give it your own name and icon

On `/settings`, under **Name and icon**, type a name of up to 11 letters, numbers, spaces or
hyphens and click **Save**. The name replaces "stevefax" on the index page's logo, the top row of
every page and the browser tab. The top row has room for its first 8 characters.

To replace Steve, upload a picture under **Icon** and click **Upload**. stevefax draws it in block
graphics next to the name and uses it as the browser tab icon. On the logo it's only 6 by 3 cells
(12 by 9 pixels), so a detailed photo turns into coloured noise: use a simple, bold, square picture,
such as one shape in a few strong colours. Click
**Go back to Steve** to remove it.

## Install it as an app

Edge and Chrome can install stevefax as an app with its own window and taskbar or dock icon, using
your name and icon from **Settings > Name and icon**. Open stevefax over HTTPS (see
[Turn on HTTPS](#turn-on-https)) and click the install icon in the address bar. On a phone, choose
**Add to Home Screen**. The app is a window onto your stevefax server, so every device shares the
same settings.

## Show stevefax on a TV or spare screen

Open `/?tv=1&crt=1` (add `&aspect=fill` for a widescreen). stevefax goes through every page on
its own: 10 seconds a page, 8 seconds a subpage. Music needs one key press or click, unless you
start the browser with `--autoplay-policy=no-user-gesture-required`.

For a small screen such as a Raspberry Pi with the 7-inch touchscreen, give it a name and start it in
kiosk mode: `/?screen=kitchen&kiosk=1&aspect=fill#850`. Kiosk mode hides the remote and the
other buttons and fills the display. Tap the coloured row or a headline to move around. Add
`&tv=1` to have it go through the pages on its own.

The **Screens** section on `/settings` lists every named screen. Browsers without a name share
"default". Each screen has two switches: the remote (number pad and coloured keys) and the other
buttons (TV mode, Music, Style, 4:3, CRT, Pop out, Full story, Settings). A screen picks up a
change within 5 seconds, so you can turn the kitchen screen's remote on from your phone and off
again.

You can also fix each screen's CRT filter, shape, TV mode, music and music style there, or leave
them as "Screen's choice" for its own buttons to decide. That way you can switch a kiosk screen
to CRT from your phone.

### Alarm clock

Under **Screens**, set an **Alarm** time and its days for a screen. At that time the screen powers on
and starts its music. The browser has to be open, and it plays sound only if you've clicked in it
since it opened, or if you start it with `--autoplay-policy=no-user-gesture-required`. To send the
screen off at night, press **Sleep**.

## Back up and restore

On `/settings`, under **Back up**, click **Download a backup** for one file with your feeds, pages,
screens, name, icon and server addresses. It leaves out passwords, tokens, API keys, the diary's
calendar addresses, sign-in and HTTPS. A feed whose address holds a private key keeps it, so look
after the file.

To restore, choose the file and click **Restore**. That replaces the feeds and settings, then lists
the tokens to enter again. A token saved on this server stays only if the backup has the same
address for it.

## Sign in to the settings

Sign-in is off until you set a password. On `/settings`, under **Sign-in**, enter a password of at
least 8 characters twice and click **Turn sign-in on**. From then on, `/settings` asks for the
password, and a browser stays signed in for 30 days. The pages and the remote stay open to
everyone.

Signed in, you can change the password, which signs out every other browser, or turn sign-in off.
The **Newsflash** section also shows the newsflash token.

If you forget the password, turn sign-in off on the server, then set a new one:

```bash
docker exec stevefax stevefax reset-password
```

## Turn on HTTPS

HTTPS encrypts the sign-in password and the tokens on your network, and lets Edge and Chrome float
the pop-out remote. On `/settings`, under **HTTPS**, pick one of these and click **Save**:

| Choice | What you do |
|---|---|
| **Your own certificate** | Put the certificate (with its chain) and its key in the `tls` folder in stevefax's data folder (on Unraid, `/mnt/user/appdata/stevefax/tls`), such as Let's Encrypt's `fullchain.pem` and `privkey.pem`, and enter their file names |
| **A self-signed certificate** | List the names and addresses you open stevefax at, such as `stevefax.local 192.168.1.20`. stevefax makes a certificate valid for 825 days. Download it from the link on the settings page and add it to each phone, computer and kiosk as trusted, or each browser shows a warning |
| **Behind a reverse proxy** | Point a proxy that does HTTPS, such as Nginx Proxy Manager, Caddy, Traefik or `tailscale serve`, at stevefax. stevefax stays on plain HTTP and trusts the proxy's `X-Forwarded` headers, so keep its port closed to everything but the proxy |

Then click **Restart now**. HTTPS uses the same port as before, so open stevefax at
`https://<address>:8750`, and change the address on kiosk screens and in Home Assistant's
`rest_command` (add `verify_ssl: false` for a self-signed certificate).

If a certificate won't load, stevefax starts on plain HTTP and shows why on the settings page. If
you're locked out, turn HTTPS off on the server and restart the container:

```bash
docker exec stevefax stevefax https-off
```

## Security

> [!CAUTION]
> Don't open stevefax to the internet: no port forward, no public reverse proxy.

| What | Protected by |
|---|---|
| Pages and remote | Nothing. Anyone who can open stevefax can use them |
| `/settings` | A password, once you turn sign-in on. Until then, nothing |
| Sign-in | A scrypt hash of the password, a signed cookie that lasts 30 days, and a pause after 5 wrong passwords in a minute |
| `POST /api/flash` | A bearer token. `/settings` shows it only to a signed-in browser |
| Keys, tokens, passwords and calendar addresses for other services | Kept in `settings.json` on the server. The settings page never shows them. If you change a server's address, you enter its token again, so nobody can point stevefax at another machine to collect it |
| Connections | Plain HTTP until you [turn on HTTPS](#turn-on-https). Over plain HTTP, the password and tokens cross your network unencrypted |

Make the Home Assistant token on a user who isn't an administrator, so a leaked token can only
read states. The settings page repeats this warning at the top.

## Roadmap

```mermaid
flowchart TB
  subgraph done [Shipped]
    direction LR
    v1["0.1 RSS pages"] --> v2["0.2 Weather, TV, music, CRT"] --> v3["0.3 Fastext Quiz"]
    v3 --> v4["0.4 Home Assistant, newsflash, kiosk"] --> v5["0.5 Music styles"]
    v5 --> v6["0.6 Plex Now Playing"] --> v7["0.7 to 0.8 Screens"]
    v7 --> v9["0.9 to 0.10 Pop-out remote, settings"] --> v11["0.11 Power key, Steve, safer settings"]
    v11 --> v12["0.12 Pop-out window, AGPL-3.0 licence"] --> v13["0.13 An on/off switch for every page"]
    v13 --> v14["0.14 Sign-in, Jellyfin, your own name and icon"] --> v15["0.15 HTTPS, horoscopes, pop charts"]
    v15 --> v16["0.16 Games, recipes, broadband, ad blocking"] --> v17["0.17 Diary, jokes, home server, backup, Hold and Reveal"]
    v17 --> v18["0.18 Out-of-date notice"]
  end
```

Version 0.18 added the out-of-date notice, and nothing else is waiting. To suggest a page, open an
[issue](https://github.com/seeburginrun/stevefax/issues).

## Release

Push a version tag (such as `v0.1.0`) and GitHub Actions builds the image
`ghcr.io/seeburginrun/stevefax`. Then change the version under `<Branch>` in `deploy/stevefax.xml`, and copy
that file to [unraid-templates](https://github.com/seeburginrun/unraid-templates).

## Licence

stevefax is free software under the [GNU Affero General Public License 3.0](LICENSE) or any later
version. You can use, change and share it, including your changes, as long as you share them under
the same licence. That includes running a changed copy as a website for other people: they must be
able to get its source code.

## Credits

Ben Harris made the screen font, [Bedstead](https://bjh21.me.uk/bedstead/), and released it into
the public domain (CC0).

Quiz questions come from [Open Trivia DB](https://opentdb.com/) under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). If stevefax can't reach it, it
uses a few questions of its own.

The On This Day page shows text from
[Wikipedia](https://en.wikipedia.org/wiki/Wikipedia:On_this_day/Today) under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

The page 850 screenshot shows the poster of [Big Buck Bunny](https://peach.blender.org/)
(c) copyright Blender Foundation, under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
