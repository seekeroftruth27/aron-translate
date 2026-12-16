# Áron — live any-language captions

> "He shall speak for you to the people, and he shall be your mouth,"
> Exodus 4:16

Real-time speech translation for a church service. Speech is captured,
transcribed, translated, and shown as **live captions**. The operator picks
**one target language** and Soniox auto-detects whatever language is actually
being spoken (any of its 60), so any speaker gets captioned into that single
chosen target, with optional spoken output.

**Languages** are three lists (`scripts/languages.py`): Soniox *hears* 60 and
translates among them itself (**none, fast**); a translator Model *captions*
the ones it was measured to write — gpt-6-sol 150, gpt-6.1-terra 145, gemini-3.5-flash-lite 126,
claude-haiku-4-5 62, any
Model not yet measured the 29 offered since launch
(`validation/results/2026-10-25-caption-languages/`, full table in
[docs/languages.md](docs/languages.md)); and each voice *speaks*
its own list (Soniox 63, ElevenLabs v3/v4 85, v2 29). A language Soniox does
not hear is captioned by the Model and never the one spoken: it joins the others
(Swap passes it by), and with one or two languages the Decision Router is off. One the
voice cannot say is captioned and not spoken. The language menu marks the first with an
asterisk ("Target not supported by Soniox translation: use a more capable
Model") and the second with "no voice".

Everything runs in the **cloud** — there are no local models to install and no
special hardware. You need Python and a couple of API keys.

```
speech ───────────► Soniox stream ─► [STT] ──► text ─► [translate] ─► captions
         (browser)                     Soniox         Claude              (chosen target)
                                        (cloud, any                        (+ TTS: ElevenLabs
                                         source language)                   or Soniox)
```

Source language is auto-detected per segment (or pinned as a hint, for a bit
more accuracy when only one language will be spoken); the target is fixed for
the whole session via the **Translate into** picker. The two caption panels
have fixed roles — left is always **Original** (whatever's heard, in whatever
language), right is always **Translation** (in the chosen target) — so a
listener just watches the Translation column regardless of who's speaking or
in what language.

## Up to five languages: a tag each

Each language of the service is a **tag** beside the transcript (EN, RO, ES…), up to five. The
**+** under the tags adds one; **Remove** in its settings takes it away. For more than five,
caption the rest on a second computer. Everything is one page in one browser tab, listening to one
microphone: the languages share what is heard, the translator, Soniox, the pace, the wall, the
voice in the room and the Gates (all in Settings), and each language has its own column and its
own outputs.

- **The tag picked** shows its language's column beside the Original. A row spoken in that
  language has nothing for it: its cell rests, and while that language is being spoken its
  column says so. The tag of the language being spoken says *source*; the one the room's voice is
  saying says *voice*. **Swap** in the ribbon names the language being spoken (and turns Auto
  off); **Auto** follows the speaker. Where Soniox writes the captions (none, none fast, the
  Decision Router) each caption goes by the language its words were in: the source follows the
  speaker by itself there, and Swap and Auto rest.
- **Each language's header** opens its own **Projector** (`/projector?lang=es`, that language
  alone) and turns its **Website** captions and its **Speech on phones** on and off. Its
  **settings** have the projector's address to copy (for another computer, or a browser source in
  OBS or ProPresenter), the same two switches, and Remove. A language added starts with its
  website off: turn on what it needs.
- **Speech on phones** for a language comes from the room's voice when it is saying that
  language, and is otherwise spoken for the phones alone, each caption whole (it costs voice
  characters, one clip per caption). It needs a voice (an ElevenLabs or Soniox key) and the
  website.
- **One language**: everything spoken is translated into it. **Two**: a bilingual service, each
  side translated into the other. **Three to five**: whatever is spoken in one goes into all the
  others at once.

With three or more, the Model menu and the Decision Router choose as with two:

- **A Model** gives each language a translator lane of its own, with its own context, so a slow
  one holds up none of the others. Three languages cost twice the translator calls of two, and
  five cost four times as many.
- **none, fast** has no model to pay for. Each language gets a Soniox stream of its own,
  translating into it (a Soniox stream translates into one language), and what it says is the
  caption. Soniox costs once for each language and once for the original: four streams for RO,
  EN, UK, about $0.70 an hour at list prices. The same 80 seconds of a service cost more than
  three times as much with gpt-6.1-terra on the fast tier, with or without the Router
  (2026-12-15). Only languages Soniox writes can be ticked under it.
- **The Decision Router** uses the same streams and sends doubtful captions to the Model, in
  their language; it checks each language's lines. A language Soniox does not write keeps its
  translator lane.
- Under **none, fast** and the Router, a caption sits beside the row its last word was said in.
  Each stream cuts its own segments, so two can share a row. The **Pace** is greyed out, as with one
  or two languages: Soniox's segments set the captions. With a language Soniox does not write it
  is used for that one alone.
- **The main projector, the room's voice, ProPresenter and YouTube** follow the order of the
  tags: the second language, or the first while the second is being spoken. So with RO, EN, ES
  (Romanian first), Romanian spoken is voiced in English, and English spoken in Romanian.
