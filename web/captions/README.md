# Web caption relay (Bluehost / any PHP host)

Streams the **finalized translation** to a public web page so people can read it
on their phones from anywhere — not just the in-room projector. Text only,
~1 second behind the spoken word, and live only while a service is running.

```
operator app (browser)
   → POST /publish            (local Flask server, holds the secret token)
      → POST publish.php       (this folder, on your web host)
         → captions.json       (tiny rolling store)
   viewers' phones  ← poll feed.php ← index.html   (this folder)
```

The operator app never goes on the public internet; your web host only ever
sees finalized caption text. The publish token stays server-side.

## Files

| File | Role |
|------|------|
| `index.html` | The public viewer page people open on their phones. |
| `publish.php` | Receives one caption from the operator (token-protected); archives a service on Clear. |
| `feed.php` | Serves the current captions to viewers (public read, ~1s poll). |
| `clip.php` | Receives one sentence's spoken mp3 (token-protected); optional audio. |
| `ask.php` | A phone says which language it reads, or asks for one (public); optional requests. |
| `ask-store.php` | The store `ask.php` and `publish.php` share (functions only). |
| `archive.php` | Key-gated index of past services. |
| `session.php` | Key-gated replay of one past service (and the only reader of archived files). |
| `config.sample.php` | Template — copy to `config.php` and set the tokens. |
| `.htaccess` | Blocks direct download of `config.php` and the JSON store. |
| `captions.json` | Auto-created rolling store (do not upload; not committed). |
| `asks.json` | Auto-created; what the service offers and what the phones read (requests). |
| `clips/` | Auto-created; the live service's spoken clips (public, like captions). |
| `archive/` | Auto-created; past services, each in a `YYYY-MM-DD_HHMM/` folder (served only via `session.php`). |

## Setup (once)

1. **Upload this folder** to your web root, e.g. `public_html/captions/`, so it is
   reachable at `https://yourchurch.org/captions/`. Upload however you like (SFTP,
   cPanel, `scp`) — or, with SSH key access, run `python scripts/deploy_captions.py`
   from the project (configured by `CT_DEPLOY_*` in `.env`; it uploads only the code
   and never overwrites your `config.php` or the live data). See the main README's
   "On the web" section.
2. **Create `config.php`** next to the others (copy `config.sample.php`) and set a
   long random token:
   ```php
   const PUBLISH_TOKEN = 'a-long-random-string-you-generate';
   ```
   Generate one with: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
3. **Point the operator app at it** — in the app's `.env`:
   ```
   CT_PUBLISH_URL=https://yourchurch.org/captions/publish.php
   CT_PUBLISH_TOKEN=<the same token as in config.php>
   ```
   Restart the app. **Settings › Online** then has a table with **Text** and **Speech**
   for each language (only when these are set). Turn Text on to stream that
   language; the choice is remembered.
4. **Set the page heading** (optional) — `SITE_TITLE` in `config.php`, your
   church's name, say. (Editing `CHURCH_NAME` in `index.html` still works, but a
   redeploy would undo it; `config.php` is never overwritten.)
5. Make sure the folder is writable by PHP so `captions.json` — and, if you use
   audio/archive, the `clips/` and `archive/` subfolders — can be created
   (typically automatic on cPanel/Bluehost, where PHP runs as your user).

## Using it

- Turn on a language's **Text** (Settings › Online) before or during a service. Each finalized
  caption — and any hand-edit — appears on the viewer within ~1 second.
- **Clear** in the app wipes the viewer wall too (and rolls the finished service
  into the archive — see below).
- Share `https://yourchurch.org/captions/` (a QR code in the bulletin works well).

The page is dark or light as the phone is set; the button in its heading turns it over, and
the reader's choice is kept on their phone.

Held sideways, a phone shows the captions the way the projector does: one large paragraph,
six lines filling the screen, the newest words at the bottom. The languages, the light/dark
button and **Listen** share one slim row above (on a short phone the globe alone stands for
**More languages**). A tablet keeps the upright page. The screen stays on while captions are
arriving, where the phone's browser allows it.

## Several languages (optional)

When the website carries more than one language (those with **Text** on in
Settings › Online), every phone shows one language: the one its reader picks, remembered, at
first the phone's own when the website has it. Set them in `config.php`:

```php
const SITE_TITLE  = 'Your Church';
const SITE_LANGS  = 'en,ro,es';   // buttons from the moment the page opens, in this order
const SITE_SPEECH = 'en,es';      // these show Listen from the start
```

- `SITE_LANGS` empty: the page offers the languages the service sends once it sends
  them (with three or more), and otherwise shows every caption, as it always has.