- **The main wall** (the Project button) stacks the languages being captioned in bands, the
  second tag's at the bottom, two lines each. **Settings › 3 Wall › Bands** sets how many: all,
  or the first one to three. `/projector?band=2` shows other bands, and each language's own
  projector (its tag's settings) shows that language alone.
- **Phones** (On the web) show one language, the reader's, with a button for each: the phone's
  own when the service has it, otherwise the first one, and a pick is remembered. The website's
  `config.php` can list the languages and those with Listen, so the buttons are there before the
  service starts (`web/captions/README.md`, *Several languages*).

**Any of this may change in the middle of a service,** and of a sentence: a language added or taken
away, the Model, the Decision Router, the recognizer, the input, another window taking over.
Whoever makes a language's captions next goes on from the last word captioned. Changing the
languages may make one sentence of the Original, or of the room's voice, come again for the new
one. When another window takes the service over, what was said in the last two seconds or so is
dropped.

## Models in the pipeline

| Stage | Service | Notes |
|---|---|---|
| Speech-to-text | **Soniox** (realtime) | Multilingual — auto-detects any of 60+ languages, or pin a source-language hint for slightly better accuracy. Streams continuously and does its own phrase endpointing (the low-latency default); if the streaming socket fails it reconnects until it is back. Returns punctuation. Needs `SONIOX_API_KEY`. |
| Translation | **`claude-haiku-4-5`** (default) / **`claude-sonnet-5-5`**, and optional **OpenAI**, **xAI**, **Google Gemini** models — every model is named in the app exactly as its API spells it | Selectable per request from the UI's **Model** dropdown: Haiku for speed, Sonnet 5.5 for stronger contextual inference (homophones, word-boundary mistakes, proper-name recovery, who an ambiguous "sunt"/"am" refers to) at higher cost, with its thinking turned off (`"between_tools"`; it rejects `"disabled"`) — at adaptive `low` it scored no better, was no faster, and now and then reasoned into the caption itself (`validation/results/2026-10-19-sonnet-no-thinking/`). Three more backends join behind the **same system prompt and caption-safety hardening**, each shown only when its key is set (a saved pick with no key bounces back to the Claude default): **OpenAI** `gpt-6-luna` (`OPENAI_API_KEY`), **xAI** `grok-4.20-non-reasoning` and `grok-4.3` with its reasoning pinned off (`XAI_API_KEY`), and **Google Gemini** — `gemini-3.5-flash-lite` (default; ~0.54 s to first word, the tighter latency tail a congregation notices) or `gemini-3.8-flash` (slower but better at rebuilding the hyphens Romanian STT drops, e.g. `va dat`→`v-a dat`), both pinned to their lowest reasoning level (`GEMINI_API_KEY`; optional prompt caching via `CT_GEMINI_CACHE`). One Church/Scripture-aware system prompt works for any target language; each segment carries a `→Language:` tag (e.g. `→Spanish:`) and a rolling window of recent segments — kept per target language — as context. Claude needs `ANTHROPIC_API_KEY` (billed per-token, separate from a Claude.ai Pro subscription); every LLM key is optional — with none, the app captions with **none, fast**. One picker entry calls no model at all: **`none, fast`** makes Soniox's own live translation the caption (see *Soniox's own translation* below). |
| Text-to-speech | **ElevenLabs** or **Soniox** | Optional (the **Speak** button), and interchangeable — the **Speech** dropdown switches backend and model live, and only backends with a key behind them are offered. Both return 24 kHz PCM directly and speak whichever target language is active, so neither needs per-language voice mapping.<br>**ElevenLabs** — one multilingual voice (`CT_EL_VOICE`) speaks whatever language the text is in; the picker's **Default** is the voice used last, then that one, then the first on the account, and a voice the account does not have is skipped rather than left silent. Bills **per character** ($0.04–0.08/1k). The **Speech** menu offers **ElevenLabs v4** and **ElevenLabs v4 Turbo** (the default, and faster) beside **Soniox v2**; the older ElevenLabs models are no longer offered. Stability is `CT_EL_STABILITY` (default 0.65); v4 takes no other knob. **Expression** (`CT_EL_EXPRESSION=1`, off by default; v3 and v4 models) lets the translator lead a reply with a delivery tag for the voice (`[gently]`, `[solemnly]`, `[joyfully]`…), taken off before the caption is shown. Each clip carries a **running context** — the text and request ids of the clips the voice said just before — so a caption cut mid-sentence is read as the continuation it is, not as a fresh opening (all but v3, which refuses it; ~10 ms of first byte). With v4 or v4 Turbo the voice reads **clauses** by default (`CT_EL_VOICE_MODE=clauses`, `scripts/voice_clauses.py`): captions are cut for reading, the voice for speaking, so each clip ends at a full stop (at a comma only once the clip is due and no full stop has come), is stitched to the three before it, and is played a steady `CT_VOICE_DELAY_S` (12 s) behind the preacher; with **Expression tags** on (Settings › Voice, off by default) a model of its own styles each clip for the speech model, a tag where a sentence begins, a word or two in capitals, a pause, without changing a word (`scripts/voice_director.py`: Claude Haiku 5.5, or Luna without an Anthropic key). `CT_EL_VOICE_MODE=stream` is the earlier **Stream**: every caption goes into one open connection (ElevenLabs' Text to Dialogue WebSocket) and the whole service is read as one continuous speech instead of a clip per caption, at about 0.3 s more delay (`scripts/voice_stream.py`). While the voice runs behind, sentences are held for the next caption so it reads them with what follows in hand. Stability does not apply there. Supports **soundcheck voice capture**, and is the only backend that can remix the speaker's native accent out of the clone — see below.<br>**Soniox** — reuses `SONIOX_API_KEY` from speech-to-text, so if STT works, spoken output needs nothing further; 70 built-in voices, 63 languages. Bills **per generated hour** (~$0.70/hr, roughly 4–8× cheaper at normal speaking rates, and insensitive to how verbose a translation runs). Knob: speed; "Tighten pauses" (`reduce_silence`, ~8–15% shorter audio, which also trims drift) is on by default (`CT_SX_TIGHTEN=0` turns it off). Unlike ElevenLabs it does not infer language from the text, so the app sends the active target language with each request. It reads **clauses** too (`CT_SX_VOICE_MODE=clauses`, the default): the same cut rule, delay and Expression tags as ElevenLabs, without stitching (Soniox takes no context). Also supports **soundcheck voice capture**, though its clones keep the speaker's accent — see below. |

## Architecture

Áron is one server process and the browser pages it serves, on one computer. **The server**
holds the service's state, makes every decision and feeds every output. **The operator page**
shows that state, sends commands, captures the microphone, plays the voice and runs the audio
detectors. **Other views**, such as the projector, only show. The design is
[V3-DESIGN.md](V3-DESIGN.md), the reasons for it [docs/v3-notes.md](docs/v3-notes.md).

```
 operator page                                      projector, other views
 screen · buttons · mic · voice player · detectors          (read only)
    │ audio          │ commands,   ▲ events                     ▲ events
    │                │ readings    │                            │
════╪════════════════╪═════════════╪════════════════════════════╪═══ server
    ▼                ▼             │                            │
/stt-stream         /ws ───────────┴────────────────────────────┘
    │                │                       ▲
    ▼                ▼                       │
 Soniox ─► input queue ─► ENGINE ─ events ─► HUB ─► outputs: wall · web text ·
               │            │  ▲                    web audio · ProPresenter ·
               ▼    effects ▼  │ answers            YouTube · session record
            journal        workers: translators · Router · TTS · ears · Attendant
```

- **The engine** (`aron/engine.py`) is one thread with one input queue. Soniox's words, the
  page's commands and detector readings, and the workers' answers all pass through it, one
  at a time. Its decisions do no I/O and read no clock of their own: cutting, the Router flow,
  quotation marks, seams, direction and the translator pump (`aron/pipeline/`), and the Mic
  and its Gates (`aron/mic.py`). So any service can be replayed exactly from its journal.
- **The channel** (`/ws`, `aron/channel.py`) is one socket a page. The server numbers every
  change, and a page that reconnects catches up from where it was. The page sends small,
  named commands; each is acknowledged.
- **Each output** (`aron/outputs/`: the wall, the website's text and clips, ProPresenter,
  YouTube) has its own queue, worker and health, so a slow one delays no other. The projector
  reads the wall from a socket of its own.
- **The voice**: the server cuts the translation into clips (`scripts/voice_clauses.py`),
  their audio comes down the page's socket, and the page's player paces them in the room
  (`app/static/operator/player.js`).
- **The session record, its journal and the settings** are kept by the server, beside the
  recordings (`aron/record.py`, `aron/journal.py`, `aron/settings.py`). A settings change
  shows in every window at once.
- **Only this computer commands.** Áron answers the computer it runs on; with `CT_LAN=1` other
  computers may show the projector page and its captions, nothing else (`aron/guard.py`).
- `app/server.py` starts it all and holds the routes. `app/index.html` with
  `app/static/operator/` is the operator page, as ES modules with no build step;
  `app/projector.html` with `app/static/projector/` is the projector.
- `Start Church Translate.bat` — one-click Windows launcher: builds a small Python env on
  first run, prompts for the API keys, and opens the browser.

Because the server holds the service, reloading the operator page is safe: what was on its
way still reaches the wall, and a page that opens while the server is listening takes the
service up again. The page is still the microphone, so nothing is heard while no page is open.

## Design principles

The design's rules ([V3-DESIGN.md](V3-DESIGN.md) §2), in short: one model, on the server;
views read, and no view delivers to another; controllers send intent; one ordered channel a
client; one writer, the engine thread; decisions are functions of their inputs and the time;
every service can be replayed; outputs are independent, and their queues are visible;
sensors report and the model decides; presentation timing belongs to the view; a bad input is
dropped and logged, and the engine goes on; only this computer commands. And, from v2:

**Translation quality outranks latency.** This is a *captioning* system, not a
chat box — a faithful, whole-sentence translation a beat late beats a fast but
fractured one. Wherever the two trade off, the pipeline waits for the better
result, and the latency cost is made explicit (a knob, a default, a comment)
rather than silently spent:

- The **sentence assembler** (`aron/pipeline/cut.py`, the `Cutter`) decides where Soniox's
  running transcript is cut into packets for the translator. It prefers a whole
  sentence; failing that, a clause mark the speaker actually paused after; and a
  run-on that Soniox never punctuates is cut anyway at a word count. The **Pace**
  bar is the operator's lever on this trade, and as of v2.11.0 **it is the
  parser**: a small classifier scores every word gap, and each Pace stop is the
  word range it cuts within — **Pronto** (~3–7 words a piece), **Moderato**
  (7–10, the default), **Lento** (10–14), plus a far-left **Soniox** stop that
  cuts on Soniox's punctuation alone for a speaker it punctuates well. Each stop
  also sets Soniox's own endpoint silence. (The old experimental Cut rule menu
  is gone — the classifier cut is now the only rule; without its weights the
  assembler falls back to the punctuation rule. The removed candidates remain
  replayable in the lab harness.) What each number measures, and how it was set:
  `validation/PARAMETERS.md`. The translator is told packets arrive mid-thought
  and stitches them (a caption that starts lower-case also drops the previous
  caption's full stop).
- Captions always keep the **full** translation; only the optional spoken-audio
  channel ever speeds up or skips ahead, and only when it falls behind the speaker.

**Stages only talk forwards.** STT hands sentences to the translator; the
translator hands text to the caption, the projector and TTS; TTS hands audio to
the player. No stage reads a later stage's state to decide what to do — the
translator never knows how far behind the voice is, and playback lag is handled
entirely on the audio side. Every bug that snowballed came from a backward edge
(a lag signal steering the model, a queue growing while a call was out), so when
a feature needs one, find another way.

When adding a feature, prefer the option that yields the better caption.

**Wet ink (experimental).** The lab behind the two-day Stream-mode campaign
(`validation/results/2026-09-16-stream-lab/`, `2026-09-17-stream-dispatch/`)
found the shipped path's latency is mostly the recognizer finalizing words ~5 s
after first hearing them, while its tentative words are 97 % already right at
half a second. Stream mode — the model segmenting the raw tail into phrase-sized
captions — was built, measured and removed: the seams and the churn were not
worth the machinery. What stayed is **wet ink**, now always on with Soniox streaming: the
assembler cuts from the tentative words too and settles the finals against what
it sent (`validation/results/2026-09-18-wet-ink/`), so the same whole sentences
leave ~4 s sooner. Measured on a 40-minute sermon at
Pronto (`validation/results/2026-09-24-soniox-tradeoff/`): a word reaches the
translator a median 1.6 s after it is spoken (p90 3.4 s), and the caption lands
~0.6 s later with Haiku. (The **Live draft** — Soniox's own translation shown
grey on the wall, then replaced by the model's — was removed on 2026-10-01:
the wall rewording itself under the reader was too messy on a projector, and
with wet ink it bought no speed.)

**Soniox's own translation (no model).** The top entry of the Model picker,
**none, fast**, skips the LLM and captions Soniox's live translation directly.
A slower form, **none**, left the menu on 2026-09-24 (a saved pick of it opens as
**none, fast**); it stays in the table as the measurement it was:

| Model entry | What the wall shows | Spoken → shown (median / p90) |
|---|---|---|
| **none, fast** | Soniox's *final* translation, one segment (~6 words) at a time, the moment it lands; nothing on the wall ever changes | 1.3 / 2.3 s |
| **none** *(removed from the menu; `replay-native` only)* | Soniox's translation a sentence at a time, its tentative words shown grey until they firm up | 4.4 / 7.9 s |
| *(for comparison)* Pronto + Haiku | the model's caption | ~2.2 / ~4.2 s |

The trade is quality: on a spoken battery of Romanian figurative speech Soniox
got 2 of 21 idioms right against Haiku's 16 ("a da ortul popii" came out as
"kill the priest"); on plain preaching it is close to Haiku. With **Speak** on, **none, fast**
captions are spoken too (through `/speak-stream`, the same voice and timeline). Soniox's `context` (fixed translations for listed phrases)
only fixes idioms given verbatim, so the app does not send it. Details:
`validation/results/2026-09-24-soniox-tradeoff/`.

## Catching mis-hears — the Decision Router and extra ears (optional)

Two accuracy features sit around the translator, both off the hot path, both
aimed at the same failure: Soniox mishearing a word in a way that changes the
meaning. Neither slows the normal pipeline — it never waits on them.

**The Decision Router.** With it on (Settings › Translate, under the **Model**
menu), one translator (whichever the **Model** menu names)
does the captioning, and a fast check reads each finished segment and only
*sends on* the doubtful ones — a likely mis-hearing, a shaky translation, or a
cuss word — for a closer look, keeping Soniox's own reading for the rest. Each
caption carries a small **router chip** and a who-translated label so the
operator can see what happened, and the check's own latency shows in its light's
tooltip and the Diagnostics waterfall. Soniox's own segments set the captions
while it is on, so Pace is not used. The offensive-words check is narrowed to actual
swearing — Bible and preaching language passes (on a whole sermon it sent on
~16% of segments, down from ~24% when it flagged anything sensitive). The whole
check runs under one deadline (`CT_ROUTER_TIMEOUT_MS`, default 1200 ms); past
it, Soniox's text stands. `CT_ROUTER_MODEL` can pin the checker to a model other
than the caption's.

**Extra ears.** Alongside Soniox, up to three more realtime recognizers can hear
the same audio — ElevenLabs, OpenAI, and Gemini Live — not to caption, but as
*witnesses*. When the Decision Router sends a segment on as a likely mis-hearing, each
ear's reading of those same words goes to the translator as a clue to what was
actually said. Such a segment waits briefly for the ears to catch up — until
each has the segment's last word *and a word past it*, at most `CT_EAR_WAIT_MS`
after the seal (default 700 ms; set in `.env`). Only the Decision Router's sent-on mis-hearings wait; everything else takes the
ears as they stand. On a whole 82-minute sermon with 27 meaning-changing
Soniox mis-hears, the translator got 20 right with no ears and 26 with all three
at +0.7 s, with no harm on the control segments; Gemini Live is the single
strongest ear and the least noisy. Each ear's reading appears under its row on
the page once final (the ear has reached the row's last word) — nothing streams
mid-word. `CT_EARS=0` hides and disables the lot.

Turning these on, and the model/confidence-hint choices that go with them, are
covered step by step — with the measured trade-offs — in
**[`docs/accuracy-tuning.md`](docs/accuracy-tuning.md)**.

## What it costs

The **≈ $** at the end of the lights is this server run's estimated spend across
every API, at the list prices in `config/prices.json` (hover for the
breakdown). Token counts are the providers' own; audio and characters are what
was sent. Rough hourly costs: Soniox speech-to-text $0.12, Soniox voice $0.70,
a cached `gpt-6-sol` (fast) caption ~$0.002, ears $0.39–1.02 each. Prompt
caching is on for every translator (the translator's hollow second light shows
it per caption).

## Run it

You need Python 3.9+ and a **Soniox** key, which alone covers speech-to-text,
translation (Soniox's own, the **none, fast** model) and spoken output. Add an
LLM key (Anthropic, OpenAI, Google or xAI) for better translation, and an
OpenAI key for the Decision Router. Start here if you are new: [`QUICKSTART.pdf`](QUICKSTART.pdf).

**Windows (one click).** Double-click **`Start Church Translate.bat`**. The first
run builds a tiny native-Windows Python env, asks for your API keys (saved to
`.env`), and opens the browser. Later launches start instantly.

**Linux (download).** Get `church-translate-linux-x86_64.tar.gz` (most PCs) or
`church-translate-linux-arm64.tar.gz` (Raspberry Pi 4/5 and other 64-bit ARM)
from the [latest release](https://github.com/seekeroftruth27/aron-translate/releases/latest),
then:

```bash
tar -xzf church-translate-linux-x86_64.tar.gz
./church-translate
```

The first run asks for your Soniox key in the terminal and saves it in a `.env`
beside the program; it then opens the browser. It needs glibc 2.35 or newer
(Ubuntu 22.04+, Debian 12+, Raspberry Pi OS Bookworm+, Fedora 36+). To check a
download, `sha256sum -c SHA256SUMS --ignore-missing` against the release's
`SHA256SUMS`.

**Linux / macOS (from source).** You need Python 3.9+ with `venv` (on
Debian/Ubuntu/Raspberry Pi OS: `sudo apt install python3-venv`). Copy
`.env.example` to `.env` and fill in your keys (leave a line blank for its
default), then:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python app/server.py
```

The same three lines work on Windows from source, with
`.venv\Scripts\activate` in place of `. .venv/bin/activate`. Set `CT_PORT` in
`.env` to serve on a port other than 5000.

Then open **http://localhost:5000**, pick a target language, click **Start**,
and talk. First-time setup and operator tuning: **[QUICKSTART.md](QUICKSTART.md)**.

**The health light.** Beside the name, one light appears when anything is wrong anywhere in the
pipe (`aron/health.py`): the input gone silent, Soniox's stream lost, the voice or the translator
failing, an output not getting captions through, the recording full, nothing captioned for 20
minutes, another Áron open. Each part says what it sees and the page adds what only it can (the
link to the server, the microphone, playing the voice); a click lists them with what to do.

**One Áron at a time.** Two copies would both hear, speak and caption (`aron/instances.py`). Only
the page whose audio the server is using plays the voice; another page on the same service
watches, and pressing Start there asks first and takes the service over (the first page stands
down). Starting the program again while it runs opens the running one instead of a second server
on the next port. Servers on one computer see each other through a small file each in the temp
folder, and with `CT_LAN=1` across the network by a UDP broadcast (`CT_BEACON_PORT`, 5099): two
listening at once is red on the light. `CT_INSTANCES=0` turns the looking off.

**A session left running stops by itself** after three hours with nothing captioned (a word that
makes no caption does not count), after twenty minutes of an input dead flat, or when Soniox ends
its stream at its five-hour limit with nothing captioned for an hour.

## Speaking in the speaker's own voice (optional)

**Capture voice** records a 30-second reference take and speaks the translation
in that voice — including in languages the speaker doesn't know. A voice
captured in English will speak Romanian, Spanish or Korean at the same latency
as a built-in voice. Available on either speech backend, but they do not offer
the same thing:

| | Soniox | ElevenLabs |
|---|---|---|
| Clone | The speaker exactly as captured | The speaker exactly as captured |
| Accent | Carried into every language, always | Optional **Neutral accent** pass remixes it towards native pronunciation in the target language |
| Ready in | ~3 seconds | ~4 seconds, or ~40 seconds with the accent pass |
| Ceiling | 20 captured voices per **organisation** | By ElevenLabs plan |

**The accent problem, and the one lever for it.** A clone reproduces the
speaker's accent along with their timbre, so a Romanian speaker cloned and then
asked to speak English sounds like a Romanian speaking English — faithful to the
person, but not what a service translating *into* English wants. Soniox has no
lever for this; its clone is whatever it captured. ElevenLabs does: tick
**Neutral accent** and the capture is cloned, then remixed towards native
pronunciation in the current target language, and the remix is kept in place of
the raw clone. **Strength** (light / medium / strong) is how far the remix may
travel from the recording — both ends are failure modes, since light leaves the
accent in and strong can stop sounding like the speaker at all. It is not
deterministic: if a take lands wrong, recapture and try the next step up. If the
accent pass fails, the plain clone is kept rather than the take being thrown
away, and the app says so.

The remix is conditioned on a short demo script as well as the description, and
that script is **written in the target language first**, through the translator
the app already runs. ElevenLabs will generate one for you, but measured against
the live API it writes it in English even when asked for a native Spanish
voice — which teaches the remix to speak English with a Spanish accent, the
exact thing being removed. If the translator is unreachable the app falls back
to ElevenLabs' own script and logs that it did; the accent pass gets weaker,
the capture still works.

Do it at **soundcheck**, not mid-service:

- A capture reproduces pace, accent and breathing, not just tone. It wants one
  clean take of one speaker — quiet room, no music, no congregation. Read a
  paragraph at normal preaching pace; 20–30 seconds is plenty (2 minutes is
  Soniox's hard ceiling). Use **Test** to hear a line in the target language
  before committing, and recapture if it isn't right.
- **Ask the speaker first.** This is a different thing from captioning them: it
  makes their voice say words they did not say, in a language they may not
  speak, and a mistranslation will sound like they personally said it. Their
  call, not the operator's — and worth deciding whether the congregation is
  told.
- Both backends cap how many captures you may hold — Soniox at **20 per
  organisation**, ElevenLabs by plan — so delete captures you no longer need
  (the **Delete** button next to the voice picker). Takes that are too short or
  near-silent are refused before upload so they don't consume a slot.

## The session record (for looking back after a service)

From the first **Start Listening**, the page keeps a record of the session and
the local server writes it to `recordings/session-<date>_<time>/` every few
seconds, so a crash or a closed window loses at most the last few seconds.
The folder holds two files: `session.json` (the data) and `session.html`, a
page that opens from disk and shows:

- **Setup**: every setting as it stood when listening started (languages, Pace,
  cut rule, Decision Router, extra ears, Wait for ears, translator, wall, voice, …),
  and the model ids in use (Soniox STT, each extra ear's model, the Decision
  Router's model, translator default and hearing fallback, pins, median latency, usage,
  estimated spend).
- **Changes**: every setting changed after that, with the time and the old and
  new value; listening started/stopped, service mode switches, and Clear.
- **Transcript**: every row (Clear empties the screen, not the record), with
  the time it was sealed, the source language, what each extra ear heard
  (tagged *sent* where the translator was given that reading), the caption,
  and its tags: who translated it (Soniox or the model id), why the Decision Router
  sent it on (translation / misheard / sensitive) with its scores and check time,
  Soniox's own English when a model replaced it, the voice tag the translator
  added, a hand edit (time and the text before), errors, and the timings:
  spoken → shown, sealed → shown, translator time. Filters show only the
  Decision Router's rows, the model's rows, rows with an ear's reading, edits or
  errors, and the settings changes appear in line at their time.
- **Event log**: the Diagnostics log for the whole session, with the server's
  own warnings in among it: a reply that copied the Decision Router's clue
  (Soniox's English, sent with a doubted segment) had the clue cut out before
  anything showed or spoke it.

**Download › Session record** (or `H`) downloads the same `session.html`. A speech recording's
save and its `.zip` carry both files too. `CT_SESSION_SAVE=0` stops the
writing to disk; the download still works.

## Keeping the service (audio + timed transcript)

Every clip the app speaks is kept as it is generated, so the whole service can
be saved off afterwards. **Download › Spoken audio** (or `A`) downloads one `.zip`:

| file | what it is |
| --- | --- |
| `audio.mp3` | the spoken translation, whole service, one file |
| `captions.srt` / `.vtt` | the same words as subtitles, timed to that mp3 |
| `segments.json` | every clip: its text, the source line it came from, where it sits in the mp3 (seconds *and* byte offset), and the wall-clock time it was spoken |
| `transcript.html` | source beside translation, with both clocks |
| `session.json` / `.html` | the session record (above): settings and their changes, models, every row with its tags |

Two timelines, because they answer different questions: `t` is where a line
sits **in the file**, `at`/`wall` is **when it was said**. The gap between them
grows all service — the recording holds only the spoken parts, so the silences
exist in wall-clock and not in the audio. Timings come from the mp3's own frame
headers, not from a nominal bitrate, so a cue lands on the words in any player.

The clips pile up in the **local server**, not the browser tab, so a reload
never costs you the recording, and none of it leaves the machine. In
**Settings › Voice**: **Record speech** turns the buffer on and off,
**Save now** writes it to the `recordings` folder mid-service, **Discard**
starts a fresh one between services, and **Auto-save on exit** writes it out
when the app closes so nobody has to remember. Defaults, folder and size cap
are `CT_RECORD*` in `.env` (see `.env.example`).

## On the web — captions, live voice, and an archive (optional)

The service doesn't have to stay in the room. Turn on **Website** in a language's header (beside
the transcript) and each finalized translation in that language is streamed to a page on **your own web host**, so people
read it on their phones from anywhere — a QR code in the bulletin is enough. It's a
server-to-server relay: the operator app POSTs each caption (and any hand-edit) to
your host, phones poll it about once a second, and **Clear wall** (or clearing
the transcript) wipes their screens too. While it is on, a **Web** light shows
whether the last relay reached your site. The publish token stays on the server; the operator app never goes on the
public internet, and your host only ever sees finalized caption text.

- **Live voice — "Listen."** With **Speech on phones** on for a language, the same stream carries the *spoken*
  translation: each finished sentence's mp3 is sent alongside its text, and a
  **Listen** button appears on the phone page (it shows only once a service has
  audio; the tap is also what lets a phone play sound). Tapping it hears the
  service live, ~a sentence behind the captions, and joins live rather than
  replaying what's already scrolled past.
- **Archive.** Clearing at the end of a service rolls it — captions and,
  if any, its clips — into a dated folder (`YYYY-MM-DD_HHMM`) so past services can
  be read back and replayed. Browsing is behind an unguessable key
  (`archive.php?k=…`), the stored files are never directly reachable, and the
  newest 20 services are kept automatically.

Nothing here is on by default and nothing runs locally for it: with every language's Website
off — or with no relay configured — the app behaves exactly as before.

**Setting it up (once).** Put the `web/captions/` folder on your PHP host, create
`config.php` from `config.sample.php` (set `PUBLISH_TOKEN`, and `ARCHIVE_KEY` for
the archive), and point the app at it in `.env`:

```
CT_PUBLISH_URL=https://yourchurch.org/captions/publish.php
CT_PUBLISH_TOKEN=<the same token as config.php's PUBLISH_TOKEN>
```

Full walkthrough — including the audio and archive options — is in
[`web/captions/README.md`](web/captions/README.md).

**Pushing updates to the host.** You can upload the folder however you like (SFTP,
cPanel, `scp`), or use the bundled script, which is configurable per host and only
ever sends the code — never your `config.php` or the live data (`captions.json`,
`clips/`, `archive/`). Point it at your host in `.env`:

```
CT_DEPLOY_SSH=user@yourhost.com          # SSH key auth (no password)
CT_DEPLOY_PATH=public_html/captions      # where the relay lives on the host
CT_DEPLOY_PORT=22                        # optional
```

then:

```bash
python scripts/deploy_captions.py --dry-run   # preview what will be sent
python scripts/deploy_captions.py             # upload
```

It needs the `ssh`/`scp` clients (built into Windows 10+, macOS and Linux) and a
working SSH key to the host — test with `ssh -o BatchMode=yes user@yourhost.com echo ok`.

## YouTube captions — live, and for the replay (optional)

YouTube takes one caption track per live stream, and its own live auto-captions
are English-only, so a Romanian service has no live captions on YouTube unless
something sends them. Áron can:

**Live.** In YouTube Studio: **Go live › Stream › Settings**, turn **Closed
captions** on, choose **Post captions to URL** (HTTP), and copy the **Captions
Ingestion URL** into `.env`:

```
CT_YOUTUBE_CAPTION_URL=<the signed URL>   # secret: anyone with it can post captions
CT_YOUTUBE_LANG=en                         # which captions to send (default en)
```

Each finished caption in that language is posted once, stamped with when its
words were spoken, so YouTube lines it up with the video. Stream at **Normal
latency** (posted captions don't work at Low or Ultra-low) with a **30-60 s
broadcast delay**, so each line arrives before viewers reach it, and keep the
computer's clock accurate. A line fixed after it was posted keeps its first
wording on the live track. It's best-effort, like the website: a YouTube hiccup
never touches the room. **Settings › Wall › YouTube captions** shows how many
lines went out, or YouTube's last error.

**The replay.** After the stream, YouTube makes its own auto-captions for the
video (Romanian is supported, with auto-translate). To offer Áron's English
beside them, set **Stream started at** in that Settings row (it defaults to when
you first pressed Start today) and press **.srt**; then in YouTube Studio ›
Subtitles, add a language and upload the file. It holds the lines in the YouTube
language from the last 12 hours, with any later fixes, timed from that start.
`GET /youtube/captions.srt?start=<epoch ms>` returns the same.

**The voice, for the replay.** YouTube can't carry a second audio language on a
live stream, but a video can have extra audio tracks (YouTube Studio ›
Languages › add a language › audio, where your channel has multi-language
audio). The **.mp3** button beside **.srt** builds one: the spoken translation in
`CT_YOUTUBE_LANG`, each sentence placed when it was voiced in the room, with
silence between, from the same **Stream started at** time
(`GET /youtube/voice.mp3?start=<epoch ms>`). It is made from the recording buffer
(Rec), so it needs Speak on during the service and Rec not cleared since. The
silence is plain mp3 frames copied in the clips' own format, so there is no
re-encoding and no extra software. If the voice service changed mid-service, the
file mixes two mp3 formats; most players cope, but check it before uploading.
Live, the translated voice is on your website's **Listen** button (above).

## Projecting to ProPresenter (optional)

If ProPresenter drives your auditorium screen, point a ProPresenter **web
object** at Áron's own caption strip — the recommended way: ProPresenter
renders the page itself, so you get the full **typewriter reveal, the rolling
window, and dimmed older sentences**, none of which the alternative below (a
plain-text ProPresenter Message) can show, since a Message can only ever hold
a flat string.

Áron answers only the computer it runs on. If ProPresenter or the projector is on
**another** computer, set `CT_LAN=1` in `.env` and restart: that opens the projector page
and its captions to your network, and nothing else. Allow Áron through the Windows firewall
for **Private networks only**, and never forward its port from your router. If that computer
reaches Áron by a name other than this one's own, add it to `CT_ALLOWED_HOSTS`. The operator
page works only on this computer.

The app serves a standalone page at **`http://<operator-ip>:5000/projector`**
— point a ProPresenter **web object** at it (or just open it in a browser on any
machine on the LAN, e.g. the ProPresenter PC). It shows **one flowing paragraph**
that fills each line before starting the next, bottom-anchored so the reading line
stays put, and a word-level diff so a correction moves only the words that
differ. It's fed live from
the server (its own socket, or a `/caption-feed` poll where that cannot open, so it works
cross-machine with no ProPresenter API), and the in-app **Project** button opens the same page.

Size and place it for a lower-third with these knobs (all optional, `0` = off):

```
CT_PROJECTOR_MAX_H_PX=200    # clip the strip to a fixed band height (px); newest at the bottom
CT_PROJECTOR_BOTTOM_PX=20    # lift the band up off the bottom edge (px)
CT_PROJECTOR_LEFT_PX=0       # left margin (px); 0 = default 6% of the window width
CT_PROJECTOR_RIGHT_PX=0      # right margin (px); 0 = default 6% of the window width
CT_PROJECTOR_FONT_PX=68      # fixed caption text size (px); 0 = scale with the window
CT_PROJECTOR_BG=transparent  # a CSS colour (e.g. black) or "transparent"
CT_PROJECTOR_W=0             # fixed width  (px); 0 = fill the window
CT_PROJECTOR_H=0             # fixed height (px); 0 = fill the window
CT_PROJECTOR_LINES=3         # rolling window: lines kept on the wall before the top scrolls off (default for the lines menu; 2 lines show at 115% size)
CT_PROJECTOR_DWELL_MS=1000   # hold each line this long before it scrolls up (0 = scroll freely)
CT_PROJECTOR_HIGHLIGHT=12    # recent sentences kept bright (12 = all/one-colour); lower to dim older ones
CT_PROJECTOR_LATEST_ONLY=0   # 1 = keep only the current message (retires earlier sentences)
CT_PROJECTOR_STALE_S=60      # a caption older than this is never served to a projector (0 = keep until Clear)
CT_PUSH_WATCH_S=12           # seconds of speech with no caption stored for the projector before the server reports it (0 = off)
CT_PUSH_WATCH_WORDS=6        # words that must be waiting for that
```

By default the strip is a **rolling window** of the last `CT_PROJECTOR_LINES` lines:
previous sentences stay above the reading line until they scroll off the top, and each line is held a beat (`CT_PROJECTOR_DWELL_MS`) before it scrolls up so a
big paragraph doesn't fly past too fast to read. Set `CT_PROJECTOR_DWELL_MS=0` to
scroll freely. The **Wall** settings (Settings › Wall) change the
reveal live and override these defaults: words per second the typewriter shows (10,
20, 40, or the whole sentence at once), the per-line hold (1 s, ½ s, none), and how many
recent sentences stay **bright** (all — the calm one-colour default — or just the last
1/2/3, dimming older ones for emphasis). A
projector opened late starts from what was said in the last `CT_PROJECTOR_STALE_S`
seconds, never the sound check from before the service; **Clear wall** in the ribbon
(key W) wipes the wall on demand, transcript kept. The
typewriter is cosmetic -- the text exists the moment the translation lands, and
every word not yet shown is latency on top of it: on the wet-ink replay
(`validation/scripts/projector_motion.py`) the last word of a sentence reaches the
wall a median 2.0 s after its final at the defaults, 1.0 s with the hold off, 0.5 s at
20 words/s, and at once with "sentence at once". The choice persists on the operator's
machine and is kept in the server's caption store, so a projector opened later, or on
another computer, starts with it. `CT_PROJECTOR_LATEST_ONLY=1` keeps only the message being read, but
retiring a short previous sentence mid-line makes the next one jump left, so it's off
by default.

> **Transparency:** `CT_PROJECTOR_BG=transparent` only shows through where a
> compositor puts the page over other content (ProPresenter's web object). A plain
> browser paints an opaque **white** surface behind a transparent page, so testing
> the URL in a normal browser will look white — that is expected, not a fault; use
> `black` to preview the strip in a browser.

### Or: drive a ProPresenter Message directly (no web object)

If your ProPresenter can't host a web object (an older version, or a locked-down
show), Áron can instead push the live translation into a ProPresenter **Message**
over its local network API, driven **server-to-server** from Áron's Flask broker
(ProPresenter's API sends no CORS headers, so a browser can't call it directly) —
the same shape as the web relay. A Message can only ever hold plain text, so this
path can't show the typewriter reveal or the dimmed-sentence highlighting the web
object above gets for free; it can still do a **rolling word-by-word window**
(below), just without those finer effects.

**Set up (once):**

1. **In ProPresenter** → *Preferences → Network*: enable the network, and note the
   **host and port** it shows (e.g. `192.168.1.50:1025`). Áron must be on the same
   LAN.
2. **In ProPresenter** → *Messages*: create a Message with a single **text token**
   (name it, e.g. `Caption`), and style/position it as your lower-third caption.
3. **Point Áron at it** in `.env`, then restart:
   ```
   CT_PROPRESENTER_URL=http://192.168.1.50:1025
   CT_PROPRESENTER_MESSAGE=<the Message's name, uuid, or index>
   CT_PROPRESENTER_TOKEN=Caption
   ```
   A **ProPresenter** switch then appears in Settings › Wall (only when configured).
   Tick it to project; the choice is remembered, and unticking it hides the message.

**The Message as the translation box, following the Mic.** If the box on screen
is the Message itself — for example a web object in the Message's theme carries the
captions — the Message needs no text. Set:

```
CT_PROPRESENTER_MESSAGE=LIVE Translation
CT_PROPRESENTER_FOLLOW_MIC=1
```

Áron then shows the Message when the translation turns on (**Mic on** while
listening) and clears it when it turns off (**Muted**, by you or by Gate music, or
**Stop**), so the box is up while someone speaks and gone for songs. After
`CT_PROPRESENTER_QUIET_S` seconds (default 10) without speech while the Mic is on it
clears too, and the next speech brings it back; set it to `0` to keep the box up
through any silence. Once per change, never per caption; if ProPresenter does not answer, it is asked
again until it does. **Clear wall** wipes the captions in the box and leaves it up.

To tie the box to ProPresenter **Looks** as well, name them, separated by
semicolons:

```
CT_PROPRESENTER_LOOK=Speaking; Announcements
```

The box then comes on only when the translation is on **and** one of those Looks
is live, and goes off when the ProPresenter operator switches to any other Look
(switching back brings it back within about two seconds). Use each Look's name as
shown in ProPresenter's Looks, or its uuid; one Look on its own needs no
semicolon. Names may contain spaces and commas, with no quotes
(`Sunday Speaking; Announcements Wide`); case and extra spaces don't matter. Only
a name containing " #" needs the whole value in quotes, since that starts a
comment in `.env`. (A list with no
semicolon is still read as comma-separated, as before.)
A Look you've changed on the fly without saving may come up under another name,
so save the Look you use. It needs ProPresenter 7.9 or later (`/v1/look/current`);
on an older one the box stays off and the log says why. It works with the **ProPresenter** switch in Settings
left off: that switch only sends caption text, which this mode never does. The Message is triggered with no token values, so give it no text token.

Finalized captions only go to the screen — the same policy as the website. It's
independent of the web relay and the built-in Project window: run any combination.
With the model set to **none, fast** each caption is a Soniox segment of about six
words arriving every ~2 s, so the default whole-line mode would flash short
fragments; use the rolling `word` mode below.

**Continuous rolling captions (optional):** by default each finalized line
*replaces* the whole message at once, so a short sentence flashes up and the box
blanks between captions. Set `CT_PROPRESENTER_TYPE=word` and Áron instead streams
a **continuous word-by-word rolling window that stays full**: each finalized
caption's words flow in a word every `CT_PROPRESENTER_TYPE_MS`, the lines fill and
*stay* full, and when a line rolls off the top it first **scrolls up one row and
lingers** before disappearing as the next line fills at the bottom. (ProPresenter has no typewriter of its own, so Áron re-sends
the message token as the text grows; a single reveal thread paces it and speeds up
when it falls behind the speaker, so the caption never lags the room.)

```
CT_PROPRESENTER_TYPE=word     # off (default) | word
CT_PROPRESENTER_TYPE_MS=120   # milliseconds between reveals
CT_PROPRESENTER_TYPE_WORDS=1  # words revealed per step (raise for a chunkier reveal)
CT_PROPRESENTER_LINES=2       # resting caption lines (the rolling-window height)
CT_PROPRESENTER_COLS=42       # approx. characters per line, for wrapping/rolling
CT_PROPRESENTER_SCROLL_MS=220 # how long the departing line lingers a row up (0 = off/instant)
```

For `word` mode, set the Message's text box up in ProPresenter to match:
**vertically bottom-aligned**, **"Shrink text to fit" off**, theme **transitions
set to none** (otherwise each rapid re-trigger re-runs the build animation and
flickers). **Box height:** with the scroll on (`CT_PROPRESENTER_SCROLL_MS` > 0)
make the box **`CT_PROPRESENTER_LINES` + 1 rows tall** — the extra top row is where
the departing line rises before it goes; with the scroll off (`=0`, instant drop)
`CT_PROPRESENTER_LINES` rows is enough. `CT_PROPRESENTER_COLS` is an estimate of
how many characters fit on one line; nudge it until Áron's line breaks match what
ProPresenter actually wraps on your screen. These knobs apply only in `word` mode;
`off` never wraps or truncates. Startup logs `ProPresenter ON -> … [typing
1w/120ms, 2x42]` when typing mode is active.

> **Note:** built to the current official ProPresenter API — verified against the
> published OpenAPI: `POST /v1/message/{id}/trigger` with a text token
> `{"name": <token>, "text": {"text": <line>}}`, and `GET /v1/message/{id}/clear`.
> The `{id}` may be the message's name, uuid or index, and `CT_PROPRESENTER_TOKEN`
> must match the text token's name inside the message. The server logs
> `ProPresenter ON -> …` at startup when configured; if projection doesn't show,
> the app console logs `[project]` with the HTTP status.

## The Attendant — which verse is in focus (experimental, optional)

Named for the synagogue attendant of Luke 4:17-20, who hands Jesus the scroll of
Isaiah and takes it back when he has read. The Attendant names the Bible verse
in focus: cited, alluded to, or being read. It only detects. What to do next
(arm a ProPresenter Bible slide, show the verse, log it) is left to whoever
listens, so another church can wire it to its own setup.

It keeps **no Bible text and no per-language rules**. Models name the verse, in
any language they read. The only local data is how many verses each chapter
has; that is what rejects "John 22:5" and turns "the last 3 verses" into
verses 18-20.

**Turn it on in Settings › Wall › Attendant.** If the switch isn't there, the
checkout doesn't have the feature. The line under the switch says which models
are in use, or why it isn't running (it needs an Anthropic or OpenAI key).
`CT_VERSE=1` starts it on.

**Keeping up with the speaker.** Soniox confirms a word about 4.7 s after it
is spoken, but drafts it within half a second. So the Attendant reads the
draft words and works in small packets:

- **Packet size:** at rest, one a clause, the Router's cadence (the draft
  words end in punctuation, at least 6 of them; at once on a number; at most
  20 words or 6 s; `CT_VERSE_IDLE=words` for every 6 words). Every 3 words on
  alert or while a passage is in view, and at once at a pause.
- **Calls:** each packet's model calls run in parallel.
- **The page:** asks for news four times a second.

**What each packet goes through:**

1. **Gate.** With an OpenAI key, Luna's Decisions API answers two questions in
   one call of about 0.13 s (`CT_VERSE_GATE`):
   - is Scripture coming (none, about to quote, a citation, a reading, a
     request)?
   - is there enough here to latch onto a verse?

   Anything but "none" puts the Attendant on **alert**.
2. **Reader.** This writes an answer, so it takes about 1 s. It is asked only to
   name a new passage: when the gate hears a citation or a request, or on alert
   once there is enough to go on. A number in the words starts it alongside the
   gate (`CT_VERSE_READ_EARLY=alert` also on every alert packet, as up to 2.21:
   Sol was the costliest line on a live sermon). The reader is `gpt-6-sol`, or
   `claude-haiku-5-5` with only an Anthropic key (`CT_VERSE_MODEL`). It says:
   - which references he names, including split ones ("capitolul 15, versetul
     21," … "Marcu"), "24, la 27" and "the last 3 verses";
   - which verse he is reading aloud, if any, and how sure it is;
   - whether he asked for it on the screen.

   A reference counts only if its numbers are in the words and the verse exists.

   **When he names the wrong book or chapter** ("in Galatians" for words from
   Ephesians), the Attendant follows the words, not the citation. If a different
   passage is read with confidence 0.7 or more within 45 s of the citation, it
   goes active and is marked `corrected_from`. The reader tends to abstain when
   the words contradict the citation, so for the first few packets after a
   citation a **blind check** asks `claude-opus-5-5` (`CT_VERSE_BLIND_MODEL`;
   the reader's model without an Anthropic key) with only the spoken words.
3. **Tracker.** Once a passage is known, its text is fetched: one chapter from
   getBible (`CT_VERSE_BIBLE`, e.g. `cornilescu`; no key), else `gpt-6-luna`
   recites the next few verses from memory (~3 s). With the text in hand, the
   gate's Luna call on each packet also asks, at no extra time (~0.17 s):
   - which verse the newest words are from, with the verses' text as the
     choices;
   - is he still reading, word for word, or talking about it in his own words?

   Until the text is here, `gpt-6-sol` answers which verse from memory (about
   1 s; `CT_VERSE_TRACK_MODEL`). `CT_VERSE_TEXT=off` keeps Sol tracking
   throughout. Luna without the text didn't know where Romanian verses end:

   | tracker | verse changes caught on the packet | early moves |
   |---|---|---|
   | Luna's Decisions API, from memory | 12-23 of 33 | 26-101 |
   | Sol, from memory | 26 of 33 | 0 |
   | Luna's Decisions API, with the text | 26-28 of 33 | 0 |

   Without an OpenAI key the reader's model tracks, less well.
4. **Scratchpad (hidden).** What has been named or read this service, in
   `recordings/verse_memory.json`. A bare "versetul 4" resolves against it.

**What a listener follows** is one stream of `state` events:

| State | Meaning | Listener does |
|---|---|---|
| idle | nothing in view | take it down |
| alert | he sounds about to quote or cite Scripture; no passage yet | get ready |
| armed | a passage is in view: cited, a chapter named, "the last 3 verses", one chunk that sounds like a verse, or a passage he reads or quotes without bringing it into focus (the reference still follows him) | load it, don't show it |
| active | he deliberately brought it into focus and is reading it: named the verse ("versetul 35", "Ioan 8:47:") or announced it ("să citim", "I will read"), or he asked for it on the screen. The reference follows him verse by verse; `paused` through an aside | show it |

Whether he brought a text into focus is a question Luna answers in the call it
already makes on each packet, so it works in any language; a cue keeps a
reading eligible to go active for 30 s. A verse quoted from memory ("Biblia
spune: …", "the Lord said: …") stays armed. `CT_VERSE_FOCUS=off` makes any
cited reading active, as before.

How an active passage changes:
- **Pause:** when he stops reading (an aside, or he is done), it pauses.
- **End:** it goes idle 10 s after the last words he read, so the screen
  clears. The clock does not restart when his commentary repeats a verse's
  words, only when he reads on to a later verse.
- **At once:** it goes idle when he invites the congregation to sit down ("vă
  invit să vă reașezați", "you may be seated"; the end of a formal reading,
  `CT_VERSE_SEATED`), or when he announces another passage.
- **Resume:** for 60 s after it ends, going on with the same passage brings it
  straight back to active, with no need to name it again.
- **Jumps:** a verse he names in the chapter he is reading ("Versetul 35.")
  becomes one of the tracker's choices, so the next words can land on it.

**Requests.** "If I could get this verse projected", "dacă se poate afișa
Geneza 26 cu 2": the passage goes active at once. It is the reference said in
the request, or else the newest verse in the scratchpad.
`CT_VERSE_REQUEST_WORDS` lists the church's own phrases. These are matched on
Soniox's words before the segment is final; the reader corrects the reference
about a second later.

**The pill.** On the operator page, next to Ready, the pill follows the state:
- just the book glyph, pulsing: alert;
- amber, dashed: armed;
- green: active;
- pulsing green: requested.

Clicking it copies the reference.

```
GET  /verse-feed?since=<seq>     events, state, scratchpad, call counts
POST /verse {"action":"enable","on":true} | {"action":"clear"} | {"text":"..."}
CT_VERSE_WEBHOOK=http://...      each event POSTed here

{"type":"state","state":"idle|alert|armed|active","was":"armed","ref":"1 Timothy 1:18",
 "why":"citation|allusion|reading|request|finished|quiet","paused":false,"imminent":false}
{"type":"citation","level":"strong|weak","how":"full|verse|chapter","ref":"John 1:1",
 "book":42,"chapter":1,"verse":1,"verse_end":null,"reading_now":true,"spoken":"..."}
{"type":"reading","level":"weak|strong","state":"allusion|start|verse|pause|resume|end","ref":"John 1:1"}
{"type":"request","level":"strong","via":"words|llm","ref":"Genesis 26:2","spoken":"..."}
```

**How far behind him.** Measured by replaying three sermons' live Soniox
captures against an answer key (`validation/results/2026-11-10-attendant-speed/`):

| | before (#121) | now |
|---|---|---|
| first verse of a cited reading | ~11 s | **2.8 s** (15 of 16 shown) |
| next verse as he reads on | 12 of 32 caught, 15 s | **25 of 32, 2.3 s** |
| noticing he has stopped | 3.2 s | **2.1 s** |

Replayed in real time through the server itself, Acts 27:20-25, 35-38 and 44
each showed 1.6-3.0 s after he began the verse, apart from 27:44 at 4.2 s.
Earlier measurements: `validation/results/2026-11-09-verse-detector/`.

## Config (editable, no code)

- `config/translation_prompt.txt` — the translator's system prompt. Reasons
  from Claude's own knowledge first (standard biblical names, common idioms,
  homophone/word-boundary recovery); the glossary below is only for topping
  that up with this congregation's own vocabulary.
- `config/glossary.tsv` — **supplementary** names and idioms, in two
  `## NAMES` / `## IDIOMS` sections in one file. Claude already knows
  standard biblical names and common Romanian idioms on its own; add entries
  here only for this congregation's own rare/local names or regional
  phrasing that general knowledge wouldn't already cover. The idioms section
  is empty since 2026-10-19: the current translators know the mined idioms
  unaided, and the Router sends a word-for-word idiom to the translator.

(Hallucinated modern profanity is handled by the translation prompt itself —
it treats out-of-place expletives as STT mis-hears — while legitimate graphic
biblical vocabulary is translated faithfully. The prompt also picks, between
equally faithful wordings, the one that can't be heard as an unintended double
meaning: Romanian *"am lucrat la sapă"* is literally *"I worked with a hoe"*,
where *"I worked the fields"* says the same thing and can't raise a laugh from
the back row.)

## Measuring it

Every number quoted in `CHANGELOG.md` came from a script in `validation/`:
quality corpora (figurative, homophone, bidirectional register/names/Scripture),
latency and cost sweeps, the segmentation labs that replay a captured Soniox
stream through the assembler's own cut rule, and provider probes. Results worth
keeping are committed beside the scripts. Runtime code stays in `scripts/`; the
batteries import it from there. `validation/` lives in the development repo
only: its test material is real recorded sermons and services, which are not
ours to publish.

## Cloud design notes

How the cloud stages fit together and why, with the credit, latency, and
deployment considerations behind them.

**Credits — how we avoid draining them.** STT bills per **minute of audio**,
TTS per **character**. The stream runs, and bills, while listening with the Mic
on; muting it (or Gate music) closes it. **Idle stop** auto-stops after N minutes of no speech as a safety net
for songs/announcements. **TTS only when Speak is on**, cached per line for
Replay so replays don't re-synthesize. Retries are capped on the paid stages
so a flaky network can't loop on billed calls. The **Diagnostics** panel's usage
meter shows ElevenLabs remaining credits (when that backend is in use) plus a
this-run tally (STT minutes,
TTS characters, translation calls) as a visible burn-rate guardrail.

**Latency: the round-trip question.** The app orchestrates each stage
(browser → STT → browser → MT → browser → TTS → browser), so the box↔cloud
round-trip is paid up to 3× per utterance. But processing dominates, not
network: Soniox shows a word ~0.5 s after it is spoken, the assembler then waits
for a cut (~1.1 s median at Pronto), translation takes ~0.6 s with Haiku (0.5–0.9 s
across the fast models; Sonnet 5 ~1.8 s), TTS ~0.5–1 s; each round-trip itself is
tens–low-hundreds of ms. The wait for a good cut is the largest share. Net extra from
the hub pattern is ~0.3–0.6 s — real but small next to the seconds of
inference already in the path. For live *captions* (where quality outranks
latency) this is an acceptable trade.

**Deployment.** Nothing heavy runs locally, so the handoff is light — the
server's only jobs are to hold the API keys and proxy audio/text to the
providers. Two shapes: **(A) Hosted web app** — deploy the static frontend +
thin key-holding proxy to a cloud host (Render / Fly / Railway / small VPS);
zero local install, HTTPS comes free (letting the page open from other
devices on the network), but needs one maintainer for uptime/keys/billing and
simple auth so a leaked URL can't run up the bill. **(B) Local thin proxy** —
ship as a Windows `.exe` or the one-command native-Windows app
(`Start Church Translate.bat`); no external host to maintain, but keys sit on
the AV machine and captions only work on that one machine (`localhost`).

**Caveats before the church relies on it.** Cost is per-character (TTS) and
per-minute (STT) — continuous Sunday services add up, so price it against
expected hours before committing. Fully cloud means a network blip kills
captions mid-sermon; there is no offline fallback. It sends sermon audio to
third parties (Soniox / ElevenLabs / Anthropic) — likely fine for a church,
but a conscious decision.

## Roadmap

- [x] Cut from Soniox's tentative words instead of waiting for finals (wet ink).
- [x] A no-model mode that shows only final text, as fast as Soniox segments it
      (**none, fast**).
- [x] A cut rule that beats fixed word counts without losing clean cuts in a
      real service — the Pace bar is now the classifier parser, each stop a word
      range (`validation/results/2026-10-10-pace-words/`, research in
      `validation/HANDOFF-cut-rule.md`).
- [ ] Soundboard/SDI line-in instead of laptop mic (device picker already
      supports it).
- [ ] HTTPS so the captions page can be opened from other devices on the network.

## Licence

Áron is [MIT licensed](LICENSE) — use it, adapt it, run it in your own
congregation. If it helps your church, that's the point.

The music detector's runtime vendored in `app/vad/` is third-party
(ONNX Runtime Web, MIT) keep their
own notices; see [app/vad/NOTICE](app/vad/NOTICE). The cloud services the app
calls are governed by their own terms, and you bring your own API keys, so
usage of those is billed to you.

---

> **Local-model history.** Earlier versions also ran local STT/TTS (SpeD /
> Parakeet via NeMo, Kokoro / Piper / MMS, VoxLingua language-ID) plus a batch of
> offline analysis tooling, and later a two-engine cloud STT setup (Soniox +
> ElevenLabs Scribe) before Scribe was dropped in favor of Soniox alone. That
> experimental sandbox is preserved on a branch of the development repo; this
> tree keeps only the clean cloud pipeline.