- `SITE_SPEECH` should match the languages with **Speech** on in Settings › Online;
  a language left out still shows Listen once its audio comes.
- While the reader's own language is being spoken, they read the speaker's own words, so they can
  follow the whole service.
- The page's own words (Listen, More languages, the notes) are in the reader's language, in 32
  languages, and in English for the others.
- A link opens the page in one language: `https://yourchurch.org/captions/?lang=es`. Good for a QR
  code on the Spanish leaflet.
- A reader may scroll back; the arrow at the bottom returns to the newest caption.

## Languages on request (optional)

A visitor whose language the service does not have can ask for it from the page. Turn on
**Settings › Online › Languages on request** in Áron (off unless turned on). Then:

- The page shows **More languages** under its language buttons: every language Áron's Model
  can write (Soniox's 60 with *none, fast*; about 150 with a translation model), the phone's
  own languages first, each named in its own language. The phone's own language has a dashed button
  of its own beside the others: one tap asks for it. The menu is there only while Áron is open
  and taking requests, and while the service has room (five languages at most).
- The reader picks one. The page says it has been asked for, and goes on showing what it
  showed. In Áron the request appears under the language tags with the number of phones
  asking, within about five seconds.
- The operator clicks it: the language joins the service with its captions on the website (on no
  projector and no output, until the operator puts it there),
  and its speech where the other languages have **Speech**. Every phone that asked
  turns to it within a few seconds; its captions begin from there. The **×** on the request
  turns it down: the page says the language is not part of this service, and it is not
  offered again until **Clear**.
- **Add them without asking** (under the same switch) is for a service nobody watches: a
  language asked for joins by itself, and leaves again when no phone has read it for ten
  minutes. Each language costs what any language costs (its captions, and its speech), so
  leave this off unless you want that.

How it works: each phone tells `ask.php` every 20 seconds which language it reads or asks
for, under a random name the page makes up and keeps on the phone (no address is kept).
Áron tells `publish.php` every 5 seconds what it offers and gets the counts back; only Áron
can turn a language on. `ask.php` takes only languages the service has or offers and counts
500 phones at most. With requests on, Áron also shows how many phones read each language.

A website with files from before this feature shows no menu, and Áron says so under the
switch: upload this folder again (`config.php` stays as it is).

## Spoken audio (optional)

If the operator app also has **TTS configured** (`ELEVENLABS_API_KEY` or Soniox),
a language's **Speech on phones** switch streams its translated **voice** as well
as the text. Each
finished sentence's mp3 is sent to `clip.php` and stored under
`clips/<epoch>/<id>.mp3`; the viewer page shows a **Listen** button once a service
has audio. Tapping it (the tap is also what lets mobile browsers play sound) hears
the service live, ~a sentence behind the captions. Nothing extra to configure —
the operator app derives the clip endpoint from your `CT_PUBLISH_URL`
automatically. With TTS off, no audio is sent and the page stays text-only.

## Archive (optional)

When the operator presses **Clear** at the end of a service, that service — its
captions and any clips — is rolled into `archive/<YYYY-MM-DD_HHMM>/`
(host-local time) so it can be read back and replayed later. To enable browsing:

1. In `config.php`, set **`ARCHIVE_KEY`** to a long random string **different**
   from `PUBLISH_TOKEN`:
   ```php
   const ARCHIVE_KEY = 'a-different-long-random-string';
   ```
   Generate one with: `php -r "echo bin2hex(random_bytes(16));"`
2. Browse at `https://yourchurch.org/captions/archive.php?k=<ARCHIVE_KEY>`.

The archive is **not publicly listed**: `archive.php`/`session.php` require the
key, and `.htaccess` denies direct access to the stored files (they're served only
through `session.php`). The newest **`KEEP_SESSIONS`** services (default 20) are
kept; older ones are pruned automatically on Clear. A service in several languages is read back one
language at a time, or all together. A service is archived only
when Clear is pressed, so press Clear at the end of each service.

## Notes & security

- `feed.php` is public with no token — captions are meant to be read by the room.
- `ask.php` is public too: it records a language beside a random name, nothing else, and
  turns nothing on.
- `publish.php` requires the token; a request without it is refused (403).
- The relay is best-effort: if the web host is unreachable, the in-room captions
  and projector are unaffected — only the website misses that line.
- Some shared hosts (Bluehost's mod_security) reject the default
  `python-requests` user agent with **HTTP 406**; the app already sends an
  ordinary user agent to avoid this.
- Rotate the token by changing it in **both** `config.php` and `.env`.
