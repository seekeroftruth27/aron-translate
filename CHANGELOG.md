# Changelog

## [v3.2.0-alpha.7] — 2027-01-01

> **Development build** (pre-release). It replaces v3.2.0-alpha.6. Get `aron-3.2.0-alpha.7.exe` for Windows, or for
> Linux `aron-3.2.0-alpha.7-linux-x86_64.tar.gz` (on a Raspberry Pi, `-arm64`).
>
> **New, in short**
> - Two languages on one projector share its lines, which stay up longer. **New line for each language**
>   (Settings › Projector) sets them apart again.
> - A website whose files are from before v3.2 no longer shows every line in both languages.
>
> **When you update**
> - Put the new file in the old one's folder: keys, settings and recordings are there.
> - Every version's file has a name of its own. Make its shortcut again, and allow it through the firewall again (with
>   `CT_LAN=1`). A scheduled start made with the `aron-schedule.ps1` of alpha.4 or later finds it by itself.
> - The website: nothing to upload if its files are alpha.4's or later. From an older version upload `web/captions` again
>   (`web-captions.zip`) and keep your `config.php`; then each reader has the whole service in one language.
> - From an older version, read alpha.6's notes too.

### Changed
- **Two languages on one projector share its lines**, with a wider space between them. Each change of language used to
  begin a new line. With an interpreter, who speaks between the sentences, that was every second or two: in 85 seconds of
  one service 15 of 50 lines were three words or fewer, and half were gone 2 s after their last word. Now none is that
  short, and half stay 3.6 s or longer. A language read from the other side, such as Arabic or Hebrew, still begins a line
  of its own.

### Added
- **New line for each language** (Settings › Projector), off: turn it on to have each on a line of its own, as before.

### Fixed
- **A website with older files no longer mixes two languages.** From alpha.4 on a website with two languages also gets
  the speaker's own words. A page from before v3.2 puts all it has in one list, so everybody read every line twice, once
  in each language. Áron now asks the website what its files can do, and sends the translations alone, as v3.1 did, until
  they are the new ones. The health light says so, and what to do: upload `web/captions` again (`web-captions.zip`), and
  keep `config.php`. Nothing needs a restart: a minute later each reader has one language, whole.

### Tests
- The website is tested all the way: a service in two languages, through the website's own scripts under PHP, to its page
  in Chrome, with the new files, v3.1's, and the new over v3.1's in the middle of a service. No test opened the page before.

## [v3.2.0-alpha.6] — 2026-12-31

> **Development build** (pre-release). It replaces v3.2.0-alpha.5. Get `aron-3.2.0-alpha.6.exe` for Windows, or for
> Linux `aron-3.2.0-alpha.6-linux-x86_64.tar.gz` (on a Raspberry Pi, `-arm64`).
>
> **New, in short**
> - The Model can write every caption, as soon as Soniox has heard the words. For the best of it turn the Decision Router
>   off, set **Pace** to *Soniox* and pick `gpt-6.2-sol` as the Model.
> - *About this service*, the first button at the top right: tell Áron what the service is and who will be named.
> - No caption hangs on one request. A late one is asked for again, and then another model writes it.
> - Pronto, Moderato and Lento work in every script, finish their quotations, and hardly ever keep anyone waiting for
>   more than seven seconds.
> - Gate prayer no longer misses a prayer after a loud song.
>
> **When you update**
> - Put the new file in the old one's folder: keys, settings and recordings are there. A **Pace** that is set stays.
> - Every version's file has a name of its own. Make its shortcut again, and allow it through the firewall again (with
>   `CT_LAN=1`). A scheduled start made with the `aron-schedule.ps1` of alpha.4 or later finds it by itself.
> - The Model's backup is another company's where there is a key for one: Haiku 4.5 with an Anthropic key, else Grok, else
>   Flash-Lite. With OpenAI's key alone it is another of OpenAI's.
> - From alpha.4 on there is nothing to upload to the website. From an older version, read alpha.4's notes too.

### Added
- **About this service: tell Áron what it is and who will be named.** The first button at the top right opens a box of
  500 characters: "A vigil for Mary Novak, whom the children call Nana", the pastor, the musicians. Soniox hears those
  names better, and the Decision Router and the Model know whom a line is about. On a vigil of 27 December 45 captions had
  gone up wrong. Asked again, 7 of them came out right, and with a line or three about the service 17 to 19. The button is
  lit while there is something in the box. It stays until it is changed, also in the middle of a service.
- **What is typed there cannot change how captions are written.** It is given to the translators as an answer on a form,
  below every rule. Nine models were tried with notes that give orders: write in capitals, translate into French, end with
  "Praise the Lord". Of 624 captions one obeyed. Put in the prompt without a word on what it is, the same notes had
  Terra write in capitals every time.
- **The Model can write every caption at Soniox's own pieces.** *Soniox* is the first choice of **Pace** (Settings ›
  Speech-to-text), and the default of a new installation; a Pace that is set stays. Soniox cuts, as it does under the
  Decision Router, and the Model writes each piece, with the mark before it. It begins as soon as the words are final,
  and does not wait for Soniox's own translation. The captions come sooner than at Pronto: over 3.8 hours of preaching
  half the words within 2.0 s instead of 2.4, and 9 in 10 within 3.4 instead of 4.7. Beside the Decision Router it reads
  better, and costs about 50 cents an hour more with Terra fast. Turn the Router off to use it.
- **With `gpt-6.2-sol` as the Model it reads as well as Lento does with Terra**, and comes two seconds sooner at the slow
  end. Of 95 passages read blind by language models 89 and 88 in 100 had no fault, and 75 with Terra at the same Pace. Sol
  on its standard tier costs what Terra fast costs, and is about as quick.
- **Each Pace shows its delay** in Settings: the seconds from the microphone to the caption, p50 and p90.
- **A backup for the Model.** A caption that is late is asked for again over another connection, after about a second. If
  that does not come either, another company's model writes it: Haiku 4.5, where there is an Anthropic key. It is asked at
  once where the Model fails or refuses, or leaves a line untranslated. This is so with the Decision Router and without
  it, at every Pace. Until now such a caption waited 4 seconds. Then Soniox's own text went up, or, where there is none
  (Pronto, Moderato, Lento), the Model was asked once more, and after 8 seconds the caption was left out. Settings ›
  Translator names who steps in, the light says when, and `CT_BACKUP_MODEL` in `.env` picks another or turns it off.
- **The session record says which captions were late, and why**: whether OpenAI was slow or the connection broke.
- **Early start: a sentence that goes on and on begins to show before it has ended**, at Pronto, Moderato and Lento
  (`CT_EARLY_START=off` in `.env` turns it off). A caption of 18 words had to wait for the 18th before anyone
  could read the first. Now, once a word has waited 5.5 seconds, the Model writes what has been said so far, and all but
  the last word of that goes up. Nothing people have read is changed, and it stays one caption, one row and one clip of
  the voice. In ten minutes of preaching people waited more than seven seconds for a caption 12 times at Pronto and 20 at
  Lento; now it is less than once. The price: at Pronto about 4 of 100 passages read a little worse and 2 better, and with
  Terra fast an hour costs 20 to 35 cents more. It works with Terra, Sol, Sonnet 5.5, Haiku 4.5 and Gemini 3.6 and 3.8 Flash.
  It does nothing where the verb comes last (German, Hungarian, Turkish, Korean, Japanese, Hindi and others): there the
  beginning of a sentence cannot be translated yet. ProPresenter and YouTube take whole captions, as before.

### Changed
- **Pronto, Moderato and Lento go by the full stops and commas Soniox hears**, the moment they are there. The classifier that
  scored every gap between two words is gone. It had learned Romanian and English, and is not missed: at Pronto the captions
  come as soon and nearly all are the same. A full stop ends a caption of three words or more, a comma one of 3, 7 or 10.
  Where there is neither, a caption ends at 18 words (Lento 24), after a long word, and by preference where the speaker
  paused. With Early start 9 in 10 words have their caption within 4.7 s at Pronto instead of 5.1, 5.0 at Moderato instead
  of 5.8, and 5.2 at Lento instead of 7.1.
- **They work in every script.** The marks of Chinese, Japanese, Arabic, Urdu, Hindi and Greek end a caption now, and in Thai
  the space between two clauses, which is all it has. Until now captions in those languages were cut at silences alone.
  "Dr. King", "C. S. Lewis" and "St. Paul" are not cut after their full stops.
- **A dead connection to OpenAI is known in 0.7 s instead of 2.5.** One more is kept open than are in use, and each is
  asked every few seconds whether it is still there. A slow line, such as an uplink full of a livestream, is not taken
  for a dead one: it has as much longer as its pings take.

### Fixed
- **Pronto, Moderato and Lento left quotations open.** Whether a quotation has ended, or a sentence, only the next words tell.
  With the Decision Router, and with Pace on Soniox, the Model sets the mark before a line together with the line. At these
  three it was not asked: at Pronto one quotation in five was never closed, and its opening mark was taken off again later.
  Now it is asked there too. One in eleven is left, mostly where a speaker begins his quotation anew or it goes on for long,
  and there are half as many full stops in the wrong place. It adds about 20 cents to an hour with Terra fast.
- **Sentences went missing at Lento and Moderato.** Where a caption held two sentences and the first had much the same words
  as one before it, it was taken for a caption that repeats itself, and left out: 13 sentences in 27 minutes at Lento, 7 at
  Moderato. The preacher had said it again. A caption with no more sentences than were said now loses none.
- **In Chinese, Japanese and Thai words were sent twice or not at all**, at the Paces that Áron cuts: a whole sentence counted
  as one word.
- **A sentence that ends in a number ("Romans 8.") waited 1.4 to 2.5 s for the next word**, in case the number went on.
- **A few words nobody said no longer fill the wall.** In the hush between two speakers Soniox can write the same
  few words over and over. On 2026-12-27 it did so four times in one service, once with some 40 lines in half a
  minute, and all of it was captioned. Now a line of up to four words is shown twice, and further copies straight
  after it are held until something else is said, or 2.5 s pass. The transcript still lists them, marked
  "(repeated — not translated)". On that service it holds 80 lines. In 2,110 sentences of older recordings it
  holds 7, all "Aleluia" over and over.
- **A doubtful line that the Model gave no usable answer to went up as Soniox had it, doubts and all.** The backup
  writes it now. On 2026-12-27 that was 15 lines: the Model had written more than the caption, or was late.
- **A request that hung held up the voice for up to 25 seconds**, with Pace on Pronto, Moderato or Lento: the voice waited for
  its words, though the caption had long come from the next one.
- **Gate prayer no longer misses a prayer that follows a loud song.** It took anything far quieter than the last
  five minutes' loudest sound for silence. After a song that was the congregation itself: the Mic stayed on, and
  Soniox made captions of the murmur, on 2026-12-27 "Amen." more than 200 times. How loud a room is no longer
  matters. What counts is whether there are voices in it, and none of them clear. In ten services it had never been
  tried on, half of all praying went on to Soniox before, and 15 of 38 prayers were missed whole. Now it is 4%, the
  first seconds of each, and none is missed. No sermon is muted for it.
- **A speaker whose voice is never quite clear gets the Mic back after a prayer in about five seconds.** Gate prayer
  waited for a clean pitch. One preacher hardly ever has it, and would have been held back for a minute or more.
- **The spend counted the ElevenLabs ear at $0.39 an hour.** It is $0.22 since ElevenLabs lowered it in November.

## [v3.2.0-alpha.5] — 2026-12-26

> **Development build** (pre-release). It replaces v3.2.0-alpha.4. Get `aron-3.2.0-alpha.5.exe` for Windows, or for
> Linux `aron-3.2.0-alpha.5-linux-x86_64.tar.gz` (on a Raspberry Pi, `-arm64`).
>
> **New, in short**
> - With the Decision Router on, the punctuation between two captions is mended before you read it, and no longer
>   afterwards. For the best of it pick `gpt-6.2-sol` as the Model, or `gpt-6.1-terra` at half the price.
> - Words come up on the projector on an even slope, and how fast is a slider (Settings › Projector › Typing).
>
> **When you update**
> - Put the new file in the old one's folder: keys, settings and recordings are there.
> - Every version's file has a name of its own. Make its shortcut again, and allow it through the firewall again (with
>   `CT_LAN=1`). A scheduled start made with alpha.4's `aron-schedule.ps1` finds it by itself.
> - From alpha.4 there is nothing to upload to the website. From an older version, read alpha.4's notes too.

### Changed
- **The mark between two captions is set before it is read, not after.** Whether a full stop is right, only the next
  words tell. With the Decision Router on, the Model now writes a doubtful line and the mark that belongs before it in
  one call, and both go up together. Until now `gpt-6.2-sol` put the marks right once both captions were up, about
  70 times an hour. On the projector a caption's last mark is not shown before the next words come, or for six seconds
  (three for a question mark). On ten recordings of preaching, of 1,884 places where a sentence clearly ends or goes
  on, Soniox alone has the wrong mark at 172 and alpha.4 at 102. Now it is 80 with Sol 6.2 as the Model and 90 with
  Terra.
- **The Model you pick sets the marks, if it does it well.** Sol 6.2 is the best at it, then Terra at half the price.
  Haiku and Luna set more marks wrong than Soniox does. With them they stay as they come, and the note under
  **Decision Router** says so. There is no switch to look for.
- **Words come up on the projector on an even slope**, from bright to dark, that runs along the line and through the
  letters. They used to come one at a time. The slope is half as many words long as are typed in a second, rounded
  up: 4 words at 8 a second, 10 at 19. So a letter takes about half a second at any pace. The lines move up a little
  more calmly too, in 0.4 s.
- **Typing is a slider** (Settings › Projector): every rate from 2 to 20 words a second, a few faster ones, or the
  whole sentence at once. What was set before is kept.

### Removed
- **`CT_JOIN_JUDGE_MODEL`**, and `log` for `CT_JOIN_JUDGE`, in `.env`: the Model does it now. `CT_JOIN_JUDGE=off` still
  leaves the marks to Soniox.
- **Hold** (Settings › Projector, and `CT_PROJECTOR_DWELL_MS` in `.env`). The projector no longer waits at a new line,
  where one word used to stand alone for a second. The wait was there so that a long paragraph did not fly past.
  Captions are short now: over 4.9 hours of services no line left sooner than 3 seconds after its last word without
  it. With it, slow typing could fall a minute behind the speaker. The last word of a sentence is up in half the time.

### Fixed
- **A caption could be missing in some languages** when two settings were changed within a few seconds (the Decision
  Router switched on, then a language added) while its translation was slow to come: the second change gave it up.
- **The downloaded transcript kept a full stop that the wall had taken off**, where the next caption goes on in a small
  letter ("He gave them bread. so that none went hungry"). With the Decision Router on and a Model that sets the marks,
  it says what was on the wall.

## [v3.2.0-alpha.4] — 2026-12-25

> **Development build** (pre-release). It replaces v3.2.0-alpha.3. Get `aron-3.2.0-alpha.4.exe` for Windows, or for
> Linux `aron-3.2.0-alpha.4-linux-x86_64.tar.gz` (on a Raspberry Pi, `-arm64`).
>
> **New, in short**
> - You choose where each language goes: which projectors, the phones, which audio output. Its tag shows where it
>   gets to, and a ⚠ where it is paid for and nobody gets it.
> - A row of the transcript is one sentence of the voice, beside exactly the words it translates.
> - The top of the page shows only the services in use. Settings has tabs, and says less.
> - With the Decision Router on, stray full stops are taken out of the captions.
> - The website's page speaks 32 languages, and its readers can scroll back.
>
> **When you update**
> - Put the new file in the old one's folder: keys, settings and recordings are there.
> - The file has a new name. Make its shortcut again, allow it through the firewall again (with `CT_LAN=1`), and for
>   a scheduled start run `aron-schedule.ps1` once more.
> - A third and a fourth language have a projector window of their own: press **Project** for it.
> - Keyboard shortcuts are off until you turn them on, in Settings › Mic.
> - Upload `web/captions` again (`web-captions.zip`).

### Added
- **Three tables say where each language goes**, in Settings.
  - **Projector.** Every projector is a window with a port of its own: `5000`, and **+ 5001** adds the next, five at
    most. The **+** beside a port gives it a language, two at most, and two take turns: the one that is not being
    spoken shows. Nothing is stacked on a projector any more, and there is no main one. **Project** opens the window,
    or asks which. Another computer opens it by its address, once `CT_LAN=1` is in `.env`; Settings shows it.
    ProPresenter has a row of its own.
  - **Online.** Text and speech for phones, language by language.
  - **Voice.** The output each language is spoken on, out of all that this computer has: an audio interface with
    several outputs shows a line for each, and **▶** plays two notes there. Two languages on two outputs are spoken
    **at the same time**, each at a pace of its own; on one output they take turns. *Default* names the device it
    stands for.

  What was set before is carried over: the first two languages of the old wall are at port 5000 and the next two at
  5001 (**press Project for it**), and the output that the voice had is every language's, as soon as it is plugged
  in. `/projector?band=2` is no longer known: that language has a port now. `/projector?lang=es` works as before.
- **Every language's tag shows where it goes.** Three glyphs (a projector, the phones, an output) light up while the
  language gets there: the window is open, the website answers, Speak is on and the output is plugged in. The tags
  are flatter for it, a line each, so that the glyphs are large and stand in columns. **A ⚠ means that it is
  translated or spoken, and paid for, and nobody gets it**, and says why.
- **The recording keeps two languages apart** that were spoken at the same time: `audio-en.mp3`, `audio-es.mp3`, each
  with its subtitles.
- **Readers of the language being spoken see the speaker's own words**, on their phones and on a page of that
  language alone (`/projector?lang=es`), where the others get a translation. Their page used to stand still until
  another language was spoken. Somebody who cannot hear can follow the whole service, and it costs nothing. The
  projectors do not show them.
- **The website's page speaks its reader's language.** Listen, More languages and the notes are in 32
  languages, by what the reader picked or the phone is set to. The phone's own language, when the service
  does not have it, has a dashed button of its own: one tap asks for it. A link can open the page in one
  language (`…/captions/?lang=es`), for a QR code on a leaflet. A reader can scroll back, which was
  impossible, and an arrow returns to the newest caption. Upload `web/captions` again for these.
- **The language menu opens ready to type.** It finds a language by its name in English, by its own name
  (Español, Українська) or its code, without accents, the nearest first; Enter takes it. The languages
  used here before are above the list, one click each.
- **The light says when the Decision Router's checks are not answered**: a key OpenAI refuses, an account
  with no credit left, or no answer three times in a row, with what to do about it. The captions went on
  as Soniox translates them, and nothing showed that they were no longer checked. It says the same where
  the translator fails on the lines the Router sends it.
- **The voice's sound check speaks 17 languages**, in place of three.
- **gpt-6.2-sol in the Model menu**, on the fast and the standard tier. On 40 real lines of a
  service, in turn with the others, a caption took 0.48 s on the fast tier (gpt-6-sol 0.40,
  gpt-6.1-terra 0.49) and cost 29% less than gpt-6-sol's, since OpenAI charges half as much
  for the part of the prompt it remembers. It knew 118 of 136 Romanian idioms, gpt-6-sol 112
  in the same run, and both repaired 21 of 22 planted mis-hears. It cannot be told not to
  reason; at its lowest setting it reasoned over none of 64 captions. It offers the 29 launch
  languages until it has been measured on the others
  (`validation/results/2026-12-23-gpt-6.2-sol/`).
- **Stray full stops are taken out** while the Decision Router is on. Soniox ends a sentence
  wherever the preacher pauses, so one is often cut in two ("Let us do this. With all our
  hearts,"). Every caption still goes up at once. Then gpt-6-luna looks at how it joins the one
  before, and where she doubts the mark gpt-6.2-sol decides: a comma, no mark, or it stays. A
  quotation closed at a pause is closed where the quoted words end. Only marks and first letters
  ever change: on the wall and the website, in the transcript and the session record, and in what
  the translator is told was said. Half of the changes come within 2 seconds of the caption,
  nine in ten within 4. On three recordings it had not met, a blind judge (a language model that
  saw only the two texts) preferred 94 of the 106 passages it changed and found 8 worse; real
  mistakes in them went from 87 to 8 (`validation/results/2026-12-23-caption-joins/`). It does so in
  every language Soniox writes, with that language's own marks («…», 。, ।, ؟), but Thai, which is
  written without full stops. In the other languages, on three sermons, the judges preferred 802
  of 878 passages and found 33 worse, and real mistakes went from 782 to 33
  (`validation/results/2026-12-24-joins-every-language/`). About $0.25–0.40 an hour in English and
  Romanian, $0.50–0.80 in the others. The voice says the clip as it was, and ProPresenter keeps the
  text it was sent. There is no new setting: it comes with the Decision Router, whichever Model is
  picked. `CT_JOIN_JUDGE=off` in `.env` turns it off, and `log` only notes what it would do.
- **The wall begins a new line where the language changes**, so two languages never share one. Arabic,
  Hebrew, Persian, Urdu and the others that are read from the right are now set from the right, on the
  wall, in the operator's list and in the downloaded transcript. They used to begin at the left, with
  the full stop at the wrong end.

### Changed
- **The chips at the top are the services whose keys are in use**, and nothing else: Soniox, OpenAI, Anthropic, Google,
  xAI, ElevenLabs. A service that does two things is one chip; one that is asked only now and then is there while it is.
  Each has its light, amber or red too when its key is refused, and its tooltip says what it does and how long that
  takes. The spend is a plain figure beside them. The microphone, the projectors and the website have left the top: the
  languages' tags, the line under the buttons and the light beside the name say how they are. That line also names the
  speaker whose own voice is speaking (Voiceprint match), and the light says when a Gate's detector has gone silent.
- **Start and Stop stand over the languages' tags**, exactly as wide.
- **A row of the transcript is a packet of the voice**: what it says in one breath, a sentence as a rule. Captions
  used to have a row each, two or three to a sentence. ♪ stands at the row being said, and ▶ says that row again. A
  language that is not spoken has the same kind of rows. Words that still wait for their translation are a little dim.
- **The program is named for its version**: `aron-3.2.0-alpha.4.exe`, where it was `church-translate.exe`, so a
  folder, a list of downloads or a Windows warning says which one it is. For Linux it is
  `aron-3.2.0-alpha.4-linux-x86_64.tar.gz` (or `-arm64`), which holds `aron`, and the Windows zip is
  `aron-3.2.0-alpha.4-windows.zip`. Put the new file in the old one's folder: your keys, settings and recordings
  are there. **Three things on a computer know the program by its file's name:** a desktop shortcut, the
  Windows firewall's permission (needed with `CT_LAN=1` only) and a scheduled start. All three carry on if
  the new file is given the old one's name and place, for Áron does not read its own name. Otherwise make
  the shortcut again, allow Áron again, and run `aron-schedule.ps1` once more: the task it made before
  looks for `church-translate*.exe` alone, and would go on starting the old version.
- The black window calls the program Áron, no longer Church Translate.
- **Keyboard shortcuts are off unless you turn them on** (Settings › Mic › Keyboard
  shortcuts). Space (start and stop listening), 1, 2 and 3 (Mic on, mute, back to Auto), W
  (clear the wall), H and A (the downloads) acted on any key that reached the page, and the
  page shares its keyboard with whatever else runs the service: a KVM switch's hotkey
  (Scroll Lock, Scroll Lock, 2) muted the Mic by hand and took it off Auto at every switch
  (2026-12-20), and a presenter remote or a control deck can send the others. **If you use
  the keys, switch them on once**; the setting is kept. While they are off no tip names a
  key, and the session record lists the switch with the other settings. Esc still closes a
  panel.
- With the shortcuts on, a 1, 2 or 3 that comes within 2 s of Scroll Lock, Ctrl, Shift or Alt
  pressed alone is taken for a KVM switch's hotkey: it is ignored, and the log says so.
- **The projector's wallpaper and dark strip are set in `.env`**, and have left Settings:
  `CT_PROJECTOR_WALLPAPER=wallpaper.jpg` (a picture beside `.env`, or its path) and
  `CT_PROJECTOR_STRIP=1`. A picture that cannot be shown is named, with why, by the light beside
  Áron's name. One chosen in Settings with an earlier 3.2.0 alpha is no longer shown. It is still in the
  recordings folder, as `projector-wallpaper`: give `.env` its path.
- **Settings is in tabs.** The one Settings button opens the same drawer, a little wider, with seven
  tabs down its side: **Mic**, **Speech-to-text** (Pace, the extra ears), **Translator**
  (the Model, the Decision Router), **Voice**, **Projector** (with ProPresenter and the Attendant),
  **Online** (the website, languages on request, YouTube) and **Diagnostics**. Every setting is there as
  before. It opens at the tab last used, and the readouts under the ribbon open theirs. Diagnostics used
  to be a panel under the transcript; its button at the top right now opens its tab.
- **Settings says less.** A setting has a few words where it needs them: what it gains, what it costs, or when to
  use it. How each one works, with the numbers, is in the README (*Settings, in detail*). **Speech-to-text**
  names what hears, Soniox v6 with the language detected by itself, though there is nothing to choose there.
  *Speaker's own voice* is called **Voice cloning**, the microphone's menu **Input**, and **When behind** offers
  *Summarize*, *Drop filler* and *Drop at 30 s late*, the same three as before.
- **A language has no settings of its own any more.** What they held is in the three tables, always on (its readers see
  the speaker's own words), or the × on its tag.
- **A microphone or an output that was picked is waited for while it is unplugged.** The light turns red
  and names it, the captions pause or the voice falls silent, and they go on by themselves once it is
  plugged in again, at another USB port too. Nothing else takes its place, not even a second sound card
  of the same make: the voice would come out of the wrong loudspeaker. With the default microphone
  picked, the service goes on with whichever one the computer has now, and the light names that one.
  Until now the menu went back to the default by itself, and an unplugged microphone was silence with no
  word about it.
- **A scheduled start waits for its microphone.** With the mixer not switched on yet the service starts
  by itself once it is, for up to two hours.
- **The music, prayer and voiceprint detectors run in the server**, not in the operator's page. A
  slow or hidden browser window no longer holds them up, and the page has 43 MB less to load. They
  hear the same: over three hours of recordings no reading was judged differently. They take about
  a twentieth of one core of a Raspberry Pi 5 (twice that with a voiceprint kept) and 80 MB of
  memory, and need nothing new installed: the two models run on numpy
  (`validation/results/2026-12-24-detectors-on-the-server/`).
- **The server decides when the voice says each sentence** (`aron/pace.py`): how long it waits, how
  fast it reads, and what it leaves out when it has fallen too far behind. The operator's page asks as
  its voice comes to a sentence, and plays what it is told. The rules are the same ones: over 900,000
  moments of invented services the old code and the new never decided differently, and two replayed
  services were spoken alike, piece for piece (`validation/results/2026-12-24-voice-pace-on-the-server/`).

### Removed
- **Several languages at once on one projector**, one above the other, and the *Screen*, *Website* and *Phones* switches
  over a language's column that 3.2.0's alphas had: see the three tables.
- **Soniox stt-rt-v5.** Soniox has deprecated it and answers its requests with stt-rt-v6 from 1 February
  2027. v6 is now the only recognizer and the default (it was v5 for anyone who had not picked one). With
  one choice Settings names the recognizer in place of a menu, and a saved pick of v5 opens as v6. v6 mis-hears
  less and shows each word about 0.35 s later (`validation/results/2026-11-03-soniox-v6/`). If
  `.env` sets `CT_SONIOX_MODEL`, delete the line.

### Fixed
- **Beside a translation stand the words it translates, and no others.** With three languages or more, one caption in
  eight had words of the row above or below. Each language has a Soniox stream of its own that cuts the speaker's
  sentences in its own places, and all of them were lined up with one set of rows. A caption now notes when its words
  were said, and the rows follow the language you look at. In 303 rows of two replayed services none has a word that
  belongs to another. A translator that took several rows in one call left the later ones empty: they are one row now.
  The session record's page puts the rows that share a caption on one line. The wall, the phones and the voice were
  right all along.
- **Clear empties the transcript in every window.** A second operator's window kept the rows from before it.
- The glyphs on Start and Stop have the button's colour. They were pale in the dark theme.
- **A language a phone asked for no longer appears on the room's screen.** The operator's click, or *Add them
  without asking* with nobody's, put it on the wall in front of everyone, for one reader. It goes to the
  website alone now, until you put it on a projector. The voice in the room does not take it up either.
- **Browsers leave the captions alone.** One that translates pages by itself put the website's captions
  through a second translation. The phone page, the projector and the archive now ask not to be translated.
- **The archive shows the whole service.** It had the last 200 lines, a few minutes of a service in three
  languages, all of them mixed. It reads the full log now, one language at a time or all together.
- **A sentence could be missing from the Original** while several languages were translated, and its words stood in the
  row before. A caption can leave before Soniox is sure of its last words. Where the stream that supplies the
  Original was slower to confirm them than another one was to finish the next sentence, that sentence was taken
  for the words still owed. It was missing from the transcript, and for those who read the language being spoken.
- **The mic → wall figure and the Music/Speech sign no longer stand still** for the rest of a service in several
  languages. One second's reading could fail, when a projector drew the second language by a clock a little ahead
  of Áron's, and none was taken after it. The captions, the voice and the Gates went on.
- **A language taken away by mistake and put back is as it was.** It came back with its website captions
  and its speech for phones off, and everyone reading it on a phone was left with nothing, without a word
  about it on the operator's page. It is remembered now, also after Áron was closed. A language that is new
  to the service goes to the website where another one does already, and its speech too.
- **The operator's page no longer grows as the service goes on.** After an hour it was dozens of screens
  long, so scrolling back through the captions took Stop, Mic and the language tags out of sight. The
  captions scroll in their own panel now, and everything else stays where it is.
- **Soniox's voice speaks with `.env.example` copied as it is.** The file left `CT_SX_TTS_MODEL` and
  `CT_SX_VOICE` empty, and Áron took an empty line for a model and a voice without a name: Soniox refused
  every sentence ("Missing required field: model"). An empty line now means the default (tts-rt-v2,
  Adrian), in a `.env` made from the earlier file too, and the example names the model.
- **A misspelled recognizer in `.env` became the default.** On 2026-11-29 `CT_SONIOX_MODEL` read
  `stt-vt-6`: it was the server's default and a third Recognizer entry, and a page with no pick
  saved would have opened Soniox on a model that does not exist. A name that is not a Soniox
  realtime model (`stt-rt-…`), or names v5, is now set aside: Áron hears with v6, and the
  health light and the console name the line to fix.
- **The voice knows where a sentence ends in Hindi, Bengali, Punjabi and Urdu.** It did not take their
  full stop for one, so it read on across it until time ran out: 6 minutes of a sermon in Hindi were cut
  into 18 pieces of up to 118 words, and are now 63. The same for a question in Arabic, Persian or Urdu,
  and for a sentence that ends a French quotation. The released versions have this fault too.
- **Slovenian quotations are closed.** Soniox writes them »…«, the other way round, and the closing mark
  went up as an opening one. Arabic, Belarusian, Kazakh and Persian keep the « » Soniox writes, instead
  of English marks.
- **An event no longer waits for the one before it.** What the server tells its pages (a caption, the
  wall, the lights) goes out at once. The socket used to hold a message back until the page had
  acknowledged the last: over two minutes of a replayed service, on one computer, one caption in
  eleven came 40 ms late. Now none is more than 11 ms on its way.
- **The voice is heard when its first sentence comes while Áron's window is behind another one.** A
  browser opens no sound in a window that is covered or on a locked screen, and the voice stayed silent
  until the window had been in front. Its sound is opened at Start now.
- **A page loaded again in the middle of a service goes on with it**, its microphone and its voice, also
  with a second Áron window open. That one used to take them over.
- **A media key or a headset's button no longer silences the voice** for the rest of the service. In
  Firefox, which plays it a sentence at a time, neither does an output unplugged in the middle of one.
- **The voice goes back to the computer's usual output** when that is picked again after another one. It
  stayed on the other until the page was loaded again.
- **Stop stays Stop when it is pressed while the link to the server is down.** The service started again
  by itself once the link was back.
- **When another window takes the service over, the first one is silent at once.** Both used to speak,
  for up to ten seconds.
- **Correcting a caption whose first line has left the wall no longer moves the wall.** Every line
  dropped by one and came back up.
- **A guest's first line is on the wall in both languages.** Where a third language is spoken, the line
  in the second one could come a moment before the wall had a place for it, and was lost there.
- The wall stays as it is at Stop. With two languages, the 3.2.0 alphas took its top line away and put a
  language tag beside the rest.
- **Closing the terminal Áron runs in no longer loses the voice's recording** (Linux and macOS). It is
  written first, as after Ctrl+C.
- The server's window no longer says "no tag in 2.5 s: speaking without one" at every sentence while
  Expression tags are off. No tag was asked for then, and nothing waited.
- **A model's answer that runs far past what was said is cut with the Decision Router off, too.** Along
  with a line the translator gets notes, and twice in the autumn gpt-6.1-terra copied the Router's
  onto the wall. A line the Router sends on has been guarded since; where the Model writes every line,
  an answer of any length still went up. Nothing was seen to do it there (0 of 336 lines), and 5,566
  captions of real services pass the new guard untouched.
- **Áron closed and started again at once no longer takes itself for a second one.** For up to 20 seconds
  the light said that another Áron was running on this computer, and Start asked whether to go on.
- The light no longer blames the network where Soniox refuses the key or the account has run out. It says
  where to look.
- The **Auto** button beside Mic shows only while a Gate is on. It was always there.

## [v3.2.0-alpha.3] — 2026-12-19

> **Development build** (pre-release): the multi-language work before it reaches `master`,
> with languages on request from the website, the phone page's light/dark button and sideways
> layout, the projector's wallpaper, and Soniox streams that follow the speaker. To use the
> phone page's new parts, upload `web/captions` again (`web-captions.zip`). It replaces
> v3.2.0-alpha.2, a private build of the same day whose dark strip was lighter.

### Added
- **Languages on request** (Settings › Wall › Languages on request, off unless turned on; needs
  the website). The phone page gets a **More languages** menu: a reader picks a language this
  service does not have, and the request shows under the language tags with the number of
  phones asking. A click adds the language with its captions on the website, and its speech
  where the other languages have theirs; the × turns it down until Clear. The reader's page
  says it has asked, and turns to the language when it comes. The menu holds what the Model
  can write (Soniox's 60 with none, fast), while there is room among the five. With requests
  on, each tag also says how many phones read its language. **Add them without asking** is for
  a service nobody watches: a language asked for joins by itself, and leaves when no phone has
  read it for ten minutes. **Upload `web/captions` again**: it needs the new `ask.php`,
  `ask-store.php`, `publish.php` and `index.html` (`config.php` stays as it is).
- **Light or dark on the phone page**: a button in its heading turns the page over. It starts
  as the phone is set, and a reader's choice is kept on their phone.
- **A phone held sideways reads like the projector**: the captions run on as one large
  paragraph, six lines filling the screen, the newest words at the bottom and the oldest
  leaving at the top; the languages, the light/dark button and Listen share one slim row
  above. A tablet keeps the upright page. In either position the screen stays on while
  captions are arriving, and Arabic, Hebrew and the other right-to-left languages start from
  the right.
- **A wallpaper for the projector** (Settings › Wall › Wallpaper): a picture behind the
  captions on every projector. Choose, change or remove it at any time; open projectors
  follow at once, and the picture survives a restart. A page made transparent for
  ProPresenter keeps no wallpaper.
- **A dark strip behind the captions** (Settings › Wall › Dark strip), off unless turned on,
  since other software may already draw one: a band behind the caption lines so the words
  read over a picture. It fades with the captions after a silence. About three quarters black.

### Changed
- **Soniox streams only where someone needs them** (none, fast and the Decision Router). Two
  targets share one stream again, translating both ways whichever of them is spoken: an English
  and Romanian service costs one Soniox stream, not two. With three or more targets, the one
  being spoken has no stream. When someone speaks a language you did not select (a guest in
  Greek), every target gets a stream of its own within about 2.5 s, and the new streams hear the
  guest from the first word, so the greeting is captioned too. Once one language has been spoken
  for a minute, the streams narrow again at the next pause. Each change is in the log and the
  session record ("Soniox streams: …"). Measured on the 2026-11-29 evening service with a Greek
  guest added (`validation/results/2026-12-19-follow-the-speaker/`).
- **The selected languages are Soniox's hints again**, on every stream, when there are two or
  more. Without them a Romanian line was heard as Greek.

### Fixed
- **Soniox's key goes with the connection** (as in v3.1.2). Soniox has deprecated the key
  inside the first message of a speech-to-text stream, and from 15 January 2027 refuses a
  connection whose key is only there. Every stream now sends it in the connection's
  `Authorization` header, and no message carries it. v3.2.0-alpha.1 does not have this:
  it brings no captions from that day.
- **A short line is no longer held as "already in English"** (one target) on a word or two
  that Soniox tagged English. A line must again be long enough to judge, and clearly in the
  target language, before it is held untranslated.

### Removed
- **The Source label in the ribbon.** The language being spoken shows on its tag and in the
  Original column's header.

## [v3.1.2] — 2026-12-17

**Update before 15 January 2027:** from that day Soniox refuses the way earlier versions send its
key, and Start would bring no captions. OpenAI's captions also come about 0.3 s sooner. Nothing to
change in `.env` to update.

### Fixed
- **Soniox's key goes with the connection.** Soniox has deprecated the key inside the first message
  of a speech-to-text stream, and from 15 January 2027 refuses a connection whose key is only there.
  Áron now sends it in the connection's `Authorization` header, and no message carries it.

### Changed
- **OpenAI's captions come about 0.3 s sooner.** They are asked over a WebSocket that stays open
  (`scripts/openai_socket.py`) rather than a request each: on the fast tier a whole caption takes
  gpt-6.1-terra and gpt-6-sol 0.54 s where it was 0.84, and gpt-6-luna 0.30 where it was 0.55
  (`validation/results/2026-12-16-openai-socket`). Where none is open yet, or a network lets none
  through, the caption goes over HTTPS as before. A socket carries one caption at a time and is
  thrown away unless its answer ended properly, so no caption can hold another's words. From the
  3.2 development build.

### Added
- **gpt-6-luna on the fast tier** in the Model menu: the quickest caption there is, at twice the
  standard tier's price (about 11 cents for 600 captions).
- **A Windows zip on each release**, `church-translate-vX.Y.Z-windows.zip`: the exe, `.env.example`,
  the quick start and this changelog in one download, on the private and the public release, listed
  in `SHA256SUMS` and checked after it is mirrored.

### Release process
- An official release is built from `master` only, so `master` always holds what shipped; a
  pre-release (`X.Y.Z-alpha.N`) or a dry run may still run from a branch.
- A pre-release goes to the public repo too unless `skip_mirror`, marked there as a pre-release,
  never the latest.

## [v3.2.0-alpha.1] — 2026-12-16

> **Development build** (pre-release, private only): the multi-language work before it reaches
> `master`. It was first published as v3.2.0 by mistake; v3.2.0 itself will come from `master`.

**Up to five languages in one page, a tag each.** Each language of the service is a tag beside
the transcript, with its own column, its own projector and its own website (captions and speech
for phones). With three or more, whatever is heard is captioned into all the others at the same
time. One browser tab, one microphone; one or two languages work as before.

### Added
- **A tag for each language** beside the transcript, up to five. **+** adds one (the language
  menu moved there from the ribbon), and the tag picked shows its language's column beside the
  Original. A row spoken in a language rests in that language's column. The tags say which
  language is being spoken and which the room's voice is saying. A sixth language is refused
  rather than pushing the first out.
- **Each language's outputs**, in its header and its settings: its own projector
  (`/projector?lang=es`, address to copy), its **Website** captions, and its **Speech on phones**.
  A language the room's voice is not saying is spoken for the phones alone, each caption whole, on
  a thread of its own per language, so none waits for another (`aron/outputs/web.py`
  PhoneSpeech). A language added starts with its website off; Remove takes its settings with it.
- **Three to five languages at once.** Whatever is heard goes into all the others, each language
  in its own translator lane with its own context (the Model in Settings), so a slow language
  holds up none of the others.
- **none, fast with three to five languages: no model to pay for.** Each language gets a Soniox
  stream of its own, translating into it (`aron/pipeline/sxlane.py`), and what it says is the
  caption. Soniox costs once for each language and once for the original, and the line under the
  Model says so: about $0.70 an hour for three languages at list prices, where the same clip
  cost more than three times as much with gpt-6.1-terra on the fast tier. It needs a Soniox key
  alone. The Original's stream translates as well, into a language that is not ticked, and nobody
  reads it: on `stt-rt-v6` a stream that only hears left out what the room answers ("Da.",
  "Amin."), so captions had a "Yes." or an "Amen." the Original had not. In the same two minutes
  it heard 13 of some 370 words otherwise than the caption streams; two streams that both
  translate, 2 (`stt-rt-v5`: 2 and 0).
- **The Decision Router with three to five languages.** The same streams: their captions show at
  once, and gpt-6-luna sends doubtful ones to the Model, in that language. A language Soniox does
  not write keeps its translator lane. A caption sits beside the row its last word was said in;
  two can share a row. Under both the Pace is greyed out, as with one or two languages: Soniox's
  segments set the captions. With a language Soniox does not write it is used for that one alone.
- **An × on each tag**, shown while the pointer is over it, takes its language away (Delete on
  the tag does too). While listening it asks first: a second click within four seconds.
- **gpt-6-luna on the fast tier** in the Model menu: the quickest caption there is, at twice the
  standard tier's price (about 11 cents for 600 captions).
- **Stacked bands on the main wall:** Settings › 3 Wall › Bands (all, or the first one to three),
  two lines each; `/projector?band=2` for others. The main wall, the room's voice, ProPresenter and
  YouTube follow the order of the tags.
- **A button for each language on phones** (On the web), and a full-width Listen under them.
  Each phone shows the language its reader picks, remembered, at first the phone's own. The
  website's `config.php` can name the page and its languages and those with Listen, so the buttons
  are there before the service starts (`SITE_TITLE`, `SITE_LANGS`, `SITE_SPEECH`). While the reader's
  language is being spoken, the page says so. The newest caption is the largest. Without those
  settings, a service of one or two languages shows every caption, as before. Update the
  website's `publish.php`, `feed.php` and `index.html` to have it, and move a heading set in
  `index.html` (`CHURCH_NAME`) to `SITE_TITLE` in `config.php`.

### Changed
- **OpenAI's captions come about 0.3 s sooner.** They are asked over a WebSocket that stays open
  (`scripts/openai_socket.py`) rather than a request each: on the fast tier a whole caption takes
  gpt-6.1-terra and gpt-6-sol 0.54 s where it was 0.84, and gpt-6-luna 0.30 where it was 0.55
  (`validation/results/2026-12-16-openai-socket`). Where none is open yet, or a network lets none
  through, the caption goes over HTTPS as before. A socket carries one caption at a time and is
  thrown away unless its answer ended properly, so no caption can hold another's words.
- **Any setting may change at any word of a service.** Languages, the Model, the Decision Router,
  the recognizer, the ears and the input: whoever makes a language's captions next goes on from
  the last word that was captioned, so the sentence being said is neither lost nor said twice. A
  change that needs other Soniox streams (a language, the recognizer, the ears, who writes the
  captions) is taken up in the gap after the sentence, four seconds later at most: made in
  mid-sentence, the captions came late for a minute after. The server keeps the newest 20 s of the
  page's audio for it, and every Soniox stream reads from there (`aron/soniox.py` Tape). An outage of
  the network or of Soniox as long as that loses nothing. On stand-in services with a button pressed
  every 14 s, 6.7% of the words were lost before, and none now, and the captions come as soon
  (`validation/results/2026-12-15-flips`); `tests/test_flips.py` runs a few of them each time.
- **Another input or recognizer picked while listening** takes the old one's place. It stopped the
  service and started it again. An input that does not open leaves the one before listening.
- **A caption holds one speaker's words.** Where a speaker's sentence has ended and the next speaks
  another language, the first one's goes at once, as a caption of its own, however short. They
  went together, and one of the two languages' readers got neither.
- **Swap names the language being spoken** (its code is on the button); the language button left
  the ribbon for the tags.
- **One header row over the transcript.** Over the Original: the language being spoken, and
  Clear. Over the language picked: its name, in the Original's small letters, with what its tag
  says; Projector, Website, Speech on phones and its settings. In a narrow window the projector is
  its icon and Speech on phones reads Phones.
- **source and voice:** the tag of the language being spoken says *source* (a microphone), and
  the one the voice in the room says, *voice* (a speaker). It said *spoken*, which read as either.
- **Where Soniox writes the captions** (none, none fast, the Decision Router) the source follows
  the speaker with Auto off too, and Swap and Auto rest. Each caption already went by the
  language its words were in, so a source held by hand only mislabelled them. With a Model and
  the Router off, Auto and Swap choose as before.
- **mic → wall** moved to the end of the line with Pace, Voice and Wall. A long microphone name
  there ends in … (whole when pointed at).
- **The Web captions switch** (Settings › Wall) became each language's Website switch. A service
  that had it on keeps every language's captions on the website, and their speech where the voice
  spoke them.

### Fixed
- **Clear pressed in a second window kept every later caption off the projector, the website,
  YouTube and ProPresenter**, while the operator's page looked normal. It happened in a window
  opened after the one that was listening, until Áron was started again. The server now wipes what
  it has made itself, and takes no count from a page.
- **A sentence lost, or glued to the next speaker's**, as a setting was changed in the middle of it:
  its first half was never captioned, or stood before whatever was said next. And a sentence still
  waiting for a Model as *none, fast* was picked was asked of a model of that name.
- **The last words before a pause could wait for the next ones**, or for Stop. Two timers had one
  name: the one that sends those words off, and the check for a session left running. Now and then
  the check took the other's place. (In v3.0.0 it was the other way round: that is why the session
  left running on 2026-12-06 was never stopped.)
- **A Swap made before Start, with Auto off, was undone by Start.**
- **Another window taking the service over** left the sentence being translated to the voice and
  the website, with no caption anywhere. It is dropped whole.
- **With one or two languages, a passage in a third** that Soniox does not translate went up front
  of the sentence after it, which was held with it or translated with words not its own.
- **With one language ticked, whoever spoke one that was unticked during the service** was taken for
  a stranger's tongue, and held, for the next 300 words.
- **mic → wall** counted the time the Mic was muted.
- **The language spoken never moved under none, fast or the Decision Router** with one or two
  languages, and with it the tag *spoken*, Swap and the Original's header: an English talk stayed
  "Romanian" throughout. Soniox's own segments now move it as a translator's units do. Its
  translations were right all along.
- **Adding a language Soniox does not hear (Armenian, Amharic, …) replaced every language there
  was**, and so did opening the page again with one among them. It now joins them: the Model
  captions it, and it is never the language spoken (Swap and Auto pass it by).
- **A phone that changed language while listening** played that language's earlier clips first.
  It now joins the new language live, as Listen does.
- **A voice provider at its limit (HTTP 429)** is asked again after 0.4, 0.8 and 1.6 s, rather
  than the sentence going unsaid.
- **Áron started again within a minute of closing** keeps its port (and its projector's address)
  on Linux.

## [v3.1.1] — 2026-12-12

**A speaker talking over soft music can stay on the wall**, with Gate music's new *Talk over
music: Loose* (experimental; *Tight*, the default, is the gate as it was), and the room voice no
longer waits on things it only keeps for the record. Nothing to change in `.env` to update.

### Fixed
- **The voice waited on a score it only keeps for the record.** With *When behind* on *Say it
  shorter* or *Leave out what matters least*, every clip waited up to 2 s after its audio for Luna's
  score before the caption's next clip, its end, and the website's audio (sent in caption order)
  could go on, on time or not. The score is now taken if it is back, and never waited for; it was
  asked before the clip was made, so it nearly always is. Leaving a clip out past 12 s behind still
  waits for its score, as it must.
- **The whole clip for the website and recording took a live voice slot.** A clip the room heard
  shorter or not at all is made whole again for the website and recording, exactly when the room
  is behind; it held one of the live voice's `CT_TTS_MAX_INFLIGHT` slots while it was made, so a
  live clip could wait for it. It now runs beside them, one at a time as before (the provider sees
  at most one request more at once).

### Added
- **Gate music can let a speaker talk over soft music: Talk over music, Loose.** On 2026-12-08 a
  guest spoke three times over his accompanist's guitar, and Gate music kept the Mic on for 29% of
  it. It muted his greeting and cut a two-minute talk into pieces. The operator unmuted by hand and
  left the Mic on Manual through his next song, which went to the wall and the voice.
  **Settings › 1 Listen › Talk over music**, under Gate music: **Tight**, the default, is the gate
  as it was; **Loose** keeps someone talking over soft music on and still mutes songs.
  - **How it tells them apart:** YAMNet's named classes cannot. It called the guest's singing
    *Singing* 2% of the time, and missed his voice under the guitar in half his windows. So the
    page now sends YAMNet's embedding with each reading. The server judges from it whether someone
    is talking, with a small model trained on seven of the church's services; the study and the
    script that trains it are in `validation/results/2026-12-09-talk-over-music`.
  - **What still mutes on Loose:** music with drums is a song, and four sure music windows mute even
    within 5 s of the last move. Soniox's word rate was tried as a check for singing; a slow preacher
    read as singing too often, so it is not used.
  - **Results**, each service judged by a model that never heard it: on 12-08 the guest's talk stays on
    96% of the time (Tight: 29%), and the Mic moves 36 times instead of 54. On six other services, Loose
    let through 584 s that Tight held. Transcripts show 11 s of it was singing, from one hymn; the rest
    was speech or had no words.
  - **Experimental:** it has learnt from one church's music only. Unaccompanied singing is its blind spot:
    a carol on 12-08 stayed on 66% of the time, against Tight's 50%.
  - **On the page:** the label beside the level bar reads **Talk** while Loose lets talk through,
    and the session record names the setting. Journals grow by about 1.4 KB a reading, for the embedding.

## [v3.1.0] — 2026-12-08

**A fast preacher no longer leaves the voice half a minute behind**, and Áron can speak each
speaker's lines in his own voice, chosen for him in a table of the speakers it knows. Most of
the rest comes from the evening service of 2026-12-06, where four things went wrong at once.
The captions and their translation are made exactly as in 3.0.0. Nothing to change in `.env`
to update.

### Fixed
- **No voice for the first 43 minutes.** The voice `.env` names (`CT_EL_VOICE`) had a `1` where
  the voice's id has an `l`, so every line came back "voice not found" and nothing was said (the
  same cost 19 minutes on 12-01). **Default** is now the voice used last, then `.env`'s, then the
  first on the account; a voice the account does not have is skipped and the line is said in the
  next one; the voice picker shows what Default speaks with, and the health light says when a
  voice was skipped. Switching Speech back to ElevenLabs no longer falls back to a broken voice.
- **A session left running listened all night.** After the service, Áron kept Soniox's stream
  open for 15 hours (Soniox ended it at its five-hour limit three times, and Áron reconnected).
  The three-hour stop now counts captions, not any word Soniox guesses at; the check also runs
  from Soniox's own messages; and Soniox's five-hour limit with nothing captioned for an hour
  ends the session.

- **Soniox's own voices missing from the picker, only a captured one shown.** When Soniox's list
  of built-in voices failed to load (a timeout, a dropped connection) while its captured voices
  listed, the picker showed only the capture, and **Default** decided the voice `.env` names
  (Adrian) was not on the account and spoke with the capture for the rest of the run. Now the list
  is asked twice, the last good one stands, and a list that failed in part never marks a voice as
  gone; the health light says *Could not list the Soniox voices* with the reason, the picker keeps
  what it had, and the page asks again every 20 s.

### Added
- **Voiceprint match: Áron knows a speaker by his voice, and can speak his lines in it.**
  **Settings › Voice**, under Capture, keeps a table of speakers: the name you gave each one,
  his CAM++ voiceprint, and the ElevenLabs voice and the Soniox voice you chose to speak for him
  (the column of the Speech service in use speaks; with none chosen he is only named). Capturing
  a voice adds its speaker, in that voice. **Learn a speaker** listens up to 30 s to whoever is
  speaking, says as it goes whether sound is coming in, and **Stop** ends it early. Áron need not
  be listening for either. A new speaker is named by the date and time ("2026-12-08 18:42") until
  you type his name over it: never after a voice, which would read as Áron having recognised him. The table is kept for the
  next service (`voiceprints.json` beside the recordings); a name can be changed in place, and ×
  forgets a speaker and his print. Deleting a captured voice takes it out of the table and keeps
  the speaker. Whenever a speaker in the table speaks, his name shows at the top of the page;
  with **Voiceprint match** on, his lines are spoken in his voice, and anyone else's in the voice
  picked. It needs about 12 s of him to be sure, and hands back as soon as someone else speaks,
  or after a song. Replayed over six services, a pastor captured on another Sunday was in his
  own voice for 97% of his speech, and nobody else ever was; on 6 Dec it switched to the pastor
  half a minute before the operator did by hand. The voiceprint model (CAM++, 16 MB) runs in the
  operator's browser, and the prints stay on that computer. A capture that is mostly music or a
  quiet room is refused now: its clone would not sound like him either.
- **A fast preacher no longer leaves the voice half a minute behind.** **Settings › Voice ›
  When behind** chooses what the voice gives up; the wall keeps every word whichever you pick.
  - *Say it shorter* (the default): when the voice would start a long sentence more than 6 s
    late, the server has it said shorter first -- words cut, the meaning and any Bible verse
    kept, never a negation dropped -- by Claude Sonnet 5.5 (Terra without an Anthropic key).
    Past 12 s late, a sentence that matters little (Luna judges, with an OpenAI key) is left out.
  - *Leave out what matters least*: past 12 s late, only that.
  - *Leave out what is 30 s late*: as before, whatever sentence would start 30 s late.

  The voice now reaches 1.1x by 10 s behind and 1.2x by 18 s (it was 12 s and 26 s): 1.1x a
  soft limit, 1.2x the hard one. Replayed on 12-06's guest, who needed 1.31x, with *Say it
  shorter*: 90% of sentences within 24 s of his first word (37 s), 4% of the speech left out,
  none of it the sermon's main points (9%, five that were), past 1.1x a fifth of the time (four
  fifths). Only a checked line of the sentence's own words can reach the voice: anything else,
  and the sentence is said whole. **The recording and the website still get every sentence
  whole**: a sentence the room heard shorter or not at all is made whole as well (the recording
  notes what the room heard instead), which on a sermon like 12-06's costs about 40% more voice
  characters while the voice is behind. The record shows each sentence said shorter or left out,
  and Luna's score of every sentence. `CT_VOICE_SHORTEN=off` turns the server's part off.
- **The health light**, beside the name when anything is wrong anywhere in the pipe —
  *No sound is coming in* (the feed is silent: restarting Áron will not help), Soniox's stream
  lost, the voice or the translator failing, an output not getting captions through, the
  recording full, nothing captioned for 20 minutes, the link to the server lost, the microphone
  or the voice's output failing, the voice far behind the speaker. Click it for what to do;
  **Dismiss** hides a warning on that page until it changes, or clears and comes back.
- **One Áron at a time.** Starting the program again while it runs opens the running one,
  instead of a second server on the next port. Only the page that is listening plays the voice;
  Start in a second window asks first, and the first window stands down instead of taking the
  service back. Another Áron on this computer, or (with `CT_LAN=1`) on the network, is on the
  health light, red when both are listening.

## [v3.0.0] — 2026-12-01

**Áron 3: the server runs the service.** It holds the transcript, decides the captions, the
Mic and the voice, and takes each caption to every output on a queue of its own. The operator
page shows it all, captures the microphone and plays the voice, over one socket. For the
operator almost nothing changes, except that **reloading the page is now safe**: what was on its
way still reaches the wall, and the page takes the service up again. On the evening sermon of
2026-11-29 (Romanian into English), judged blind against what the room saw that night on 2.24.6,
v3 translated as well: of the 370 lines the two translated differently, 275 were as good either
way, 47 better on v3 and 48 on 2.24.6.

**Before you update:** Áron now answers only the computer it runs on. **If your projector or
ProPresenter web object is on another computer, add `CT_LAN=1` to `.env`.** Keep the 2.24.6
program for a few weeks, in case a service needs to go back to it.

### Security
- **Áron answers only the computer it runs on.** Before, any device on the network could read
  the transcript and recording or spend the API keys, and a website open on the computer could
  put text on the projector. Websites, other computers and unknown host names are now refused,
  bodies are limited, and the pages carry a content security policy. No passwords or accounts.
  It listens on this computer's own address alone. **If your projector or ProPresenter web
  object is on another computer, set `CT_LAN=1`** (it opens the projector page and its
  captions, nothing else).
- **The pages run only Áron's own script files.** The operator page and the projector carry no
  script of their own any more, so their content security policy no longer allows inline script
  or script from anywhere else.
- **No call to another service follows a redirect.** A host that redirected Soniox's stream, an
  ElevenLabs call or a Claude call would have been given the key; now a redirect is a failed
  call, and the error names the host it pointed to.
- **The exe is built from exact packages, each checked against its hash**, and the files Áron
  carries from elsewhere (the music detector's model and runtime) are checked too.

### Changed
- **The server decides the Mic.** The page's detectors only report what they hear, three readings
  a second, and the server moves the Mic by the same rules as before. Every open window shows it
  and may move it. Without the link the Mic stays where it is, but a mute by hand works at once:
  no audio goes until the server has been told. The Mic's light says when a Gate's detector has
  gone quiet.
- **The server shows and clears ProPresenter's box** (`CT_PROPRESENTER_FOLLOW_MIC`), counts the
  silence and asks for the Look. When ProPresenter does not answer it is asked again until it
  does, or until the box should be as it is.
- **The server keeps the session record.** The page sends what changed, about once a second,
  instead of the whole record every 5 seconds. A page that crashed or was closed can be taken up
  again at once, and the log before it is kept.
- **Projectors read the wall from a socket of their own.** The operator's tab is no longer in
  their path. Where the socket cannot open (a web object without one), the page polls as before,
  by itself.
- **The server takes each caption to every output.** The page commits a caption once, on its
  socket; the projector, the website, ProPresenter and YouTube each have a queue and a worker
  of their own, so a slow one delays no other. The website's text no longer waits behind its
  audio, and its clips go in the order they were spoken. What the website does not take while it
  is down or slow is kept until it does: it then gets every caption and clip, in order.
- **The website's token no longer follows a redirect.** If your host redirects
  `CT_PUBLISH_URL`, the Web light says where to: put that address in `.env`.
- **The server keeps the settings.** Its copy is the one that counts: a change shows in every
  window at once, a value out of range is refused and put back, and a change made while the
  server is away is sent when it returns.
- **The voice comes on the page's socket.** No request stays open for it: a caption's words go
  up once, in order, and its audio comes down in slices. A translation's answer ends with its
  text. A voice service that stalls now holds nothing but its own captions, and one that never
  answers is passed over after 75 s.
- **The server decides the captions**, under "none, fast", the Router and a translator alike. It
  keeps Soniox's stream itself: the page sends only its audio, and its socket stays open through
  a mute while the server holds the stream and keeps the last 3 seconds for the reopen. The server
  cuts what was heard, checks each segment, asks the translator, commits the caption and takes it
  to the wall, the voice and the record; an edit of a translator's caption is the server's to
  make too. A hidden or reloaded operator tab no longer slows or stops the captions: what was on
  its way still reaches the wall, and a page that opens while the server listens takes the
  service up.
- **The operator page keeps one socket to the server** (`/ws`) instead of polling: the lights,
  the recording, the cost and the Attendant are pushed when they change. It reconnects and
  resumes by itself, and a **Server** light shows while the link is down.
- **The wall's default pace is 8 words a second** (was 3). At 3, with the hold of a second a line,
  the projector fell behind a fast sermon: 12 s behind after two and a half minutes. A pace already
  saved is kept.
- **A service whose input is dead flat stops after 20 minutes**: nothing plugged in, or the desk
  switched off, and the level has not moved 3 dB. One with sound coming in, held or not, still
  stops after three hours with no speech.
- **The room voice keeps up with a fast speaker (clauses voice).** Past 6 s over the Sentence wait
  it reads a little faster, up to 1.1x at 12 s. Only past 20 s does it go toward 1.2x, at 26 s. It
  changes by 0.02 a sentence and eases back once it has caught up. Before, it went only from 10 s,
  up to 1.1x at 20 s. Replayed with the fix below, Sunday evening 2026-11-29 has 90% of its
  sentences within 24 s of his first word (the room heard 36 s), none left out, and past 1.1x 2% of
  the time. On seven other services it was past 1.1x 1% of the time (Discussion #236).
### Removed
- **The page's own ways of doing what the server now does**, and the `CT_V3_*` switches that
  chose between them: its cutting, wet ink, Router flow, quotation marks, seams, direction
  engine, translator queue and Mic verdicts, its posts to each output, its polls, the five-second
  record upload and the connections it spread over 127.0.0.2 to 127.0.0.7. The routes only it
  used are gone with them (`/translate`, `/route`, `/quote-check`, `/history`, `/speak-stream`,
  `/publish`, `/publish-audio`, `/pipe-status`, `/verse-feed`, `/project`, `/settings`, `POST
  /session`, `/cut-models`, `/sat`). `POST /caption` stays, for tools on this computer.
- **Silero and per-segment transcription.** When the Soniox stream fails, the page no longer
  drops to a slower path: it reconnects (after 1, 2, 4, then every 5 s) until the stream is
  back, and the Soniox light and the status line say why captions stopped. `POST /stt` is gone,
  and 24 MB of files with it.

### Fixed
- **The room voice speeds up when it falls behind (clauses voice).** A faster pace starts with
  the sentence it was chosen for, but every sentence queued after it put the change off, so while
  he kept talking it never came. On Sunday evening 2026-11-29 the voice sat 30 s or more behind
  him for a quarter of an hour and left out 20 sentences. Each sentence's pace now starts with it
  (#238).
- **Communal prayer no longer comes through when one voice leads it aloud (Gate prayer).** A
  hold ended whenever a voice rose over the room, and the person leading a prayer aloud does: on
  2026-11-29 lines of prayer reached the wall until the gate held again. It now lets go on a clear
  voice. A speaker on their own has a clean pitch; a voice over a praying room has the room under
  it. Over both 2026-11-29 services and two earlier ones, it showed 62 s of prayer where it had
  shown 151 s, held nowhere new, and let a speaker in at most about 3 s later (#233).
- A long service no longer slows the operator's page. The transcript panel shows the newest 1,000
  rows, about an hour; the session record and its export keep them all. Kept whole, the panel
  stalled the page for 200-300 ms at a time after about two hours.
- A quick mute for music gave the median of the last nine windows as its reason, which could read
  "music 2%"; it now says "music — 4 music windows".
- A prayer heard before Stop no longer mutes the Mic a second after the next Start.
- After Stop and Start the Mic's Auto chip shows Auto again, as it is.
- Clear wall leaves ProPresenter's box up when it follows the Mic; the captions in it go. It took
  the box down, which then stayed down while he spoke.
- A mute or Stop no longer writes "Soniox stream socket error" in the log.
- Clear captions in mid-sentence no longer loses that sentence's original words.
- After Stop, Diagnostics' Assembler hold no longer shows the whole session under the Router or
  "none, fast".
- Soniox's own captions: one that goes on in mid-sentence after "uh", or starts with a word like
  "umblă", keeps its small letter.
- Changing a setting before the menus had filled no longer loses the saved microphone or voice.
- After Stop and Start, a voice clip still on its way no longer plays in the new session, nor
  costs the new caption its voice.
- Changing an ear, the languages or Soniox's translation while the Mic is muted no longer opens
  Soniox's stream in mid-song. The change is taken when the Mic unmutes.
- A retry waiting its turn is cancelled by Stop and by a mute. It could open a second stream
  after Stop and Start, or stream a song while the Mic was muted.
- The retry count starts again when Soniox answers, not when this server does: with Soniox down
  the page retried every second and the light flashed green. The reason Soniox gives for
  refusing (a bad key, no credit) is shown.
- A long outage keeps the newest audio for the reconnect, not the oldest.

### Added
- **A journal beside the session record** (`journal.jsonl.gz`): Soniox's messages and the
  pipeline's requests and answers, with their times and no audio, so a service can be
  replayed. It only records. `CT_JOURNAL=0` turns it off; files are deleted after
  `CT_JOURNAL_DAYS` (30).
- **The session record counts requests by endpoint** (`server.requests`) and the page's
  stalls over 200 ms (`long_tasks`).

## [v2.24.6] — 2026-11-29

### Fixed
- **Long sentences reach the room on time again (the clauses voice).** The voice cuts
  an unfinished sentence at a comma once the room's voice is about to need the words.
  It judged that partly by its own count of the speech it had sent, at 2.5 words a
  second, and nothing checked that count against what the page had queued. With a
  voice faster than that, or one left waiting, the count fell further behind with
  every clip. On 2026-11-29 it reached 90 s while the page had about 4 s queued, no
  comma was cut for twenty minutes, and sentences of 40-56 words reached the room
  11-18 s after their moment, each followed by a rush. The count now follows what the
  page reports queued, plus the clips still on their way to it. Replayed with that
  morning's captions, clips are 40 words or fewer, and in the busiest stretch nine in
  ten are cut within 2 s of their moment. Steady delay (v2.24.5) holds each sentence
  to its moment; this gets the sentences there in time to be held.

## [v2.24.5] — 2026-11-29

### Added
- **Settings › Voice › Steady delay** (clauses voice, off by default). Off, a sentence
  the preacher has finished is read as soon as the voice is free. The voice then runs
  close behind him and falls silent while the next long sentence is still being
  translated and voiced, which was heard on 2026-11-29 as long gaps and then a rush.
  On, every sentence starts the Sentence wait after his first word, never sooner (no
  4 s early start), so the voice keeps that much in hand and those waits become his
  own pauses. A piece carrying on the sentence just spoken still follows straight on;
  the pace and leave-out rules are unchanged. The session record's settings say
  whether it was on.
  - Replayed with the real clips of four services (`validation/scripts/voice_natural_sim.py`,
    new player `even`; first audio 2.6 s after the sentence closed, as measured on
    2026-11-29), at a 12 s wait, the voice's silences over 4 s go from 68 to 42
    (29 Nov), 38 to 25 (27 Nov), 77 to 48 (22 Nov morning) and 63 to 60 (22 Nov
    evening). It sits about 12.5 s behind him (was about 10.5 s).
  - Most of the remaining silence is the voice speaking faster than the words come:
    the English ran about 2.5 words a second. With the voice's Speed at 1.05x instead
    of 1.10x (modelled as clips 5% longer), silences over 4 s fall to 32 (29 Nov) and
    18 (27 Nov), 13 s behind him (p90 about 21 s), and the page never reads it faster
    than 1.1x. Suggested: Steady delay on, Sentence wait 12 s, Speed 1.00-1.05x.
- `voice_natural_sim.py`: `READY` (seconds from a sentence closing to its first audio)
  and `SCALE` (clip lengths times this) to model a slower voice service or a slower
  voice; `voice_services.json` gains 22 Nov evening, 27 Nov and 29 Nov morning, from
  the website archive.

## [v2.24.4] — 2026-11-27

Bugs found while building v3 that v2 has too (issues labelled `v2-backport`), fixed
in the operator page.

### Fixed
- **A setting changed during a mute no longer opens Soniox's stream in mid-song**
  (#191). Ticking an ear, changing the languages or turning Soniox's translation on
  or off while the Mic was muted opened the stream at once, so the hymn was captioned
  on the wall. The stream now opens when the mute ends, with the new settings.
- **Soniox reconnects (#151).**
  - A retry waiting its turn is cancelled by Stop, Start, a mute or a new stream.
    Before, Stop and Start during the wait opened two streams, and a mute during it
    opened the stream while the Mic was muted.
  - The count starts again only when Soniox itself answers. Reaching this server
    proved nothing, so with Soniox down it retried every second for ever, and the
    light went green each time.
  - It backs off (1, 2, 4 s, then every 5 s) and keeps trying until Soniox is back,
    logging about one line a minute. It no longer drops to the per-segment path: that
    path asks Soniox too, so it could not help, and the rest of the service stayed on
    it once Soniox was back.
  - A second failed try keeps the audio of the wait, so it is captioned once the
    stream is back.
- **Voice: after Stop and Start, old audio no longer plays in the new session**
  (#156). Ticket numbers start again where they stopped, not at 0, so a voice
  request still open from before Stop can neither play as, nor close, a new caption.
  A change of input device does Stop and Start too.
- **Gate prayer: what it heard before Stop can no longer mute the Mic after the next
  Start** (#165). Start resets the prayer detector, as it already did the music one.
- **ProPresenter box (with `CT_PROPRESENTER_FOLLOW_MIC=1`):**
  - Clear wall and Clear captions leave it up (#167). The captions in it are the
    wall's, which are cleared anyway, and nothing showed the box again until the Mic
    was muted and unmuted.
  - A show or clear that ProPresenter did not answer is asked again every second
    until it is (#168). Before, the box stayed as it was until the next change.
- **Clear captions in mid-sentence no longer loses that sentence's original** (#172).
  The rest of the sentence goes on in a new row, so the caption, the session record
  and the website's archive keep its source.
- **Settings: changing anything before the menus fill no longer loses the saved
  microphone and voice** (#158). A menu not filled yet (devices before the microphone
  permission, voices before `/voices` answers) keeps its saved pick. Choosing
  "Default" by hand still saves Default.
- **A caption that goes on after "uh" keeps its small letter** (#171), and so does
  one starting with a word like "umblă". Soniox's own translation only.
- **Page memory no longer grows with the square of the service's length** (#163). A
  row keeps a copy of its own words, not the whole transcript the words were cut from.
- **The Auto chip says Auto after Stop and Start** (#166). Start already gave the Mic
  back to the Gates, but did not redraw the chip.
- **A mute or Stop no longer writes "Soniox stream socket error" in the log** (#169).
  Only a socket the page did not close itself counts.
- **Assembler hold after Stop counts from the caption before, not from Start** (#173).
  Diagnostics only.

## [v2.24.3] — 2026-11-27

### Changed
- **The voice and the translator get connection lanes of their own, and the page
  counts a stream as open until it ends.** On 2026-11-22, for 39 s and then 48 s,
  every Decision Router check from the page timed out while the server answered the
  ones that got through in its usual 215 ms. In the same stretches the voice fell
  34-38 s behind. Each voice request holds a connection until its clip comes, and
  together they filled the browser's six connections to `localhost:5000`. Now:
  - **Voice lanes.** `/speak-stream` and `/translate` go to `127.0.0.5`, `.6` and
    `.7`, each request to the lane with the fewest open, six to a lane (18
    connections). They use the same probe and fallback as v2.24.2's pools. The
    Router, quote checks and session saves keep `localhost` to themselves. A request
    the page aborts itself no longer counts as a pool failure.
  - **In order.** The clauses voice builds its clips in the order requests reach the
    server. One address kept that order, because the browser sends an address's
    waiting requests in turn. Three lanes would not, so when all 18 connections are
    busy a request waits in the page, and each one that ends sends the oldest.
  - **Streams counted to their end.** A streamed answer counts as open until its
    body ends, not when its headers come. `projector push slow … open when it left`
    now names each address (`/speak-stream×3 @127.0.0.5`). Flask sends a stream's
    headers with its first line, so a voice request waiting for its moment was
    already counted. What was missed is its audio, a caption's later sentences, and a
    translation's voice after its text.
  - **Voice timing in the session record.** Each spoken row gets `voice`: `sent`,
    `due_s`, and in ms after sending, `first` (first audio here), `in` (the same,
    counted from when the request reached the server), `ttfb`, `queue`, `end` and
    `err`. `first` less `in` is the time the request waited in the browser for a
    connection. `in` less `queue` and `ttfb` is about how long the server held it
    for its moment. The server adds `in_ms` to each clip's first audio line.
  - **One Attendant poll at a time.** `/verse-feed` was polled four times a second
    with no check that the last poll had come back. A second's hiccup on the server
    would have put four more requests a second on `localhost`, where the Router checks
    and the sentence-end scores (`/sat`) wait.
  - Checked in headless Chromium against the real server: nine held voice
    requests spread 3/3/3 over the lanes while six small requests to `localhost`
    answered in 15-19 ms. The old way, six held requests on `localhost` made a small
    one wait 2.8 s. Twenty at once: six to a lane, and the two that waited reached the
    server after the first eighteen, in order.
- **A finished sentence is read straight away.** The voice used to hold every
  sentence until the preacher's first word + the Sentence wait less 4 s (8 s at the
  12 s default), even when he had finished it well before. Now a clip that ends a
  sentence starts as soon as the voice falls quiet, after the usual short gap; only a
  piece cut at a comma, because its sentence ran past the wait, still waits for its
  moment. The Sentence wait is now the longest a sentence waits for its full stop,
  counted from its own first word. Replayed with the real clips of four services
  (`validation/scripts/voice_natural_sim.py`, player `now`), the voice sits a little
  closer to him (22 Nov morning: median 8.3 s behind, was 9.0; 90th percentile 14.4 s,
  was 15.3) and pauses longer between sentences more often (silences over 4 s: 75, was
  43), since it now finishes a sentence and then waits for his next one.

## [v2.24.2] — 2026-11-23

### Changed
- **The room projector's captions have a connection of their own, and a slow push
  says what was in its way.** On 2026-11-22 the web relay received lines up to 39 s
  late in two stretches (about 18:48:28-18:49:17 and 18:50:52-18:51:42, smaller ones
  after 19:42), in bursts, at the same moments the voice fell 34-38 s behind. The
  page sends everything to one address (`localhost:5000`) and the browser allows
  only about 6 connections to an address at a time, so a few stalled voice or
  translation requests can leave a tiny caption push waiting in line while the page
  itself carries on; a networked projector then sees nothing new. Now:
  - **Own pool.** The page posts the projector's captions to `127.0.0.1:5000`, the
    same server at an address the browser counts separately. It is a no-cors
    `text/plain` post (no permission check); `/caption` reads the same JSON from it.
    If 127.0.0.1 cannot be reached from the page, the first two failures switch back
    to the old way.
  - **Evidence.** A push that takes over 2 s logs `projector push slow: ... open when
    it left: /speak-stream x3, /translate ...` (at most once per 10 s) and adds a
    `push_slow` event to the session record, with its size and whether it used the
    own pool.
  - **The web relay and ProPresenter too.** `/publish` (the website's captions) now goes
    to `127.0.0.2`, `/project` (the ProPresenter box and its Look check) to
    `127.0.0.3`, and `/publish-audio` (the spoken clips) to `127.0.0.4`: each its own
    queue, so none waits behind another or behind a stalled voice or translation request.
    These need their answers read (ProPresenter's "held: look", a relay error), so the
    server now lets the page's own address (`http://localhost:PORT`, or
    `http://127.0.0.1:PORT`) read answers from the other loopback addresses; no other
    site gets that permission. A pool is used only after a probe from the page reached
    it, and drops back to the page's own address for good on its second failure in a
    row; the log says which pools are on.
  - **A watchdog on the server.** The server sees both ends of the push: the words Soniox
    finalizes on `/stt-stream` and the captions `/caption` stores. When at least 6 words
    (`CT_PUSH_WATCH_WORDS`) have been spoken and 12 s (`CT_PUSH_WATCH_S`, 0 = off) pass
    with nothing stored, it logs `[watch] ... no caption stored for N s (K projector pages
    polling)` on the console, lists the episode in `/pipe-status`, and the page copies it
    into its log and the session record (`push_gap`, with the projector page count), then
    notes when captions are stored again. It only reports. A closed speech stream (mute,
    music hold, Stop) ends the watch; speech dropped on purpose (tongues or prayer gate)
    can trigger it too. It cannot see a page that has gone away, since the stream closes
    with it.

## [v2.24.1] — 2026-11-23

### Changed
- **The room voice sounds natural: it catches up in the preacher's pauses, not by
  speeding up.** The clauses voice started a sentence it was late for on the last
  one's final sound, and its pace (rising with how late sentences started, up to
  1.3x, 1.4x in a pile-up) seldom came back to 1x. Replayed with the real clips of
  2026-11-22, 70 of its 78 minutes were sped up and 403 of the 427 sentences it
  started late ran straight on from the one before. Now:
  - **His pauses do the catching up.** A sentence may start up to 4 s before its
    moment (his first word + the Sentence wait) when the voice is free, so it banks
    time in his pauses.
  - **A pause between sentences.** 0.3 s after a full stop, 0.2 s once more than
    10 s behind, 0.08 s inside a sentence, put into the voice as silence so it
    never runs dry mid-word.
  - **Hardly faster.** 1x until 10 s behind, then a little faster, never past
    1.1x, changed only where a sentence begins, back to 1x under 5 s behind.
  - **Whole sentences, if anything.** Past 30 s behind, a sentence is left out
    whole, never its middle; the mid-audio skip stays only past 45 s queued.

  By the same replay over four services
  (`validation/scripts/voice_natural_sim.py`, real clip lengths from the
  website's copy of each service): 27 of 288 minutes faster than 1x (was 245),
  none past 1.1x (was 24 min), 9 sentences run together (was 1,297). It costs a
  few seconds more behind him at the 90th percentile (15-19 s at a 12 s wait, was
  13-16 s; 33 s on the fastest service, which also skips 111 s in whole sentences
  where the steady pace skipped 79 s mid-audio and read 35 min faster than 1.1x).

### Fixed
- **The end of a sentence's last word no longer waits for the next sentence.** When
  the voice runs out of audio, which the clauses voice does at nearly every sentence
  while it holds the next one for its moment, the browser stops about 0.1-0.15 s short
  of the last sound and plays the rest only when the next clip arrives: after the
  pause, glued to the next sentence ("hear… ts", heard live on 2026-11-22 with the
  Soniox voice, whose clips end on their last sound). Now a finished clip with
  nothing behind it gets 0.3 s of silence just before the voice would run out, and it
  is the silence that waits. Nothing is added while the voice has more to say.

## [v2.24.0] — 2026-11-22

### Added
- **The Mic pulses when it is holding a speaker back.** Muted by hand (Manual, or with no
  Gate on) and one voice has been speaking for about 3 s: the Mic button pulses and
  the chip beside the level bar says why, until he stops or the Mic is unmuted (1).
  It uses the prayer detector's one-voice test, which a sermon passes and a praying or
  singing room does not. A mute a Gate placed is left alone, since it lifts by itself.
  The counterpart of the Auto pulse for music or prayer heard with the Mic on by hand.
- **The ElevenLabs voice reads clauses, not caption packets** (`CT_EL_VOICE_MODE=clauses`,
  the new default for v4 and v4 Turbo). Captions are cut for reading, about five words
  wherever the preacher pauses; the voice is now cut for speaking. Every caption's words go
  into one buffer and the voice is given clips that end at full stops, and at a comma (once
  five words are waiting) only while the room's voice is about to run dry: while it still
  has speech queued it waits for the full stop, so it wins back quality exactly when it is
  lagging anyway. Each clip is one request stitched to the three before it, so the reading
  carries on across them. The page plays each clip a steady 6 s after the preacher began
  saying it (`CT_VOICE_DELAY_S`), so the voice pauses where he paused instead of wherever it
  ran out of words, and reads a late clip 5% (10%) faster. Chosen in six blind rounds of
  listening on the 29 March Palm Sunday sermon: caption packets read separately were rated
  choppy (2 of 5), clauses 4, whole sentences with the settings below 5. It sits about
  7 s behind the preacher, against about 6 s for the continuous stream it replaces
  (`CT_EL_VOICE_MODE=stream` keeps that one).
- **The Soniox voice reads clauses too** (`CT_SX_VOICE_MODE=clauses`, the default): the
  same cut rule, the same steady delay behind the preacher and the same Expression tags
  (Soniox v2 reads them as directions; none is spoken). Soniox takes no context, so its
  clips are not stitched; each starts fresh, and there are fewer joins than one clip per
  caption. `CT_SX_VOICE_MODE=clips` keeps one clip per caption.
- **Expression from a model of its own** (Settings › Voice › Expression tags, off by
  default, so the media team can try the voice both ways). A language model that is not the
  translator styles each clip for the speech model the moment it is cut, in that model's
  own markup: one delivery tag from the Expression list where a sentence begins
  (`[earnestly]`, `[reverently]`, …), a word or two in capitals where the sentence leans on
  it, an ellipsis where a weighty pause fits; most clips are left as they are. The words
  never change: an answer that alters a word, its order or its punctuation, or styles more
  than that, is turned away and the clip is read plainly. A quick tag, asked when the
  sentence's first words arrive, stands in when the styling is not back in time. Claude
  Haiku 5.5, about $0.30 an hour of preaching (measured) and 1.8-2.5 s a clip; so that the
  clips have that time, the voice sits `CT_VOICE_STYLE_S` (1.5 s) further behind the
  preacher while the setting is on. Without an
  Anthropic key, Luna (gpt-6-luna) does the same with the same prompts. A slow or failed
  call means a plainer clip, never a held voice. The translation prompt is untouched.
  `CT_VOICE_DIRECTOR_MODEL` names another Claude model; `CT_VOICE_DIRECTOR=off` removes the
  setting.
- **Pronouns for God get their capital letter.** The Decision Router also asks
  whether a caption's translation has a pronoun for God, Christ or the Spirit in
  lower case ("that he may pour out his grace", "God raised him from the dead").
  If it does, the line goes to the translator, which now capitalises them in English
  (He, Him, His; You, Your in prayer) as it already did in Romanian. On the
  2026-11-15 services this caught 17 of the 18 such lines picked out by hand, and
  would have sent about 4% more lines to the translator. `CT_ROUTER_PRONOUN` sets
  the bar (default 0.5; 0.7 sends about half as many lines and catches about two
  in three; 0 turns it off). It is asked only for captions in a language that
  capitalises them (see below). The session record shows each line's `pronoun`
  score.
- **Quotation marks are checked one caption later.** The recogniser opens a
  quotation at every "X spune:", and it often closes it one to four captions late,
  after the preacher has gone back to his own words. While a quotation is open on
  the wall, Luna is now asked as each new caption goes up whether it is still the
  quoted words. If it isn't, the closing mark goes on the caption before, and the
  late one is dropped. Only the two newest captions are touched. On the 2026-11-15
  services, of 13 misplaced quotations this would have put 5 right and cut 5 much
  shorter, and closed 1 of 126 correct ones a caption early. `CT_QUOTE_JUDGE`
  starts on `log`: it asks, and notes each answer in the session record (shown on
  the session page) without changing the wall, so a service can be checked first.
  `on` lets it move the marks, and `off` stops asking.

### Changed
- **The ProPresenter box can follow several Looks, separated by semicolons.**
  `CT_PROPRESENTER_LOOK=Speaking; Announcements` shows the follow-the-Mic box while
  the translation is on and either Look is live, and clears it on any other. With
  semicolons a Look's name may contain a comma; a list with no semicolon is still
  read as comma-separated, as before.
- **The clauses voice reads at one steady pace.** It used to read each late clip 5% or
  10% faster, and the drift ladder (1.1x past 4 s of audio waiting, 1.25x past 10 s, 1.4x
  past 16 s) applied on top. The ladder also fired inside any sentence longer than 4 s, since the
  voice's audio arrives 4-6 times faster than it plays, so over a whole service the voice
  changed speed about 18 times a minute and swung between pausing and hurrying about
  a thousand times. Now one pace follows how late sentences have been starting (quick
  to rise, slow to fall, from 1x to 1.3x), changes only where a sentence begins and by
  at least 0.05, and a sentence fed with over 15 s already waiting reads at 1.4x. Over
  both 15 November services, simulated whole (`validation/scripts/voice_pace_sim.py`):
  the same pauses, about a twelfth of the swings. The skip past 25 s waiting stays.
- **Settings › Voice › Sentence wait (6-12 s)** sets how far behind the preacher the
  voice speaks, for the clauses voice. Longer reads more whole sentences (at 12 s, 90%
  of sentences have their full stop on screen in time; at 6 s, 63%). With Expression
  tags on it waits at least 8 s, so each clip has time to be styled. Until it is moved,
  it follows the server's `CT_VOICE_DELAY_S` (12 s).
- **The voice sits 12 s behind the preacher (was 6 s) and waits for whole sentences.**
  The page holds every clip until `CT_VOICE_DELAY_S` after he began it anyway, so while
  that moment is still ahead the voice now waits for the full stop through commas and
  his pauses, instead of cutting whenever its own queue ran low. When the moment comes
  with no full stop, the clip goes at once up to its last comma. In the live logs of
  the 15 November services, 90% of sentences (73% of the words) reach the screen with
  their full stop within 12 s of his first word, against 63% (33%) within 6 s. On two
  minutes of the 29 March sermon: 5 clips of 20 end without a full stop (11 of 26 at
  6 s), and none has to be read faster to catch up (47 s of it at 6 s). Waiting for
  the next comma instead kept 2 more sentences whole but read 30 s faster, so the
  clip goes on time. A page that sends no due time keeps the old rule. The rest of a sentence cut
  at a comma follows straight on, instead of waiting for its own moment, when it is
  ready while the voice still speaks or within 1.5 s of it falling silent: the pauses
  of 0.4-3.7 s in the middle of those sentences fell to 0-0.4 s, still 12 s behind.
- **Expression tags can fix how the voice says a word.** The director may now list
  a word with a respelling for the voice (Job as "Jobe", a name it does not know, read
  or lead where the sentence decides, John 3:16 as "John three sixteen"). Only words
  in the clip, respelled in letters, up to four a clip; the wall keeps the caption's
  own spelling.
- **Expression tags no longer put the voice further behind.** `CT_VOICE_STYLE_S` is 0
  (was 1.5 s): at 12 s each clip already waits longer than Haiku takes to style it.
- **The header fits half a screen without breaking unevenly.** The ribbon stays one
  row and folds as the window narrows, a step at a time and only as far as it must:
  Speak, Project, Clear wall and Settings to their glyphs, then the Mic (Start
  listening reads Start), then Auto to A, then the language pair to its codes
  (HU → EN). It measures the real buttons, keeping 24 px spare, so no width spills a
  full-size button onto a second row; only with every step taken (below about 716 px)
  do the groups wrap, whole. The lights leave the name's line for one of their own,
  in smaller pills, when they would not fit beside it, and never break inside it
  above about 686 px. A resize refits from scratch; a change mid-service (Stop, a
  verse pill, the Voice light) can only fold further, so nothing flickers.
- **Swap and the Mic each share one split button with their Auto.** The left half
  does it by hand, the right half (Auto, glowing while it is on) hands it to Áron:
  following the speaker's language, or the Gates muting for songs and prayer. The
  rule is the same for both: doing it by hand turns Auto off, and only a tap on Auto
  turns it back on. For the Mic that is the old Manual, now shown as Auto unlit. For
  the direction it is new: a Swap used to be a correction Auto kept tracking from.
- **ElevenLabs stability defaults to 0.65** (was 0.5): a little steadier, rated
  "expression not too heavy" in the same listening.
- **The Decision Router's threshold is 0.2 again** (it was 0.3 from 2026-10-30).
  Replayed on the 2026-11-15 services, the lines scoring between 0.2 and 0.3 came
  back from the translator better 62 times and worse 11 times, mostly in Scripture
  wording and names ("goodness and mercy", Elimelech, Chemosh, Orpah). It sends
  about a third of a sermon's lines on instead of a fifth: more translator calls,
  and those lines show about a second later. `CT_ROUTER_THRESHOLD` sets it.
- **The translator's rules hold in every language, not only Romanian and English.**
  The prompt was written around a Romanian ⇄ English service, and several rules
  only named those two languages. Each rule now states the principle for any
  language, with the Romanian examples kept: every language's oaths, soft swear
  words and hesitation sounds; the target language's own punctuation (Spanish
  ¿…?, French « … », German „…“, Chinese 。) and number format (4 000, 4.000);
  capitals only in scripts that have them. On 80 lines from the 2026-11-15
  services, Romanian and English captions changed no more than they do between
  two runs of the same prompt.
- **Capitals for God follow each language's custom, the same in every caption.**
  English, Romanian, Polish, Russian, Ukrainian, Indonesian and Malay captions
  capitalise pronouns for God, Christ and the Spirit (each language's forms are
  named in the prompt). Every other language keeps them in lower case, always.
  Before, it was left to the model each time: French came out "Te" in one run and
  "te" in the next, and German and Spanish took English-style capitals. In three
  runs of 14 languages, every caption now follows its language's rule.
  `CT_DIVINE_CAPS` (language codes) changes the list for a church whose custom
  differs, e.g. a Dutch church reading the HSV.
- **The Decision Router names the languages it is judging.** Its questions said
  "a Romanian sermon translated into English" whatever was spoken. During
  2026-11-15's English sermon, that made it read English speech as Romanian. They
  now name each line's spoken and caption languages. Measured on the Router's
  2026-10-08 test sets: as good or better on each (bad Romanian lines caught 14 of
  14, was 13; fewer false alarms on idioms and mis-hears). On hand-made lines in
  other language pairs it caught 11 of 12 bad lines with no false alarms. On 600
  lines of the 2026-11-15 services it made the same call on 533, and sent 21.8% of
  them on instead of 24.3%.

### Fixed
- **Each language's own quotation marks on the wall.** The page rewrote every
  caption's quotation marks to English “…” (Romanian „…”). That replaced the
  translator's correct « … » in French, „…“ in German and 「…」 in Japanese.
  Captions in German, Czech, Slovak and Bulgarian now keep „…“; Polish and
  Hungarian „…”; French, Spanish, Italian, Catalan, Russian, Ukrainian, Greek and
  Norwegian « … »; Japanese and Traditional Chinese 「…」; the rest “…”. The voice
  still finds a sentence's end when it closes on one of them, or on 。！？.
- **The translator no longer opens or closes a quotation halfway through.** A line
  the Router sends on now keeps only the quotation marks that its source line has
  wherever a quotation carries on into another caption. The translator places marks
  by meaning, but it sees one caption, and the next one is usually Soniox's. On
  2026-11-15 it opened or closed a quotation mid-way four times, and once dropped
  the closing mark of a hymn verse, which then stayed open for 60 words. A quotation
  the translator opens and closes within one caption is left as it wrote it.

## [v2.23.0] — 2026-11-16

### Changed
- **The Mic button is Auto or Manual, and says which.** With Gate music or Gate
  prayer on, a chip beside the Mic reads **Auto** (the Gates move it) or **Manual**
  (you do). A click on the Mic, or key 1/2, sets it and goes Manual; it stays
  exactly as you left it until you tap **Auto** (or press 3). This replaces the
  pin of v2.21.1, which let go by itself once the Gates heard the same thing: it
  stopped an unmute from being muted again mid-song, but nobody could tell from the
  button when it would let go. Back on Auto, the Gates act on what they hear: a mute
  you placed becomes Gate music's, to end when it hears speech (with only Gate
  prayer on, Auto unmutes it, since nothing else would). If music or communal
  prayer is heard while the Mic is on and Manual, the chip pulses so the next song
  isn't let through. Each listening session starts on Auto. The session record
  notes each switch (`manual`, `auto`). The underline marks on the Mic are gone.

## [v2.22.0] — 2026-11-15

### Added
- **YouTube captions, live and for the replay.** Set `CT_YOUTUBE_CAPTION_URL` to the
  live stream's Captions Ingestion URL (YouTube Studio › Stream › Settings › Closed
  captions › Post captions to URL) and each finished caption in `CT_YOUTUBE_LANG`
  (default `en`) is posted live, once, stamped with when it was spoken. YouTube's own
  live auto-captions are English-only, so for a Romanian service this is the only live
  caption track. For the replay, **Settings › Wall › YouTube captions** downloads the
  lines as an `.srt` timed from when the stream started, ready to upload in YouTube
  Studio beside YouTube's auto-captions. Needs Normal latency and, as YouTube advises,
  a 30-60 s broadcast delay.
- **The spoken translation for the replay, as an extra YouTube audio language.** The
  **.mp3** button beside **.srt** builds one mp3 of the voice in `CT_YOUTUBE_LANG`,
  each sentence placed when it was voiced in the room, timed from when the stream
  started, with silent mp3 frames in between (no re-encoding, no extra software).
  Upload it in YouTube Studio › Languages as an audio track. Made from the recording
  buffer, so it needs Speak on and Rec not cleared since the service.
- **The session record says when the voice glitched, and why.** The log and
  events now note the voice running out of audio in the middle of a sentence
  (`voice_dry`, with how long), each speed-up to catch up (`voice_rate`), a skip
  ahead (`voice_skip`) and a fallback to per-sentence clips (`voice_fallback`), so
  a glitch heard in the service can be matched to its cause.

### Fixed
- **The room's voice no longer loses audio when its buffer fills.** If the
  browser's audio buffer reported itself full, the page freed space but dropped
  the slice that bounced and the next one too: a hole mid-sentence. It now retries
  the same slice once the space is freed; only if nothing can be freed is a slice
  let go, and the log says so.
- **No more clicks and dropouts between sentences of the ElevenLabs stream voice
  (v4, v4 Turbo) on the website's Listen.** The continuous voice was cut into
  sentence clips wherever the network cut its audio, often in the middle of an mp3
  frame. The room's player plays them as one stream, so it didn't matter there;
  but the website plays each sentence as its own clip, and so does the room after
  a fallback to per-sentence clips, and each clip then lost about 50 ms at its
  edges. Clips are now cut on whole frames: the stream is byte for byte the same,
  and a clip played alone loses nothing.
- **The website's Listen on iPhone: no more slight repeats between sentences, and it
  keeps going with the screen locked.** Three changes:
  - A segment's sentence clips are sent to the website as plain audio frames.
    Each sentence used to arrive as a complete mp3 with its own ID3 tag and a
    header giving that sentence's length; joined, the first header claimed the
    whole segment was one sentence long, and iPhone Safari, which trusts it, could
    seek back and repeat.
  - The website plays through two audio elements in turn, the next clip already
    loading while one plays, instead of swapping the source of the one that just
    ended, where iPhone Safari is least reliable.
  - While Listen is on, the website keeps fetching new captions when the page is
    hidden (screen locked, another app in front); it used to stop, so the voice
    ran out after the clips already queued.

  The website part ships in `web-captions.zip`: upload it to your host after the
  release.

## [v2.21.1] — 2026-11-15

### Fixed
- **Unmuting while a Gate is on no longer mutes again by itself.** A click on
  the Mic (or key 1/2) used to overrule Gate music or Gate prayer for the 5 s
  anti-strobe guard only: unmute for a pastor talking over the keyboard pad and
  five seconds later the gate muted again, and again, until the music stopped.
  The click now **pins** the Mic (solid underline instead of dotted): no
  detector moves it until every Gate that is on hears the same thing in the
  audio since the click, and then it hands back by itself. Unmuted in a song:
  the Gates take over again once they hear speech, so the next song still
  mutes. Muted before a song: Gate music takes the mute over once it hears the
  music, and ends it with the song. A mute for anything else now stays until
  you unmute (Gate music used to lift any mute after 5 s of speech). Pins and
  their release are in the session record.

### Changed
- **The music gate shuts about 2.5 s sooner at the start of a song and no longer
  lets go in the middle of one.** The release rule (two quiet windows end the
  hold) was too quick: on the 2026-11-10 service it turned five songs into 20
  mutes, and on 2026-11-03 seven into 17, each release letting the music
  through for the 5 s anti-strobe guard. It now takes four windows (about a
  second longer to open for speech after a song). A song also closes the gate
  at once when four windows in a row are at least 80 % music (about 2 s in,
  was about 4.5 s). Replayed on both services: music let through 60 → 23 s and
  46 → 29 s, mutes 20 → 5 and 17 → 8, speech muted 16 → 19 s and 7 → 12 s. The
  audio kept for the speaker's first words after a song is 3 s (was 2). The
  bench script `validation/scripts/music_detect_stress.py` had no fast
  release, so it now mirrors the page, and `--from-csv ... --sweep` compares
  settings without scoring the audio again.

## [v2.21.0] — 2026-11-10

### Changed
- **The ElevenLabs ear hears with Scribe v3 Live** (was Scribe v2 Realtime),
  released 2026-11-10 at the same price. On three sermon minutes it had a word in
  its reading 0.17-0.30 s after it was said (median; v2 0.54-0.63 s), so it is
  more often caught up when a sent-on mis-hearing waits for the ears.
- **The Attendant costs less to run.** At rest it calls Luna once a clause (the
  Router's cadence) instead of every 6 words: 35-42% fewer calls at rest on three
  sermons (`CT_VERSE_IDLE`). Sol is asked to name a passage only when Luna hears
  one being named, or straight away on a number (`CT_VERSE_READ_EARLY`). Around the
  readings of a replayed sermon that is ~$1.18 → ~$0.72 an hour. The cost box now
  prices Opus.
- **The Attendant names passages with Sol, and checks blind with Opus.** With an
  OpenAI key, Sol now names cited and quoted passages (Haiku with only an
  Anthropic key; `CT_VERSE_MODEL`). Opus does the rare blind check after a
  citation (`CT_VERSE_BLIND_MODEL`). On three replayed sermons, 26 of 62
  readings were picked up instead of 20.
- **The Attendant clears the screen within about 10 s of the speaker's last
  words read**, at once when he asks the congregation to sit down (the end of a
  formal reading), and brings the passage straight back if he goes on with it
  within a minute. A verse he names mid-reading ("Versetul 35.") now shows about
  2.5 s after he starts it, down from about 5-8 s.
- **The Attendant goes green only when the speaker brings the text into focus**:
  he names the verse and reads it ("Versetul 35. După
  ce…"), announces it ("să citim", "I will read"), or asks for it on the screen.
  A passage named in passing or quoted from memory stays amber, still followed
  verse by verse. Luna answers this in the call it already makes on each packet,
  in any language (`CT_VERSE_FOCUS`). On three replayed sermons, the time a
  verse showed with nothing being read fell from 122 s to about 50 s.
- **The Attendant follows a reading with the verses' text.** Once a passage is
  cited, its chapter comes from getBible (`CT_VERSE_BIBLE=cornilescu`, no key),
  or Luna recites the verses. The one Luna call on each packet then also says
  which verse he is at and whether he is still reading. The next verse shows a
  median 1.7 s after he begins it (p90 2.4 s), and Sol is hardly called.
  `CT_VERSE_TEXT=off` goes back to Sol tracking from memory.
- **The Attendant keeps up with the speaker.** On three replayed sermons the next
  verse now shows a median 2.3 s after he begins it, against 15 s before. The
  first verse of a cited reading shows in 2.8 s, against about 11 s.
  - **Draft words:** it reads Soniox's draft words in small packets (Soniox
    confirms a word ~4.7 s after it is spoken), with its model calls in parallel.
  - **Gate:** Luna's Decisions API (~0.13 s) puts it on **alert** when Scripture
    is coming. The pill then shows just the book glyph.
  - **Tracker:** Sol follows the reading verse by verse (`CT_VERSE_TRACK_MODEL`).
  - **The page** asks for news four times a second.

  `validation/results/2026-11-10-attendant-speed/`.

### Added
- **The Attendant: which Bible verse is in focus (experimental; Settings ›
  Wall › Attendant).** Models name the verse cited, alluded to or being read, in
  any language. No Bible text is kept; the only local data is how many verses
  each chapter has. It only reports: `GET /verse-feed`, an optional
  `CT_VERSE_WEBHOOK`, and a pill next to Ready on the operator page.
  - **Models:** a Luna gate on each chunk, then a reader that names the passage
    (now Sol; see Changed).
  - **States:** idle / armed / active `state` events tell a listener when to
    load a passage and when to show it. An aside pauses the active passage.
  - **References:** "ultimele 3 versete", and a chapter and verse whose book
    comes in the next chunk.
  - **Requests:** "dacă se poate afișa Geneza 26 cu 2" makes the passage active
    at once.
  - **Wrong citations:** a confident reading of another passage just after a
    citation wins ("in Galatians" for Ephesians), marked `corrected_from`.

  `validation/results/2026-11-09-verse-detector/`.

## [v2.20.0] — 2026-11-07

### Added
- **The ProPresenter box can wait for a Look.** With `CT_PROPRESENTER_FOLLOW_MIC=1`,
  set `CT_PROPRESENTER_LOOK` to the name (or uuid) of the audience Look that carries
  the translation box: Áron then shows the Message only while the translation is on
  **and** that Look is live, clears it when ProPresenter switches to another Look, and
  brings it back on switching back. Empty keeps the old behaviour (any Look). Needs
  ProPresenter 7.9 or later.
- **Gate prayer (Settings › Listen, Experimental).** It mutes the mic while the
  congregation prays aloud together, the same way Gate music mutes it for songs: the
  Soniox stream is closed, the Mic button reads Muted, and it reopens by itself when
  one voice is speaking again. Soniox latches onto the loudest voice in communal
  prayer and writes plausible but garbled text at normal confidence, and YAMNet calls
  it speech, so the detector reads the sound itself. It measures how deeply the
  loudness dips between syllables and how clean the pitch is, over 6 s; a room of
  voices smooths both out. It leans toward the speaker: a few words of a prayer may
  reach the wall, but one clear window stops a hold from starting, and a clear voice
  louder than the room ends one at once. On four prayers of one recorded service it
  held 9-44 s after each began and let go within about a second of the speaker
  returning; across five sermons it never held. What counts as too quiet to judge
  follows the feed's own level, so it behaves the same with the input 20 dB quieter or
  hotter. Tuned on one service so far: the diagnostics panel shows the live score, and
  the session record shows the switch and each change of mode.
  `validation/results/2026-11-04-prayer-gate/`, `validation/results/2026-11-05-prayer-snappy/`.
- **What the detectors hear, right of the level bar.** A small label reads **Speech**
  while listening, **Music** or **Prayer** in amber while that detector is muting the
  mic, and a faint **Music?** or **Prayer?** while one hears it without muting (its Gate
  is off, or it is still making sure). It has a fixed width, so nothing beside it moves.
  When both detectors hear something, music wins: the prayer gate never closes while
  the music detector hears music, and the music detector takes over a prayer hold.
- **Tongues gate.** A caption Soniox tags as a language nobody in the room speaks is kept
  off the wall, the voice and every output. The transcript still shows it, marked "(not a
  language of this service)". This is meant for speaking in tongues with no interpreter, which
  Soniox would otherwise write as made-up words for the translator to caption. The room's
  languages are the pair, or one-way the target plus the service's own language, which is
  learned from the captions that pass and remembered. It works on the translator path and
  on Soniox's own captions ("none, fast" and the Router). Played Māori (a language Soniox
  does not know) inside a Romanian sermon, Soniox wrote it as Swahili, Hebrew, Macedonian or
  Japanese at normal confidence, and every Māori line was held. Across all our recorded
  sermons and services, no line was held. A second check holds lines whose confidence is
  below anything a real service has produced. `CT_TONGUE_GATE=drop` (default), `watch` (log
  only) or `off`. `validation/results/2026-11-04-tongues-gate/`.

## [v2.19.0] — 2026-11-03

### Added
- **Recognizer menu (Settings › Listen): Soniox `stt-rt-v5` or `stt-rt-v6`.** v6 (released
  2026-11) mis-hears less (pooled word error 7.2% → 6.2% over 13 FLEURS languages, lower in
  11 of 15) and writes far fewer stray full stops (11–17% of its stops against v5's 43–49% in
  the sermons that had them), but every word reaches the screen about 0.35 s later, in every
  language tested. v5 stays the default; a running service restarts its stream on a change.
  The pick is saved and named in the session record. Measurements:
  `validation/results/2026-11-03-soniox-v6/`.

### Changed
- **A quotation ends where the preacher stops quoting.** When he quotes a few words of a
  verse and goes straight on with his own point ("when David says, "I confessed my sins…",
  he finds peace and freedom"), the translator now closes the quotation there instead of
  letting the transcriber's mark run on over his words. On lines quoted the way Soniox
  quotes them, gpt-6-sol and gpt-6.1-terra overran about half as often (16 to 9 in 152);
  claude-haiku-4-5 is unchanged. `validation/results/2026-11-03-quote-allusions/`.

### Fixed
- **The Decision Router's note can no longer reach the wall in any language.** On
  2026-11-01 an English sermon captioned into Romanian showed the Router's note to the
  translator, translated into Romanian, after a correct caption (1 line of 3,867). The
  earlier guard knew only the note's English words. Two changes, neither reading any
  language: on the OpenAI and xAI translators the note now travels as its own system
  message (gpt-6.1-terra copied it 20 times in 48 before, 0 in 48 after, and it helps as
  much); and on every translator a reply to a sent-on line that runs past twice the
  length of the line (or of Soniox's translation of it) is cut at the sentence that ends
  the caption, and one that still runs past the caption's sentences is dropped (the wall
  keeps Soniox's line).
- **A preacher talking about translation is no longer blanked.** "I cannot translate this
  word into Romanian…", "The source language of this text is Hebrew…", "Note: in some
  manuscripts…", "No translation is possible for this word" and "Please provide the full
  context before you judge…" were taken for a translator breaking role and dropped.
  Measurements: `validation/results/2026-11-03-clue-leak-any-language/`.

## [v2.18.3] — 2026-11-02

### Changed
- **The Message follows the Mic without the ProPresenter switch.** With
  `CT_PROPRESENTER_FOLLOW_MIC=1` the box is shown and cleared with the Mic whether or
  not **ProPresenter** is ticked in Settings › Wall; that switch only sends caption
  text, which this mode never does.
- **The box also clears in silence.** With the Mic on, `CT_PROPRESENTER_QUIET_S`
  seconds (default 10) without speech clear the Message, and the next speech brings
  it back. `0` keeps the box up through any silence.

## [v2.18.2] — 2026-11-02

### Added
- **The Message follows the Mic.** With `CT_PROPRESENTER_FOLLOW_MIC=1` the
  ProPresenter Message is the translation box itself (a web object in its theme
  carries the captions): Áron sends it no text, shows it when the translation turns
  on (Mic on while listening) and clears it when it turns off (Muted, by the
  operator or Gate music, or Stop). Once per change, never per caption.

### Removed
- **The Message on/off signal (`CT_PROPRESENTER_SIGNAL`)** and its fixed "."
  trigger: replaced by following the Mic above, which needs no placeholder text.

## [v2.18.1] — 2026-11-01

### Added
- **Start by itself before a service.** `church-translate.exe --autostart` opens
  the page as `/?autostart=1`, which turns **Web** captions on (when a relay is
  configured) and starts listening, as if the operator had pressed Start; the
  parameter is then taken off the address, so a reload doesn't start it again.
  `scripts/aron-schedule.ps1` sets up a Windows scheduled task that does this
  before each service (Sunday 9:10 and 17:40, Tuesday 18:40 by default); it does
  nothing when Áron is already running and always runs the newest exe. See
  `docs/scheduled-start.md`. The browser must already allow the microphone for
  the page (it does once the operator has started from it).

## [v2.18.0] — 2026-11-01

### Added
- **Áron for Linux.** Each release now carries
  `church-translate-linux-x86_64.tar.gz` for ordinary PCs and
  `church-translate-linux-arm64.tar.gz` for the Raspberry Pi 4/5 and other
  64-bit ARM machines, beside the Windows exe. Unpack and run
  `./church-translate`; the first run asks for the Soniox key in the terminal
  and saves it in a `.env` beside the program. Needs glibc 2.35 or newer
  (Ubuntu 22.04+, Debian 12+, 64-bit Raspberry Pi OS Bookworm+, Fedora 36+).
  The release also carries `SHA256SUMS` to check any download against.
- **Áron is open source.** The full source is on the
  [`source`](https://github.com/seekeroftruth27/aron-translate/tree/source)
  branch of the public repo, now named `aron-translate`, one commit per
  version: run it from source on Linux, macOS or Windows with Python 3.9+, and
  send issues and pull requests.
- **The service survives the operator page closing.** Closing the page, a
  crash or a switch to another browser no longer costs the service its
  settings, its last state or its transcript:
  - **Settings follow the server.** They are saved on the server too
    (`operator-settings.json` beside the recordings), so a different browser, a
    private window or a cleared cache opens on your settings instead of the
    defaults, and the projector no longer receives the defaults the moment such
    a page opens. They survive a server restart; the newest change wins.
  - **The last state is saved on the way out.** A closing page sends the
    session record's latest rows, a caption still being translated included.
    If the browser crashes, is force-quit or the computer sleeps, the server
    notices the audio stream drop without a Stop and, when no page is back
    within 30 s, saves the recording and the session record itself.
  - **A reopened page resumes the service.** Within 20 minutes of the page
    leaving, the Original and Translation columns are refilled and the session
    record carries on as the same service, under a note "Resumed the service
    from …" with **Start fresh**. A second tab opened beside a page that is
    still running starts on its own.
- **First run of the exe makes its `.env`.** With no Soniox key and no `.env`
  beside it, the exe writes a starter `.env` (placeholders blanked) and opens it
  in Notepad, then carries on when Notepad closes; a `.env` still without the
  key opens again on the next start.

### Fixed
- **Running from source with `.env.example` copied as it is no longer stops at
  start.** Its blank `CT_HEARS_FIRST_S=` line raised an error before the server
  came up; a blank value now means the default.
- **The projector no longer slices its top line in a fixed-size box**
  (`CT_PROJECTOR_H` / `CT_PROJECTOR_MAX_H_PX`, e.g. a ProPresenter or livestream
  lower third). Pressing "2 lines" raises the text to 115%, and in a box sized
  for the standard text the box's top edge cut the oldest line through its
  letters; a line that no longer fits now leaves like any other old line. At
  3 lines nothing changes.
- **`CT_PROJECTOR_LINES` of 1, 4 or 5 is no longer overridden.** The Lines
  control rounded it to 2 or 3 and sent that to every projector; it now gets a
  stop of its own beside 2 and 3.

### Changed
- The quick start guide and QUICKSTART.md say what happens when the page
  closes mid-service and what comes back on reopening, and the troubleshooting
  covers a greyed-out Model menu caused by a `.env` left in an old folder or an
  empty Windows environment variable of the same name.

## [v2.17.0] — 2026-10-31

### Changed
- **A new look for the operator page.** Night blue and gold, as on the website.
  Across the top, a light for each link in the pipe: Mic, Soniox, the Decision
  Router, the translator (with its prompt-cache ring), the voice, the projector,
  and Web while web captions are on. Grey is idle, green working, orange worth
  a look, red broken; each light's tooltip has its stage's state and timings,
  and a translator falling behind shows its backlog on its light. Then the
  estimated spend, Download, Diagnostics, Help and light/dark.
- **One row of controls** for a service: Start/Stop, the languages, **Mic**,
  **Speak**, Project, Clear wall and **Settings**. Mic replaces the
  Speaking/Music indicator: it mutes the pipeline for music, and Gate music
  presses it by itself (keys 1 and 2 still work). Keyboard shortcuts are in
  the tooltips.
- **Settings in one drawer** (Listen, Translate, Wall, Voice) instead of the
  three stage panels, with a short note under each setting. Under the
  controls, a small level meter and what Pace, Voice and Wall are set to;
  each opens Settings at its section.
- **The Router is now the Decision Router**, and sits under the Model. Its
  doubt threshold is `CT_ROUTER_THRESHOLD` in `.env` (the slider is gone),
  default **0.3**.
- **The voice is one menu**: Soniox v2, ElevenLabs v4 or ElevenLabs v4 Turbo.
  Stream (on), Expression (off), Stability (50%) and Tighten pauses (on) moved
  to `.env` (`CT_EL_STREAM`, `CT_EL_EXPRESSION`, `CT_EL_STABILITY`,
  `CT_SX_TIGHTEN`). Prices are on the website now, not in the menu.
- **Wall text size follows the lines**: 3 lines is the standard size, 2 lines a
  little larger. The size menu is gone.
- Pace offers Pronto, Moderato and Lento; a saved Soniox stop opens as Pronto.
- gemini-3.6-flash + audio left the Model menu; `CT_GEMINI_AUDIO=1` brings it back.
- The Wait for ears slider is gone; `CT_EAR_WAIT_MS` (default 0.7 s) sets it.
- The quick start guide shows the new layout.

### Fixed
- **The Decision Router's clue no longer reaches the screen.** A model that
  copied the clue sent with a doubted line (Soniox's English and why it was
  doubted) into its reply had it shown, spoken and published; the clue is now
  cut out first, on every model, and the cut is logged in Diagnostics and the
  session record.
- The translator's light now follows the Decision Router's calls.

## [v2.16.0] — 2026-10-27

### Added
- **Projector text menus: lines and size.** Two new menus set how many lines
  the wall keeps (2 or 3) and the text size (85-130% of the screen's
  default). They travel with the Wall pace, so a projector on another machine
  follows them, and a lower line count retires the extra lines at once.
  `CT_PROJECTOR_LINES` sets the default. The five projector menus now sit in
  an even two-column grid.
- **Signed Windows exe.** The release build signs `church-translate.exe` with
  Azure Artifact Signing, so Windows names the publisher instead of warning
  "Unknown publisher" (SmartScreen still builds reputation as the signed exe
  is downloaded). Setup and the variables it needs: `docs/code-signing.md`;
  without them a build stays unsigned.
- **Stream voice** (ElevenLabs v4 and v4 Turbo, a box beside Expression): the
  whole service is read as one continuous speech over one open connection,
  instead of one clip per caption. Captions are about five words, and as
  separate clips each started and ended like its own little speech, with a
  breath and the same falling tone every time. Replayed at the real timing of
  20 captions from a service, it speaks about 0.3 s later than separate clips
  (median 2.1 s against 1.8 s from caption to voice). While the voice runs
  behind the captions, sentences are held for the next caption, so the voice
  reads them with more of what follows (the room is still hearing older audio,
  so the wait costs nothing). Stability does not apply in this mode.
- **gpt-6.1-terra (fast tier) in the Model picker** (`gpt-6.1-terra-fast`):
  OpenAI's new model, released 2026-10-26, on the fast tier with reasoning off. It
  matches gpt-6-sol on Romanian idioms and on repairing mis-heard words at
  half the price (about what Sol costs on the standard tier), and is about
  0.1 s slower to the first word than Sol on the fast tier. It captions
  **145 languages** (127 naturally), measured the same way as gpt-6-sol:
  5 fewer than Sol (Chuukese, Hakha Chin, Dhivehi, Kachin, Marshallese and
  K'iche' are Sol only), one more (Asturian).
- **gpt-6.1-terra on the standard tier** too, beside the fast tier: the
  same model at half the price, a little slower to the first word.

### Changed
- The "Send on at" slider is now called **Router threshold**.


## [v2.15.0] — 2026-10-25

### Added
- **Captions in up to 150 languages.** The language menu is no longer the 29
  every voice could speak. What a Model can caption was measured on a real
  sermon passage, judged by two other model families: gpt-6-sol writes 150
  languages (138 naturally, among them S'gaw Karen, Hmong, Burmese, Amharic,
  Tigrinya, Haitian Creole, Tok Pisin), gemini-3.5-flash-lite 126,
  claude-haiku-4-5 62, and "none, fast"
  all 60 Soniox hears. A Model not yet measured keeps the 29.
- **The menu says what each language gets**: languages the chosen Model cannot
  write are greyed under "With another Model", naming the ones that can;
  an asterisk marks a language Soniox does not translate into ("* Target not
  supported by Soniox translation: use a more capable Model"), which is also
  one-way (no bilingual pair, no Router); **no voice** marks one the chosen voice
  cannot speak (it is captioned and not spoken). A search box finds a language.
- A Model that cannot write the picked language is greyed in the Model menu.
- **Wall typing at 6, 7, 8 and 9 words a second**, between 5 and 10.

### Changed
- "Chinese" is now **Chinese (Simplified)**, beside **Chinese (Traditional)**.


## [v2.14.0] — 2026-10-25

### Added
- **Web captions carry their source and timing, for a website's video archive.**
  Each caption sent to the relay now also carries the words it translates
  (`src`) and when the first of them was spoken (`t`, epoch ms). Seam fixes and
  hand edits keep both. A website can line a service's recording up with them,
  for a better transcript of the original language and subtitles from the live
  translation.
- **The relay keeps the whole service.** Its store still holds only the last
  `MAX_SEGS` lines for viewers, but every line, and every later fix of one, is
  also appended to `archive/live/<epoch>.jsonl` (inside the protected archive
  folder). **Clear** moves it into the service's archive folder as
  `transcript.jsonl`, so an archived service is no longer cut to its last 200
  lines.

### Changed
- **`feed.php` leaves `src` and `t` out**, so phone viewers don't download the
  source text on every poll.

Update `publish.php` and `feed.php` on the host to use these.

## [v2.13.0] — 2026-10-22

### Added
- **Web captions carry their language.** Each caption sent to the website relay
  now says which language it was translated into (`"lang": "ro"`, `"en"`), and
  the relay (`web/captions/publish.php`) stores it with the line. A bilingual
  website can show each of its language versions only its own captions, e.g.
  the Romanian translation of an English speaker on the Romanian pages and the
  English translation of a Romanian speaker on the English ones. Seam fixes and
  hand edits keep the line's language. Viewers that ignore the field work as
  before; update `publish.php` on the host to store it.
- **Router "Send on at" slider** (default 30%, was a fixed 50%): how doubtful a
  Soniox line must be before it is translated again. At 30% about a quarter of
  a sermon's lines are sent on, the extra ones mostly literal Scripture.
- **gpt-6-sol on the standard tier** in the Model menu: half the fast tier's
  price, about a quarter of a second slower a caption.

### Changed
- **Fewer stray full stops mid-sentence.** Soniox's endpoint is fixed at 3 s
  instead of following the Pace's pause; at 1.3 s it closed a sentence at
  nearly every breath. Stray full stops dropped from about 26 to 5 on a
  measured stretch, with no added delay at the median.
- **Soniox's own translation drops hesitations** ("Uh, he comes…").
- **The seam rule** (drop a full stop the next caption continues) now also runs
  on Router captions, and **quotation marks** are balanced across captions on
  every path: one style per language, stray closers dropped, an opener left
  unclosed after 60 words taken back out.
- **The punctuation watchdog waits for 40 unpunctuated words** (was 30), since
  the longer endpoint makes healthy runs longer.
- **The glossary keeps only the names.** The idioms and regional words are
  dropped: today's translators know them unaided. About 1,000 tokens off every
  translator call; prompt caching is unaffected.
- **Sonnet 5.5 runs with thinking off** by default: no better at low effort on
  a new context battery, no faster, and it once left a caption blank.

### Fixed
- **Bilingual services: lines no longer go out untranslated after a language
  switch.** The direction is now judged from each packet's own words,
  tentative ones included; before, most packets arrived with no language and
  kept the old direction. On two replayed windows of a real service, wrong-way
  lines went from 1 and 4 to 0.
- **No coarse idioms on the church screen.** A clean source is no longer turned
  into a soft swear ("don't give a damn"); Scripture's judgment language
  (damnation, condemned, hell) keeps its full weight.

## [v2.12.1] — 2026-10-18

### Fixed
- **Captions after a song no longer start mid-sentence.** The music gate now
  reopens after about 1–1.5 s of speech instead of ~4.5 s, and the last 2 s of
  audio heard while it was closed is sent first when it reopens, so the
  speaker's opening words are transcribed. On the eight song-to-speech moments
  of a real service, every first caption now starts a sentence or more earlier.
- **An extra ear running behind no longer feeds the translator the previous
  line.** A reading that matches an earlier line better than the current one
  is dropped. On a real service this removed about ten wrong captions (a
  "foolish" turned into "wise", a lost "not") and changed no correct one.
- **Soniox is reconnected when it stops punctuating.** A long-running stream
  can stop adding punctuation for the rest of a service, which leaves nothing
  to cut captions on and doubles the delay on the wall. After 30 words with no
  punctuation the stream is finalized and reopened; no words are lost across
  the switch.
- **A dropped Soniox connection no longer loses what was said meanwhile.** The
  last 20 s of audio is kept, and anything not yet transcribed is sent again on
  the new connection.

### Changed
- **Auto-standby after 3 hours idle instead of 10 minutes.** A long choir set
  had stopped listening in the middle of a service.

## [v2.12.0] — 2026-10-12

### Added
- **The session record, for looking back after a service.** From the first
  Start Listening the page keeps a record and the server writes it to
  `recordings/session-<date>_<time>/` (`session.json` + `session.html`) every
  few seconds: the settings at the start and every change after, with its time
  and old/new value; listening on/off, service mode and Clear; the model ids
  in use (Soniox STT, each extra ear's model, the Router's model, translator
  default, hearing fallback, pins, latency, usage, spend); and every row with
  its seal time, source language, each extra ear's reading (marked where the
  translator was given it), who translated it (Soniox or the model id), the
  Router's reason, scores and check time, Soniox's English when a model
  replaced it, the translator's voice tag, prompt-cache use, hand edits,
  errors, and spoken → shown time. Clear empties the screen, not the record.
  `session.html` opens from disk with filters (Router rows, model rows, ears,
  edits, errors) and the settings changes in line. **⭳ HTML** now downloads
  that page, and a speech recording's save and `.zip` carry both files.
  `CT_SESSION_SAVE=0` keeps it off disk. Each extra ear now names its model.

## [v2.11.3] — 2026-10-11

### Changed
- **Public releases-only distribution.** The Windows build now ships from a
  dedicated public repo as a GitHub Release — the exe plus a `web-captions.zip`
  for the optional phone-caption relay. The release flow gained a privacy gate
  and a public-mirror step. Internal developer comments and changelog notes that
  named test-sermon speakers were generalized; no functional change to the app.

## [v2.11.2] — 2026-10-10

### Changed
- **A Help button at the right end of the top bar opens the quick start guide** (`QUICKSTART.pdf`,
  served at `/help` and bundled in the Windows build). The **A+** large-captions
  button is removed for now to make room.
- **The quick start guide leads with the single .exe**, which needs no Python:
  put it in a folder with a one-line `.env` beside it. Python 3.12 is only for
  running from the source folder (`Start Church Translate.bat`). `deploy.py`'s
  generated DEPLOY.md now lists Soniox as the only required key.
- **The guide shows what `.env` looks like**: a drawn Notepad window with
  made-up keys (name, `=`, key; a blank line means off) and the Save-as
  settings, after an explanation of what the file is and why it stays private.

### Fixed
- **A `.env` saved by Notepad with a byte-order mark lost its first key**: the
  mark glued itself to the key's name, so `SONIOX_API_KEY` was never found.
  The server and the launcher now read the file as `utf-8-sig`, and the exe's
  launcher also finds a file Notepad saved as `.env.txt`.

## [v2.11.1] — 2026-10-10

### Added
- **Cost box** (top right): this run's estimated spend across every API, with a
  per-API breakdown on hover. Token counts come from each provider's own usage
  block (translators and the Router); Soniox audio, voice characters and ear
  audio are what was sent. List prices live in `config/prices.json`
  (`scripts/costs.py`). Checked live: a cached `gpt-6-sol-fast` caption reads
  ~5.3K of its ~5.3K prompt tokens from cache (~$0.002 a caption), and the
  Router's sent-on calls stay cached too.
- **Quick start guide**, `QUICKSTART.pdf` at the top of the folder: a
  seven-page tutorial with screenshots for someone who has never seen the app,
  from getting a Soniox key to the Router, ears, costs and troubleshooting
  (source and screenshot script in `docs/quickstart/`).

### Changed
- **A Soniox key alone works out of the box.** A model whose provider has no key
  is greyed out (Claude included), and a saved pick without one falls to the
  first model with a key, else to **none, fast**. The Windows launcher asks for
  the Soniox key first and lets every other key be skipped (it used to demand an
  Anthropic key); `launcher.py` likewise requires only `SONIOX_API_KEY`.
- **Tooltips are one line** (19,000 characters of them down to ~3,700); the
  measurements they carried live in README, QUICKSTART and `validation/`.
- README and QUICKSTART: the Router, extra ears, costs, the Pace word ranges,
  and which keys do what.
## [v2.11.0] — 2026-10-10

Minor-version milestone rolling up the Router, the extra ears, and the Pace
parser shipped across v2.10.17–v2.10.23, plus the ProPresenter ON/OFF signal
from v2.10.16. No new runtime behaviour of its own — it marks the feature set as
a release and brings the documentation (README, QUICKSTART) in line with it.

### Highlights since v2.10.16
- **The Router.** One translator (the Model menu's) does the captioning; a fast
  check reads each finished segment and only *sends on* the doubtful ones — a
  likely mis-hearing, a shaky translation, or a cuss word — for a closer look,
  keeping Soniox's own reading for the rest. Each caption carries a router chip
  and a who-translated label, and the check's latency shows in the STT panel and
  the Debug waterfall. The offensive-words check is narrowed to actual swearing
  (Bible/preaching language passes, ~24%→~16% of a sermon sent on). The whole
  check runs under one deadline (`CT_ROUTER_TIMEOUT_MS`, default 1200 ms); past
  it, Soniox's text stands. `CT_ROUTER_MODEL` can pin the checker separately.
- **Extra ears.** Up to three more realtime recognizers (ElevenLabs, OpenAI,
  Gemini Live) hear the same audio as *witnesses*. When the Router sends a
  segment on as a likely mis-hearing, each ear's reading of those words goes to
  the translator as a clue; that segment waits briefly — until each ear has the
  last word and one past it, at most `CT_EAR_WAIT_MS` after the seal (default
  700 ms; a **Wait for ears** slider). 20→26 of 27 meaning-changing sermon
  mis-hears corrected at +0.7 s, no harm on controls; the normal pipeline never
  waits. Gemini Live hands over cleanly at its ~10-min session limit; ear
  readings show under their row once final, never mid-word; numbers align as
  words. `CT_EARS=0` hides and disables them all.
- **Pace is the parser.** The classifier cut is the only rule and each Pace stop
  is a word range over it (Pronto ~3–7, Moderato 7–10, Lento 10–14), plus a
  far-left **Soniox** stop that cuts on Soniox's punctuation alone. The
  experimental Cut rule menu is gone (candidates stay replayable in the lab).
  English function words no longer trigger an unmarked cut.
- **ProPresenter box ON/OFF signal** (`CT_PROPRESENTER_SIGNAL`). The Message can
  drive a prop/layer's visibility instead of carrying caption text, firing once
  per on/off edge.

### Changed
- Documentation (README, QUICKSTART) updated for all of the above: a new
  "Catching mis-hears — the Router and extra ears" section, Pace-as-parser
  throughout, every Cut rule menu reference removed, and the cut-rule roadmap
  item closed.

## [v2.10.23] — 2026-10-10

### Fixed
- **The parser no longer cuts English after "the", "of", "my", "will"…** The
  classifier's vocabulary is Romanian, and it learned to hold off after de, la,
  pe, o, un, but not after their English counterparts. On an English sermon
  (15 min, every cut hand-graded) Moderato and Lento cut clean
  only 89.8% and 91.2% ("on my | face", "you will | stretch") against ~97% on
  Romanian. It now never cuts at an unmarked gap after a `NO_END` word or an
  English auxiliary, modal, subject pronoun, "that" or "this": Pronto /
  Moderato / Lento 96.5 / 89.8 / 91.2% -> 99.1 / 93.0 / 95.3%. Romanian is
  unchanged, and so are piece sizes and latency.
  `validation/results/2026-10-10-english-pace/`.

### Added
- **A "Soniox" stop at the left of the Pace bar**: cut on Soniox's punctuation
  alone (the Pace rule, no classifier), for a speaker Soniox punctuates well.
  English sermon, hand-graded: every cut clean, 8 words a piece, 1.86 / 4.36 s
  to the translator (classifier Pronto 99.1% with the fix above, 7 words,
  1.74 / 3.99 s). Romanian: 96.7% clean, 7 words, 1.59 / 3.37 s, the same as
  Pronto. On a speaker Soniox leaves unpunctuated, pieces run long (up to 24
  words). A saved Pace moves one stop to the right, so it stays the same stop.

## [v2.10.22] — 2026-10-10

### Changed
- **The Pace bar is the parser; the Cut rule menu is gone.** The classifier cut
  (the old menu's Default) is the only rule, and each Pace stop is now a word
  range for it: Pronto about 3-7 words a piece, Moderato 7-10, Lento 10-14 (a
  minimum, then a bar that drops word by word, and a firm cut at 18 / 16 / 21
  words at the best gap so far). Before, the classifier ran with fixed numbers
  and all three stops cut the same pieces (median 6 words on the first sermon,
  8 on the second). Replayed on both sermons: median 6 / 9 / 13 words, about 90% of
  cuts where an interpreter would cut at every stop (unchanged), 1.5 / 2.0 /
  2.6 s median to the translator on the first. Hard caps at the edge of each range
  hit it more often but cut clean only 78-86%. Without the classifier weights
  the assembler falls back to the punctuation rule.
  `validation/results/2026-10-10-pace-words/`.
- A pause no longer ships a piece shorter than the stop's minimum.
- **Wait for ears** is greyed out unless the Router is on (only the Router's
  sent-on segments ever wait).
- Removed from the menu with it: Soniox segments, Soniox segments + classifier
  (they remain replayable in the lab harness).

## [v2.10.21] — 2026-10-10

### Fixed
- **An ear's reading is no longer taken as whole while it is still cut off
  mid-word.** An ear counted as done once any two letters of the packet's last
  word showed up, so an ElevenLabs partial like "Domnului Iis" (for "Domnului
  Iisus Hristos") or "un princip" went to the translator at the seal, unmarked,
  and the Wait for ears slider never came into play. In 26-32% of packets the
  reading sent at a 1.5 s cap was not the ear's settled one (OpenAI live 14%).
  An ear is now done once it has the last word *and a word past it*
  (`witness_align.packet_state`). A stretch short of that goes without "…" only
  if it reaches the last word and has stood unchanged 0.4 s (a pause, or the end
  of the wait).
- **Numbers line up.** Soniox writes "versetul 8", "100%", the ears "versetul
  opt", "sută la sută"; those packets never lined up to their end, so the wait
  ran to its cap and the reading went with "…". Digits are now compared as
  Romanian words (0-9999, "%" as "la sută").
- Whole sermon replay (6vj8kywk4pQ, 1,842 packets, 27 real mis-hears; any ear
  holding the right word): 23 -> 25 at a 0.7 s cap; 1.0 s and 1.5 s held it no
  more often (24). Translator end to end (gpt-6-sol-fast, 0.7 s): one more
  mis-hear right ("Nu lași morții…", 4 of 5 reruns vs 0), the rest the same.
  The wait on a "misheard" send now mostly runs to the cap (median 0.4 -> 0.7
  s). **Set Wait for ears back to 0.7 s** if it was raised.
  `validation/results/2026-10-10-ear-done/`.

## [v2.10.20] — 2026-10-09

### Changed
- **Gemini Live hands over to a new session instead of being cut off.**
  Gemini ends a Live session at ~10 minutes and says so 50 s ahead (`goAway`,
  measured on the 2026-10-09 sermon: at 540 s, cut at ~590 s with a 1008, then a
  ~1 s reconnect). The ear now opens the next session as soon as the warning
  comes, moves the audio over at the next packet seal (no word split between
  sessions), tells the old one no more audio follows and closes it after a 3 s
  grace in which it delivers its last words. Generic in `ears.Ear`
  (`handover`, `end_audio()`); only Gemini asks for it today.
- **The extra ears' text no longer streams on the page.** Each ear's reading of
  a row appears under it once final (the ear has reached the row's last word);
  the live line, the "…" placeholders and the server's per-partial relay of
  every ear's running text (a websocket message per partial, beside Soniox's)
  are gone. A row sent on by the Router still shows exactly what the
  translator was given, tagged "sent".

### Fixed
- `wet_ink_harness.js` stubs `selectedEars()`: every scenario had failed since
  the ears' packet code started asking which ears are ticked (now 19 clean, 4
  known limits).

## [v2.10.19] — 2026-10-09

### Changed
- **The Router's offensive-words check is narrowed to cuss words.** It used to
  send on anything remotely offensive or sensitive, Bible words included -- 148
  of 1,842 segments (8%) of a sermon on Lucifer and pride, none of them a cuss
  word. It now asks about swear words, expletives ("damn", "what the hell"),
  vulgarity and slurs, with Bible and preaching words named as fine. On the
  2026-10-08 profanity set: 8 of 8 cuss lines still flagged, 0 of 10
  Bible-language lines (the broad check flagged all 18); on the sermon: 0 of
  the 148, 0 of 200 others. Segments sent on: 23.8% -> 15.7% of the sermon.
  It still catches 23 of its 27 real mis-hears (was 24; the one lost had only
  been sent on for the word "naked").
- **Wait for ears is a slider** (Extra ears row, 0-1.5 s, default the server's
  `CT_EAR_WAIT_MS`), greyed out while no ear is ticked, and saved with the other
  settings. **Only a segment the Router sends on as a likely mis-hearing waits**:
  every case the wait helped on the sermon was one; a segment sent on for a bad
  translation or a cuss word takes the ears' readings as they stand.

### Not built
- A "two of three ears agree against Soniox" Router trigger: read when the
  Router's check returns, it added 105 segments sent on (+5.7%) for one more
  mis-hear (`validation/scripts/ear_sermon_consensus.py`).

## [v2.10.18] — 2026-10-09

### Changed
- **A segment the Router sends on waits (briefly) for the extra ears.** Its
  translation used to take each ear's reading as it stood the moment the check
  came back (~0.15 s after the seal), often before the ear had heard the word
  that mattered. `/translate` now takes `ear_wait_ms` -- sent by the page for
  the Router's sent-on segments only -- and waits until each ear has reached the
  segment's last word, at most `CT_EAR_WAIT_MS` (default 700) after the seal,
  then lines up any ear still short once more on its newest text. Measured on a
  whole 82-minute sermon (27 meaning-changing Soniox mis-hears, gpt-6-sol-fast):
  20 right without ears, 21 with all three ears as of +0.15 s, 25 at +0.4 s, 26
  at +0.7 s; no harm on 50 control segments. Live: waits of 0.00-0.57 s. The
  normal pipeline is unchanged (it never waits).
- The packet threads re-align each ear every 0.2 s, or four times as long as
  its last alignment took (was a flat 0.4 s): prompt for ~5-word Router
  packets, light for long rows.

### Added
- `validation/results/2026-10-09-ear-sermon/`: which extra ears complement
  Soniox on a whole sermon. Gemini Live is the strongest ear (16 of 27 at
  +0.4 s, 20 at +1 s) and the least noisy; ElevenLabs and OpenAI add the rest
  (all three: 25 at +0.7 s). Committing ears at each seal makes all of them
  worse, which also rules out timestamp alignment (only committed ElevenLabs
  gives word times). The Router already sends on 24 of the 27.

## [v2.10.17] — 2026-10-09

### Fixed
- **Router context no longer overwrites a later segment.** A sent-on
  segment's new English replaced whatever was last in the Router's context
  when its translation came back -- by then usually a later segment -- so that
  segment vanished from the context and the sent-on one appeared twice. Each
  segment now updates its own entry.
- **`.env`: a blank value followed by a comment is blank.** `KEY=   # note`
  was read as `# note`, which on a copy of `.env.example` switched ProPresenter
  ON with the comment as its URL. The Windows launcher, `model_pins.py` and
  `deploy_captions.py` did not strip inline comments at all, and the launcher's
  values win over the server's -- so a filled-in `CT_PROPRESENTER_URL=... # ...`
  reached the server with the comment attached. All four readers now follow
  the same rule.
- **An abandoned `/translate` stops speaking.** When the page aborted a call
  (a stall before "final", the audio deadline after it), the voice worker went
  on synthesizing -- and recording -- the sentences it had been handed, a
  resend then spoke them again, and the worker thread never exited. It now
  stops after the chunk in progress (checked offline with a fake translator
  and voice: 9 chunks after an abort before, 1 now).
- **Extra ears:** the queued-audio count is updated under a lock (three
  threads touch it; a drifting count would make every packet seal throw away
  unsent audio), and the OpenAI ear's item list is guarded at a reconnect.
- **Router:** the two checks share one deadline instead of waiting for each
  in turn.

### Changed
- **Ear alignment costs a fraction of the CPU.** Lining an ear's text up with
  a packet skips windows that cannot beat the best so far (difflib's upper
  bounds), giving identical results on 1,500 random cases at 2.5-4x the speed
  on a Pi 5 (25-word packet: 185 -> 53 ms), and each ear is re-aligned at most
  every 0.4 s instead of 0.2 s. Three ears had been enough to keep a core busy
  under the GIL the Soniox relay shares.
- `.env.example` lists the seven settings the code read but it did not
  (`CT_ROUTER_MODEL`, `CT_SONIOX_MODEL`, `CT_EL_TTS_MODEL`, `CT_UNSURE_BELOW`,
  `CT_LOG_MT_INPUT`, `CT_PORT`, `CT_OPEN`).

## [v2.10.16] — 2026-10-07

### Added
- **The ProPresenter Message can now be a pure ON/OFF signal for the
  translation box, instead of carrying caption text.** With the web-object
  page (`/projector`) doing the actual on-screen captioning, the Message is
  free for a different job: set `CT_PROPRESENTER_SIGNAL=1` and Áron triggers
  it with a fixed `.` the moment the box should be showing, and **clears** it
  the moment it should be hidden -- ticking/unticking the **ProPresenter**
  toggle, or **Clear wall**. Whatever ProPresenter-side automation reacts to
  that (a prop/layer bound to the Message's active/cleared state, a macro's
  own Trigger/Clear actions) is wired up in ProPresenter itself; Áron only
  flips the flag. A local `ppOn` flag dedupes sends so the signal fires once
  per on/off edge, not once per caption -- unlike the old text-carrying path,
  which re-sent on every finalized caption because the content itself kept
  changing.
  Off by default (`CT_PROPRESENTER_SIGNAL=0`): without it the Message keeps
  carrying real caption text exactly as before, so the Message-only fallback
  path (no web object; the Message itself is the visible caption) is
  unaffected. Verified both modes offline (Node): signal mode sends exactly
  one trigger across a tick plus five captions and exactly one clear on
  untick; legacy mode still sends the real text on every caption, unchanged
  from before this existed.

## [v2.10.15] — 2026-10-07

### Changed
- **Docs: the ProPresenter web-object page is now the recommended path, the
  Message API the fallback.** README and `.env.example` led with the plain-text
  ProPresenter Message API and buried the `/projector` web-object page as an
  "Or:" alternative underneath -- backwards from which one actually works
  better in practice: the web object renders Áron's own page directly, so it
  gets the full typewriter reveal and dimmed-sentence highlighting that a
  Message (plain text only) can never show. Swapped the order in both files so
  the better path is what a new reader finds first; the Message API is still
  fully documented, now as the explicit fallback for a ProPresenter that can't
  host a web object. No functional change -- `CT_PROJECTOR_*` and
  `CT_PROPRESENTER_*` behave exactly as before.
- Fixed a stale `/#projector` URL (the old hash-route, from before the page
  became its own `/projector` endpoint) in a `.env.example` comment and in a
  `server.py` comment -- both now point at the real route.

### Changed
- Version bump from v2.10.13 to v2.10.14
- Built standalone Windows executable


## [v2.10.13] — 2026-10-02

### Changed
- Version bump from v2.10.12 to v2.10.13
- Built standalone Windows executable


## [v2.10.12] — 2026-09-30

### Changed
- Version bump from v2.10.11 to v2.10.12
- Built standalone Windows executable


## [v2.10.11] — 2026-09-26

### Changed
- Version bump from v2.10.10 to v2.10.11
- Built standalone Windows executable


## [v2.10.10] — 2026-09-24

### Changed
- Version bump from v2.10.9 to v2.10.10
- Built standalone Windows executable


## [Unreleased]

### Changed
- **The extra ears (ElevenLabs, Gemini Live, OpenAI live) are switched off.** Tried
  live, they trail Soniox and were not worth their cost. One server flag,
  `CT_EARS` (unset = off), is the whole switch: off, `/caps` lists no ears, so the
  page shows no ear checkboxes, no "Give it the ears' readings", no *Best* preset
  and no grey per-packet lines, and the stream and `/translate` ignore any ear
  fields a stale page sends. Nothing is removed (`scripts/ears.py`,
  `scripts/witness_align.py`, the per-packet slicing); `CT_EARS=1` brings it all
  back, with the operator's saved ear choices as they were. The Ears presets menu
  goes with them (it returns with `CT_EARS=1`).
- **"Translator hears the caption" is tied to gemini-3.6-flash.** Ticking it selects
  that model (the one measured to hear the caption) from whatever was chosen;
  choosing any other model unticks it, and a saved tick on another model is cleared
  on load. The box is greyed only when no `GEMINI_API_KEY` is set.

### Added
- **`claude-haiku-5-5` in the Model picker** (released 2026-10-07). Runs with
  thinking pinned off (sent explicitly) and without `temperature`, which it
  rejects. Measured the same hour against Haiku 4.5: 0.60 s to the first word
  against 0.43, 142/158 on the aided batteries against 145, 105/136 idioms
  unaided against 111 -- offered, not the default. Soniox's confidence hint is
  not sent to it (`NO_UNSURE_HINT`): it fell from 12 to 9 of 22 planted
  mis-hears with it and copied bracketed Romanian words into the English.
  `validation/results/2026-10-07-haiku-5-5/`.
- **Ears: what the translator gets, as three switches and three presets.** A new
  Ears row under the Model menu. *Translator hears the caption* sends Gemini
  models each caption's own audio (below). *Extra ears* (ElevenLabs Scribe v2
  Realtime, Gemini 3.5 Transcribe Live, OpenAI gpt-live-transcribe; each shown
  when its key is set) run beside Soniox on the same audio, through a queue that
  drops rather than waits, reconnecting on their own; their live text shows
  under Soniox's live line in the Original column. *Give it the ears' readings*
  sends the translator each ear's reading of the caption (lined up with it, and
  only once the ear has heard its last word, `scripts/witness_align.py`); the
  readings given stay under the source line. Soniox still decides the cuts, the
  timing and the text. Presets, as measured on 47 real mis-hears: **Best** --
  gemini-3.6-flash hears + ElevenLabs's reading, 44/42/43 fixed, no right word
  lost, ~1.1 s; **Repair** -- hears alone, 39-41; **Fastest** -- Soniox's text to
  gpt-6-sol (fast tier), 36-38, ~0.8 s. Readings to a translator that cannot
  hear gain 2-3 and lose 1-3 right words, so no preset does that. Providers are
  small classes in `scripts/ears.py`.
- **A translator that hears the caption** (the Ears row's switch; first built as a
  model option, `gemini-3.6-flash + hears the caption`, which a saved setting
  still maps to). Soniox still decides the cuts, the timing and the text; the
  server keeps the last 90 s of the audio it already relays to Soniox, and each
  caption goes to Gemini 3.6 Flash with its own stretch of audio (0.2 s before its
  first word to its last word, on Soniox's clock) and a note that the text may hold
  mis-heard words. Each stream has an id, so a caption is never paired with
  another stream's audio; no clip means the same model on the text alone. If
  Gemini has no first word within 2.5 s (`CT_HEARS_FIRST_S`) the caption goes to
  a text-only translator on another provider (`CT_HEARS_FALLBACK`, gpt-6-sol-fast
  by default). Lab: 41 of 47 real mis-hears against 35-36 for text alone;
  live test: Soniox's "În ziua de Ierusalim" came out "On the day of Pentecost"
  at 1.1 s (`validation/results/2026-10-07-three-witnesses/`). A longer audio
  window heard more in the lab but is not offered: with little history Gemini
  translated all 20 s onto one caption.
- **Soniox's confidence reaches the translator.** The page keeps each token's
  confidence and sends one score per word (its least confident token) with the
  segment. The server brackets words under 0.5 (`CT_UNSURE_BELOW`, 0 turns it
  off) in the current turn only, with one instruction: a bracketed word may be
  right or a mis-hear of a similar-sounding word; keep it if it fits. History,
  the replay guard and the recorder keep the plain text. On
  `validation/scripts/unsure_lab.py` (22 planted sound-alike mis-hears in real
  sermon segments) it raised Haiku 12 → 16, Sonnet 5.5 14 → 18, GPT-6 Luna
  10 → 14, and talked no model out of any of 16 low-scored words that were right
  (`validation/results/2026-10-05-confidence-hints/`).
- **`gpt-6-sol (fast tier)` in the Model picker** (`gpt-6-sol-fast`: gpt-6-sol,
  reasoning none, OpenAI's premium fast service tier). 0.8 s to the first word;
  20/22 of the planted mis-hears unaided, 21/22 with the hint, the best of the
  fast models.
- **Caption mark for thinking models.** Sonnet 5.5 (and the lab's Opus 5.5)
  open the caption with `⟫`, and anything before it is dropped and logged, after
  reasoning reached the wall in a service. It does not catch reasoning written
  after a first caption (seen once in 82 lab calls); gpt-6-sol at reasoning
  none showed neither.

### Changed
- The mis-hear prompt line no longer says "reason it out" (it now says "work out
  which"), since thinking models took it as an invitation to reason in the reply.
- **Translation prompt: a word that breaks the sentence is a slip.** New
  headed paragraph: when one transcribed word clashes with the grammar or
  plain sense of its sentence (wrong number/ending, or a near-sounding real
  word), translate what the speaker evidently said; claims, names, numbers
  and references that fit their sentence are never touched. Prompted by the
  communion "trupuri" and "before the Lady" (Domnul→doamnei) slips. Over
  131 cases × 4 samples: Sonnet 5.5 216/216 on the homophone battery,
  36/36 on English real-word slips (was 32), 0 broken controls (was 6);
  3.8 Flash clears every "Doamnei" fragment (was 12/16); neutral for Haiku
  and GPT-6 Luna, which still say "Lady" on a bare fragment. A broader
  "thought for thought" paragraph was tested and bought nothing.
  `validation/results/2026-10-04-*`.
- **ElevenLabs keeps a running context.** Each clip carries `previous_text`
  and the request ids of up to 3 earlier finished clips, so a caption cut
  mid-sentence continues the voice instead of starting cold. Restarts on a
  voice, model or language change or after 5 minutes of quiet; v3 refuses
  context and gets none; a refused context is retried without it. First byte
  +~10 ms (v4 Turbo). The input-streaming WebSocket was the other route, but
  it rejects v4 Turbo, v4 and v3.
- **Translation prompt: full stops where Soniox runs sentences together.**
  Inside a segment, a complete sentence that Soniox ran on with a comma now
  gets a full stop; the transcriber's false stops are still dropped, and the
  segment's end is still left open unless plainly finished. On the second sermon the
  wall's p90 sentence drops from 74 to 55 words with no rise in false stops;
  The first is unchanged; no added latency. Quotations are closed where the quoted
  words end. A separate LLM punctuation pass on Soniox's stream was tested
  and not used: accurate, but 3+ s later than Soniox's own periods. Details:
  `validation/results/2026-10-01-punctuation/`.
- **Model picker: `claude-sonnet-5-5` replaces `claude-sonnet-5`, `gpt-6-luna`
  replaces `gpt-5.2`.**
  - Sonnet 5.5 (effort low): 0.81 s to the first word, 1.06 s a caption, and
    the most unaided Romanian of any fast model (122/136 idioms).
  - Luna (effort none): 0.68 s / 0.79 s, 88% against GPT-5.2's 85%.
  - Haiku stays the default (0.51 s first word).
  - A saved pick of either old model opens as its successor, and the server
    still accepts both old ids.
  - Grok 4.7 (3.2 s first word) and the Cloudflare open models (35–55% of the
    idioms) were measured and are not offered.
  - Details: `validation/results/2026-10-01-fast-models/`; probe:
    `validation/scripts/fast_model_probe.py`.

### Added
- **none, fast is spoken.** With Speak on, Soniox's own translation is now
  voiced through a new `/speak-stream` route and the same ordered audio
  timeline as LLM captions (with Replay and website audio). Before, nothing
  was spoken in that mode.
- **Cut rule: Soniox segments + classifier** (experimental). The later of
  Default's cut and a Soniox segment end, keeping a Soniox end only where the
  source shows a mark or the classifier rates the gap >= 0.3. Replayed at Pronto
  through the page's code: 1.33 / 2.67 s median / p90 at 95.7% clean
  (Default 1.45 / 3.07 s, 96.8%; Soniox segments 1.30 / 2.39 s, 92.2%); the second sermon,
  whom Soniox barely punctuates, 2.22 / 4.87 s (Default 3.17 / 6.53 s; Soniox
  segments 1.44 / 3.01 s at about Default's quality, hand labels +-12 pt).
  Picking either Soniox rule mid-service reconnects Soniox with translation on.

### Removed
- **Live draft and Anchor to draft.** Soniox's grey provisional translation no
  longer reaches the projector, the networked projector, ProPresenter or the
  operator's transcript, so nothing on the wall rewords itself under the reader:
  each caption types out once, from the model, in whole words. Soniox is now
  asked to translate only when something reads it -- **none, fast**, where its
  translation is the caption, and the **Soniox segments** cut rules, which use
  only where each of its runs begins -- and never shows it provisionally (it
  adds Soniox cost, and with wet ink the draft bought no speed:
  `validation/results/2026-09-24-soniox-tradeoff/`, latency unchanged). Gone with
  it: the draft ledger, the draft→final morph, the projector's draft takeover,
  the "first ink" figure and `CT_DRAFT_MAX_RATIO`. Replays of the assembler and
  of **none, fast** produce identical output before and after. `/translate`
  still accepts a `draft` anchor for research scripts; the page never sends one.

### Added
- **Eleven v4 and v4 Turbo in the ElevenLabs Model menu** (`eleven_v4`,
  `eleven_v4_turbo`, released 2026-09-28): ElevenLabs' newest voices, 90+
  languages, closer clones, and another language spoken with a native accent
  rather than the speaker's. Both take Stability and Similarity only: the API
  accepts Style and Speed but ignores them (speed 0.7 and 1.2 gave clips of
  identical length), so those knobs hide while either is picked and the request
  carries just the two. $0.08 and $0.04/1k characters, both 72% off until
  12 Oct 2026.
- **Mic → wall latency, per word, in the Translation header.** It measures
  from a word being spoken (its Soniox audio end, the lab's per-word
  definition) to its translation being drawn on this machine's projector
  window. The projector sends back a receipt for each word it draws, so the
  typewriter and line hold are counted rather than modelled. The header shows
  p50 · p90 · avg over the last 2 minutes. Debug shows the same next to
  since-Clear figures and splits the total into mic → caption plus wall reveal,
  so the parts should add up. With Live draft on it adds **first ink**: the
  draft's words, where they came first. Words that were captioned but never
  drawn are counted as not shown. With no local projector open, the header
  falls back to mic → caption and labels it that way. Clear and Clear wall
  both reset the figures, and both first log the since-Clear summary.
- **Soniox translation gets a stage figure** (source final → its translation
  final). It shows in the MT box under "none, fast", which had no numbers
  before, and in Debug whenever the draft lane runs.

- **Cut rule menu: "Pace · no cut at the newest word" (`pacefix`).** At
  Pronto the run-on backstop could cut *inside* the word still arriving: the
  newest word's pause is the silence so far, not a real gap, so a cut landed
  mid-word ("se înf | înfumureze", "Dum | Dumnezeu"), 15 times in a
  37-minute sermon from a speaker Soniox barely punctuates. The entry bars
  that word from the backstop's paused cut: 15 splits → 0, mid-thought cuts
  51% → 44% (Opus-judged), +0.2 s median. It is a Pace override
  (`CUT_RULES.pacefix = {pace:{lastPaused:false}}`), so it needs no weights and
  is never greyed out. The 12-word `pro12` entry splits 27 words on the same
  sermon; the same guard takes it to 0.
  `validation/results/2026-09-22-pronto-runon/`.
- **"none, fast" in the Model menu: Soniox's own translation, one final segment
  at a time.** Soniox translates in segments of about five words and delivers
  each segment's translation in one message, so it goes on the wall the moment
  it lands, beside its own source, and never changes: no grey tentative words,
  no waiting for a sentence end. Replayed on a 40-minute sermon, per word from
  spoken to shown: median 1.28 s, p90 2.33 s (sentence captions under "none":
  4.36 / 7.93 s; Pronto + Haiku ~2.2 / ~4.2 s). The price is Soniox's
  translation: 2 of 21 Romanian idioms right against Haiku's 16.
  `validation/results/2026-09-24-soniox-tradeoff/`.

### Changed
- **v4 Turbo is the default ElevenLabs model** (was v2), in the page and for
  `CT_EL_TTS_MODEL`. Two minutes of a sermon run through the whole app
  (Soniox, Haiku, ElevenLabs; 33 identical sentences per model): speech reached
  the browser a median 1.03 s after dispatch against v2's 1.90 s (p90 1.39 vs
  2.31 s; v4 1.54 / 1.98 s), at half v2's price (a seventh until 12 Oct). It
  speaks the same text about 13% slower (111 s vs 97 s) and has no Speed
  setting. A browser that saved another model keeps it until the operator
  picks again.
- **ElevenLabs speaks from its streaming endpoint**, so a line starts playing
  while the rest is still being generated. First audio for a 115-character
  caption, measured from the Pi (before -> after): v4 Turbo 1.3 -> 0.25 s,
  v4 2.4 -> 0.7 s, v3 4.9 -> 0.65 s, flash 0.36 -> 0.19 s, v2 1.5 -> 1.5 s.
- The ElevenLabs Model menu shows today's rates: v2 and v3 $0.08/1k
  characters, flash and turbo v2.5 $0.04 (were $0.10 and $0.05).
- **A stuck translation is dropped instead of waited for.** A call used to hold
  the pipeline for up to 20 s before it was retried, up to four times, so one
  provider hang could freeze the wall for about 87 s. In a church a frozen wall
  is worse than a missing sentence.
  - **Stalled:** a call with no new text for 4 s is abandoned and sent once
    more, immediately. A stuck request usually answers fresh in under a second.
    If the resend stalls too, that batch is dropped and the next one goes.
  - **Worst case:** 8 s of still wall.
  - **Still streaming at 15 s:** dropped without a resend.
  - **Why 4 s:** on 977 recorded sermon calls, every call that was going to
    answer promptly showed its first text within 2.8 s. The only slower two
    took 7.8 s and 10.3 s, and those were stalls.
  - **Tested** in the page against a scripted model:
    - Stalls once: the caption landed 4.6 s after the unit was queued.
    - Stalls twice: dropped at 8.3 s, and the next sentence went 0.3 s later.
    - An abandoned attempt never reaches the model's context, even when it
      finishes on the server afterwards.
  - The operator's row shows "dropped so the captions keep moving". The log
    says `translator stalled (4.0s) — resending once` or `— dropped`.
- **Debug's "Mouth → audio" row is now "Unit end → audio".** It was always
  timed from when the unit's last token *arrived*, so it left out the STT lag
  and the wait of every word before the last. Mic → wall is the real
  mouth-to-room figure now.

### Removed
- **The slow "none" entry left the Model menu.** Of Soniox's two no-model
  entries only **none, fast** stays (1.3 s a word, final text only); **none**
  (tentative words in grey, captions at sentence ends, 4.4 s) was never the one
  to use live. A saved "none" opens as "none, fast". Its code stays, for
  `wet_ink_harness.js replay-native` and the soniox-tradeoff study.

### Fixed
- **The projector store only moves forward.** The page posts captions to the
  server store without waiting, and posts can overtake each other on the way.
  Under load, a sentence's last partial landed after its own final 1 time in
  300. The store kept the partial, so every projector reading the feed (remote
  ones and the local window's poll) trimmed the sentence back for good.
  - **The rule:** every post now carries its place in send order, and the store
    drops any post older than what it already holds.
  - **What it covers:**
    - A late partial never replaces its final.
    - A sentence arriving after its successor is dropped rather than shown out
      of order.
    - A stale draft or pace never replaces a newer one.
    - Nothing sent before a Clear comes back after it.
    - A Clear that lands late wipes only what was sent before it.
  - **Segment ids** now count up from the page's load time instead of `s1`. A
    reloaded operator page used to reuse ids that projectors had already
    retired, and projectors ignore retired ids, so they skipped new captions.
  - **Tested:**
    - Out-of-order posts in every one of those cases.
    - The load race again: 0 of 300.
- **Snowballing captions: each row restating the rows before it.** Root cause
  of the accumulating translations logged on 2026-08-13 as "not identified",
  found from the server console of a 2026-09-25 session (Grok 4.20, en→ro,
  Live draft off). Three steps:
  1. **Trigger.** The model re-translated its previous caption in front of the
     new words. It does this when that caption ended mid-clause ("…what we mean
     by the West — this is" + "the hot take…") or when the new unit is a bare
     predicate ("is something that lasts…"). This is the "stitch the captions
     together" instruction over-applied.
  2. **Amplifier.** The server stored the raw reply, restatement included, as
     that turn of the rolling history. After two such turns every reply restated
     everything since, longer each time.
  3. **Freeze.** Once replies passed the runaway guard (>240c and >4×), they
     were no longer stored. That left the poisoned turns in the history with
     nothing new to push them out, so every caption for up to 5 minutes carried
     the same restated prefix. The client's sentence-level de-dup could trim
     only the complete sentences of it.

  Replaying that session through Grok with the old server logic reproduced the
  snowball in every run where the triggers landed.

  **Fix.** The server now judges the head of each reply against the recent
  captions before anything sees it (`translate_claude.ReplayGuard`). A head
  that replays them verbatim (6+ words, ending where a caption ended, with
  enough left to translate the source) is cut from the caption, the projector,
  the voice and the history alike. Streaming holds only until that is decided,
  which for an ordinary reply is its third word. The history now holds exactly
  what the room was shown. The runaway guard clears the history instead of
  just skipping the one reply, and trips earlier (3× + 60c).

  **Tested:**
  - The live session: every restatement is cut to exactly its new words.
  - Grok, natural reruns: the trigger fired in 3 of 4 and was cut every time,
    with 0 snowballs. The old logic snowballed in 1 of 4.
  - 2,421 recorded Haiku captions: nothing cut.

  An earlier cut rule clipped three of the Haiku captions. All three were
  genuine repeats in different words, which is why the "enough left" test and
  the 6-word minimum are there. A cut logs `translation restated N word(s) of
  earlier captions` in the page and `[mt ] replay:` on the server console.
- **A refrain said twice is captioned twice.** The duplicate guard dropped any
  unit whose text matched one of the last 8 units sent, so a short refrain the
  cut rule makes into its own unit ("Mărit să fie numele Domnului.", "Mai este
  har. Mai este har.") went uncaptioned the second time. The guard now also
  compares when the words were spoken. It drops a match only if the new words
  start before the earlier copy's last word ended, meaning the same audio sent
  twice. It still drops on text alone when there is no word timing (the
  per-segment path).
- **The translator no longer turns an everyday word into a church word.**
  Live, a pastor mocking a retiree off "to Hawaii … on a cruise or something"
  came out "to the Cross, or something": Soniox wrote "Cruz", and the model
  repaired it toward the setting, although Hawaii and the retirement line were
  in its history two and four turns back. Every example in the mis-hear rule
  runs from an everyday word to a religious one, so
  `config/translation_prompt.txt` now has THE SETTING DOES NOT CHOOSE THE
  MEANING beside THE SPEAKER OWNS THE FACTS: the lines before a word decide
  it, and the setting chooses between wordings of a meaning, never the meaning.
  On that passage, 8 samples per model (`validation/results/2026-09-24-homophone-prior/`):
  Grok 4.20 "the Cross" 7/8 → 1/8, Sonnet never; no regression on the
  mis-hear, speaker-owns-the-facts or odd-but-real controls. **Haiku is not
  fixed**: "the Cross" 8/8 under every prompt and history depth tried, including
  none. Gemini 3.8 Flash says "cruise" 8/8 without the change.
- **Under "none", source and translation rows drifted apart.** Soniox
  translates in segments (a source run, then its translation), but the page cut
  the caption at any sentence end of the translation and sealed the source row
  through its own last sentence end, independently -- once a row swallowed a
  second sentence, every later caption sat one row off. Each translation run is
  now paired with the source finalised before it, and captions are committed at
  pair boundaries: 54 of 54 captions beside their own source on a replayed
  interview, against 28 before. `validation/results/2026-09-24-native-align/`.
- **Replay latencies were 1.0 s high.** The replay harness's clock starts at
  1000 ms and its outputs did not subtract it, so every absolute latency from
  `wet_ink_harness.js replay` (the Pace sweeps, the cut-rule tables, the Pace
  tooltip) read a second late. Rule-to-rule comparisons were unaffected. The
  tooltip's figures are corrected.

### Changed
- **Moderato and Lento cut a run-on at 28 words** (were 32 and 42). Swept
  against the chunk gold through the page's own code: Moderato is unchanged in
  practice (its cap never fired above 28), and Lento reaches the translator
  1.7 s sooner at the median and 5.3 s sooner at p90 at the same share of clean
  cuts. Below 28 both lose clean cuts fast. `validation/results/2026-09-24-pace-caps/`.

### Added
- **Captions stitch together across packets.** Pronto cuts mid-sentence, and
  the translator sees only its packet plus the replies before it. The prompt
  now says so in a few model-agnostic lines ("STITCH THE CAPTIONS TOGETHER"):
  read each segment as the continuation of the last caption, and let
  punctuation and capitals carry through -- a continued clause starts in lower
  case. On the display side one rule, nothing inferred: a caption that starts
  with a lower-case letter continues the sentence, so the previous caption's
  plain full stop is removed (its own column, the projector, the website).
  Measured with GPT-5.2 on a Romanian sermon (`validation/scripts/seam_probe.py`):
  a full stop followed by a lower-case start is 0.4% of seams; the commoner
  flaw is a capital after a caption left open.
- **An experimental Cut rule menu** beside Pace (defaults to "Pace": nothing
  changes unless a rule is picked). "Classifier · ships on a mark" cuts as soon
  as a marked word arrives and lets a small classifier (`app/cut_models.json`,
  served at `/cut-models`) decide every other gap; "Pronto · 12-word cap" and a
  12-word-cap classifier variant trade some clean share for a lower p90. Use
  with Pace = Pronto. Replays and the research behind them:
  `validation/HANDOFF-cut-rule.md`.

### Fixed
- **The run-on backstop could orphan a preposition from its object.** Rule 3
  (`PACE.runon`, 3ddb771) has two branches: cut at the last word the speaker
  paused `Clause pause` after, else at exactly `runon` words. Only the second
  stepped back over a word no sentence ends on, so the guard was on the branch
  that runs last and off the branch that runs first. On the interview capture,
  the one place the backstop fires on real speech, the speaker paused 540 ms
  after "for" -- reaching for the noun, not taking a breath -- and the cut went
  "…their law available for ‖ the overseers, if you will", leaving the
  translator a dangling preposition and starting the next packet on a bare noun
  phrase. Both branches now share the step-back. Two units differ on that
  capture; unit count, fragment count and latency (2.79 s median / 5.04 s p90)
  are unchanged, and Moderato and Lento replay byte-identical on both captures
  in the repo -- the backstop never fires there.
  `validation/results/2026-09-21-pronto-backstop/`.

  Graded on the same replay, Pronto puts 10 of 111 boundaries mid-thought
  (9.0 %; 11 before this fix). The backstop is one of them. The other ten are
  rule 2, and the write-up above records what the evidence says about them:
  the silence behind a mid-thought cut (median 300 ms) is *longer* than behind
  a good one (180 ms), so at Pronto's 300 ms threshold a pause does not
  distinguish a breath from a hesitation. Not changed here; it wants a capture
  of a real sermon to measure on.

## [v2.10.9] — 2026-09-22

### Changed
- Version bump from v2.10.8 to v2.10.9
- Built standalone Windows executable


## [v2.10.8] — 2026-09-22

### Changed
- Version bump from v2.10.7 to v2.10.8
- Built standalone Windows executable


## [v2.10.7] — 2026-09-21

### Fixed
- **Clear wall could put the cleared line straight back on a networked
  projector.** The v2.10.6 delta throttle holds a segment's latest text in a
  150 ms timer; Clear posted its wipe but left that timer running, so the held
  delta landed after the clear, the store re-added the segment under the new
  epoch, and the remote wall drew the partial line again. Nothing then
  updated it (every later cast for that id is dead to the wall, its final
  included), so it sat there until the store's one-minute prune. Clear now
  cancels every pending delta and forgets the dedupe memory before it posts.

### Changed
- **The delta throttle is leading-edge, matching the live-draft path.** It
  was trailing-edge: every delta, the first word of a sentence included,
  waited the full 150 ms before leaving. A delta that arrives with its
  segment quiet for 150 ms now goes out at once, and only one inside that
  window waits for its end -- the same rate cap, minus a fixed 150 ms on the
  networked wall.

## [v2.10.6] — 2026-09-21

### Fixed
- **Networked projector could freeze mid-service while everything else kept
  moving** -- the operator's own screen, TTS, and the website relay all
  looked fine, but a `/projector` page on another machine (e.g. the
  ProPresenter PC) polling `/caption-feed` would sit on the same `since=`
  revision for many seconds at a stretch. Root cause: `castSeg`'s delta path
  posted to `/caption` on every raw stream chunk, completely unthrottled and
  with no check for unchanged text -- unlike the live-draft path
  (`netCapDraft`, already throttled to 150ms) right beside it. With several
  sentences translating concurrently this could burst far more fire-and-forget
  fetches at the browser than its per-origin connection queue could drain,
  starving later, more important sends (including a segment's own `done:true`
  final) behind a growing pile of stale ones -- a backlog that only grew
  worse the longer a service ran, never on its own catching up.

  `castSeg`'s network send is now routed through `netCapSeg`: per-segment
  throttled (150ms, matching the draft path) and deduped against the last
  text actually sent for that id, so unchanged or superseded deltas cost
  nothing. A `done:true` final always bypasses the throttle, cancels any
  pending delta timer for that id, and sends immediately -- the room's actual
  commit is never the one left waiting behind a busy queue. The BroadcastChannel
  cast (same-machine, effectively free) is untouched.

## [v2.10.5] — 2026-09-20

### Changed
- Version bump from v2.10.4 to v2.10.5
- Built standalone Windows executable


## [v2.10.4] — 2026-09-19

### Changed
- Version bump from v2.10.3 to v2.10.4
- Built standalone Windows executable


## [v2.10.3] — 2026-09-16

### Changed
- Version bump from v2.10.2 to v2.10.3
- Built standalone Windows executable


## [v2.10.2] — 2026-09-15

### Changed
- Version bump from v2.10.1 to v2.10.2
- Built standalone Windows executable


## [v2.10.1] — 2026-09-15

### Changed
- Version bump from v2.10.0 to v2.10.1
- Built standalone Windows executable


## [v2.10.0] — 2026-09-15

### Changed
- Version bump from v2.9.16 to v2.10.0
- Built standalone Windows executable


## [Unreleased]

### Added
- **A run-on with no punctuation at all ships anyway** (the Pace bar's
  `runon`, in words: Pronto 24 / Moderato 32 / Lento 42). Every rule in
  `sxCut` needed a mark from Soniox — a period for a sentence, a clause mark
  for a run-on — and for a speaker who never pauses Soniox stops punctuating
  altogether: a 110-word paragraph arrived without one comma, nothing could
  fire, and it sat until the speaker stopped, then landed on the wall as one
  block. Past the run-on length the cut now goes at the last word the
  speaker paused Clause pause after (the same token-time evidence the clause
  rule reads), else at exactly that many words, stepped back over a word no
  sentence ends on. On the 40-minute sermon (longest units 26 / 29 / 39
  words) Moderato and Lento replay byte-identical, and Pronto touches one
  unit: a 26-word Exodus quote now splits 14 + 12 at the breath the speaker
  took. It exists for the speaker the sermon didn't have.
  `wet_ink_harness.js` takes it as the pace string's fifth number or `RUNON=`.
- **The speaker owns the facts** (translator prompt, a THE SPEAKER OWNS THE
  FACTS paragraph beside ADD NOTHING). Gemini Flash Lite captioned "în
  capitolul 17, versetul 6" as "in chapter 11, verse 23" and "Evanghelia după
  Luca" as "the Gospel of Mark" — it knew where the mountain saying lives and
  straightened the preacher's record. The prompt now says a wrong chapter,
  verse, book, author, number, date or claim is captioned exactly as said,
  and draws the line against the mis-hear rule explicitly: a mis-hear is
  about SOUND (a word close in sound to the one intended), and "17" does not
  sound like "11". Checking the preacher against the Bible is the
  congregation's job.
- **A caption expires after a minute** (`CT_PROJECTOR_STALE_S`, default 60; 0
  keeps everything until Clear, as before). The projector store kept its last
  40 segments until Clear, so a projector switched on at the start of the
  service opened on the sound check from twenty minutes earlier, and one
  opened after a break on the last words before it. The feed now drops any
  segment, or the draft, older than the horizon before serving it, and bumps
  its revision when something aged out so a projector already polling hears
  about it. The strip's own 15-second idle fade is unchanged; this is about
  what a projector is handed when it joins.
- **Clear wall** (header, beside Project; key W): wipes what the room is
  reading — the projector strip, the web wall and ProPresenter — and nothing
  else. The transcript stays, listening continues. For the stale tail of the
  last service standing on the screen when the projector comes up, or a bad
  line that needs to go now. Two things would have put the wiped text straight
  back and both are stopped: the batch in flight keeps streaming deltas under
  its segment id, so every id issued so far is dead to the wall from that
  moment (an operator's later edit of one of those rows included — a line
  cleared stays cleared), and the retained live draft is reset, as Clear
  already does. Clear gained the same in-flight gate.
- **One colour on the wall.** The projector strip used to hold the sentence
  being read at 95% and the ones before it at 50%; every word is now the same
  slight off-white (#f2f2ee, full opacity). The dim class and its variable stay
  wired at the live value, so the old two-tone look is one number away.
- **The translator punctuates by meaning, not by Soniox.** The prompt told the
  model to translate a fragment as a fragment, and it did — period included:
  "Și interpretarea este destul de." came back "And the interpretation is
  quite.", "smochinul. Și toți copacii," as "the fig tree. And all the trees,",
  and a quotation Soniox closed at the first pause ("nu va trece neamul
  acesta" până se vor întâmpla…) kept its mark in the wrong place. The Pace
  bar's faster stops hand the model exactly these — a chain of clauses, each
  with the transcriber's guess at a sentence end on it — so
  `config/translation_prompt.txt` now has a PUNCTUATE BY MEANING paragraph
  beside ADD NOTHING: the source's full stops, capitals and quotation marks are
  guesses, never copied; an unfinished clause ends open, a period that splits
  one thought is dropped and the next word not capitalised, and quotation
  marks close where the quoted words end (for Scripture, the end of the
  verse). Punctuation and casing only; the fragment rule stands. Measured on
  the rows that showed it: Haiku and Grok 4.20 fix all three (8/8 samples on
  Haiku for the open ending and the moved quotation mark), Flash-Lite the
  first two; complete sentences keep their full stops. The rule was first
  tried as a bullet in the mis-hear list, where Haiku ignored it entirely —
  placement and a heading were what made it take.
- The projector settings — the wall's reveal pace and line hold, and the Web and
  ProPresenter outputs when the server has them — moved from the header row into
  a **Projector** sub-row of the Translation panel, beside the model that feeds
  them. The header keeps the Project button. They still apply live.
- **The Pace bar re-measured on a 40-minute sermon; the cut rule reads the
  evidence Soniox sends.** Every Soniox token carries the audio time it
  covers, and the assembler used to throw that away and cut on punctuation
  alone: a run-on with no period shipped at whatever comma came last once it
  passed the Pace length, which split lists ("fluids, proteins, | and waste")
  and numbers ("300, | 400 year") as readily as clauses. Now `sxBounds` lists
  every punctuated word of the pending text with the pause the speaker left
  after it (next word's start minus this word's end, the next word looked for
  in the tentative tail too), and the run-on cut goes to the LAST clause mark
  with at least the stop's clause pause of silence behind it; only past twice
  the Pace length is the last mark taken regardless. A period after a word no
  sentence ends on ("și.", "And.", "de.") counts as a clause mark, not a
  sentence end. Then the sweep (`validation/results/2026-09-18-cut-sweep-roman/`):
  a 40-minute Romanian sermon streamed to Soniox once per endpoint silence,
  every configuration replayed through the app's own assembler on each, and
  every one of ~3,500 cut boundaries read by Opus 5 and labelled sentence end /
  clause end / mid-thought. What it found: the mid-thought rate is set by
  Soniox's endpoint silence, not by the client-side numbers. Pronto's 700 ms
  made Soniox close a sentence at every half-second breath and punctuate it,
  and those periods are indistinguishable from real ones by anything in the
  stream — 13% of Pronto's cuts landed mid-thought; the same client rule on a
  1300 ms stream, 5%, for 0.2 s. The other lever the sweep found was wet
  ink's hold on the newest tentative word, a 700 ms constant meant to keep a
  half-arrived word out of the translator: it cost 0.5 s per word, and with
  the one systematic fragment handled — a Romanian number split at its
  thousands separator, "120" then "." then ".000", which the cut rule had been
  reading as a sentence end — a zero hold leaves 0 to 7 words in 40 minutes
  translated as first heard and corrected in the transcript afterwards. The
  bar's stops are now (floor / run-on length / clause pause / Soniox
  endpoint), per-word median spoken → handed to the translator and cuts judged
  mid-thought on the sermon: **Pronto** 20 / 20 / 300 / 1300 — 2.6 s, 13%,
  cuts at every paused breath and ships forty three-word units in 40 minutes,
  the speed stop; **Moderato** 25 / 60 / 900 / 1300 — 3.3 s, 6% (the old
  Pronto was 3.5 s / 14%); **Lento** 40 / 100 / 1200 / 2200 — 3.8 s, 2%,
  whole sentences (the old Lento, 70 / 260, was 5.3 s / 1% and piled up). The
  Clause pause, Veto and Hard knobs that existed for a day are folded in: veto
  off and Hard ×1.5 / ×3 measured within a cut or two of the defaults, wet ink
  off cost ~2 s per word for nothing. `cut_sweep.py` runs the grid and the
  judge; `cut_quality.py` annotates a run's cuts with the pause and mark at
  each; `segment_lab.py` is the one-capture arm comparison.
- **Model "none — Soniox live translation only"**: no LLM call at all. Soniox's
  own translation tokens are cast to the projector as they come and each
  complete sentence of the final translation is committed as the caption
  (transcript, projector, web, ProPresenter; nothing spoken). Picking it locks
  Live draft on (it is the feed) and greys Anchor to draft and Wet ink
  (nothing to anchor, nothing to cut). First in the picker: it is the off position of every
  model below it. The source column is sealed at Soniox's translation cadence
  under it — a sentence at a time, the moment its translation lands — so the
  two columns pair row for row instead of interleaving at the assembler's
  rhythm. The control arm for judging
  the LLM lanes — and it graded 8.7 / 7.7 on the interview clip, level with
  the Gemini baseline, 0.4 s after each sentence closes; its tokens were all
  final (no draft in the "live draft"), so it never revises.
- **Asking Soniox for a translation makes it finalize the source four seconds
  sooner** (`validation/results/2026-09-17-stream-dispatch/README.md`,
  addendum). Same audio, translation in the handshake: every word's
  finalization lag fell from 4.85 s median to 1.15 s, a sentence's last word
  from 4.6 s to 0.35 s; reproduced on a second capture. The shipped assembler
  path inherits it with the Live draft box on: caption latency 5.35 s → 1.17 s,
  per-word (spoken → on screen) 9.2 s → 4.9 s, same quality. The earlier
  stream-lab write-ups measured against draft-off captures.
- `capture_soniox_stream.py --translate-to <lang>`: capture with Soniox's live
  translation interleaved, the way the app's draft lane receives it.

### Changed
- **Stage panels line up.** Three layout helpers inside a stage box: a
  label/select ledger (`.fields`) so the Text-to-speech Output, Speech, Voice
  and Model dropdowns share one left and one right edge; equal-column knobs
  (`.knobs`) so Stability/Style/Speed sit in aligned columns;
  and dashed sub-rows (`.row`) for voice capture and recording, so the
  clone controls no longer spill into the expressivity sliders.

### Removed
- **Stream mode, its Patience knob and Lookahead** — built, measured and
  removed within this cycle, never released. The idea: no sentence assembler;
  everything the recognizer had heard and not yet captioned, tentative words
  included, went to the model as it arrived and the model captioned whatever
  phrase it was already sure of, the projector joining the pieces into one
  flowing line. Two days of labs on a five-minute interview
  (`validation/results/2026-09-16-stream-lab/`,
  `2026-09-17-stream-dispatch/`, blind Sonnet grades) found its corner —
  gemini-3.8-flash · Eager · three words of lookahead: 9.0 / 7.0, 2.95 s per
  word — and also that the room reads phrase-sized takes with seams, while the
  same clip through the assembler with Soniox's draft in the handshake reads
  whole sentences at about 3 s a word. Judged on the screen: the takes and the
  churn bother the eye more than the second saved is worth, and every packet
  was one more thing that could fail. Gone with it: `POST /stream-translate`,
  `scripts/stream_translate.py`, `scripts/stream_variants.py`, the three lab
  scripts, and the Heavy anchor (a "keep the draft unless overtly wrong" rule
  measured at 3–4 % churn against 17–30 % for the cosmetic anchor, at a
  visible cost in the final's quality — the same verdict). The tree as last
  shipped with them is tagged `archive/stream-mode`. What the campaign left
  behind stays: the finalization-lag finding, Live draft making Soniox commit
  four seconds sooner, model "none", and Wet ink, which is the assembler
  taking the one thing Stream mode had right.
- **The Endpoint hurry and Endpoint sensitivity knobs.** Both keep their
  measured defaults (hurry 0, sensitivity 0.0 — `endpoint_lab.py`,
  2026-09-15: 0 is the only hurry safe for a Sunday, sensitivity measured
  flat); the server still takes both in the Soniox hello frame, so a knob is a
  two-line change if one is ever wanted again.
- `validation/scripts/stream_lab.py`: sandbox for the "no assembler" idea — the
  finalized Soniox stream is sent to the translator every 0.5 s and the model
  decides when an idea is complete (snapshot packets, one call in flight,
  prefix consumption, drop over stale). Run against the shipped cut rule on a
  93 s synthesised sermon (`validation/captures/sermon-synth-tts.jsonl`) with
  `grok-4.20-non-reasoning` and `gemini-3.5-flash-lite`: neither beats the
  shipped rule — Grok does not gate at all (1 wait in 50 calls, burst-sized
  shards), Gemini gates but waits a whole finalization burst to be sure
  (+1.2 s). What the lab did find: on continuous speech Soniox finalizes a word
  4.9 s (max 6.4 s) after first hearing it, tentative words are 98 % stable at
  1.5 s, and committing them at 1.5 s takes the shipped path from 6.4 s to
  2.1 s speaker-to-screen (3 of 257 words changed under the caption). Write-up
  and every run: `validation/results/2026-09-16-stream-lab/README.md`.
- **Unaided knowledge, per model** (`validation/results/2026-09-17-glossary-dependence/`,
  written into `model-comparison.md` §B2). `idiom_mining` on the 136-candidate
  pool with an empty glossary: `gemini-3.8-flash` knows 107, misses 11;
  Flash-Lite 97/20; `gpt-5.2` 91/21; the Groks 88–90/38–40; Sonnet 89/29;
  **Haiku 70/61** — the default model knows the least Romanian by a wide
  margin, and church register is 20/20 for every model, so the spread is all
  idioms and regionalisms. `glossary_dependence` on the twelve glossary-backed
  figurative cases, aided vs unaided, every picker model: the glossary buys
  nothing measurable for any of them (deltas within ±0.7), and eleven of the
  twelve entries are known 3/3 unaided by all seven — including *păpușoi*,
  marked load-bearing in August. The mined entries remain earned for Haiku;
  for the Geminis and gpt-5.2 they are closer to ballast. `glossary_dependence`
  now defaults to the picker line-up and gates on every provider's key.
- **Every translator model measured on one day, one network, one prompt** —
  `validation/results/model-comparison.md`, raw outputs in
  `validation/results/2026-09-16-model-sweep/`. Four batteries
  (`figurative_stress` 61, `homophone_stress` 66, `context_stress` 31,
  `effort_sweep` 11), 11 configurations, ~1,500 calls from the operator
  machine, with Haiku cached for the first time since 2026-09-13.

  | config | call time (median) | auto-pass /158 | hard cases wrong |
  |---|---|---|---|
  | `grok` 4.20 | **0.54s** | 149 | 0 |
  | `gemini:lite` | 0.56s | 149 | 0 |
  | `grok:4.3` pinned | 0.61s | 146 | 0 |
  | `gpt:nano` 5.4 | 0.68s | 133 | **4** |
  | `haiku` | 0.70s | 146 | 0 |
  | `gpt:5.2` | 0.78s | 148 | 0 |
  | `gpt:mini` | 1.10s | 145 | 0 |
  | `gemini:3.8` | 1.29s (max 5.25s) | **154** | 0 |
  | `sonnet:low` | 1.41s | **153** | 0 |

  What it settles: Haiku stays the default (no wrong answers, every failure
  guarded); Sonnet `low` is the quality pick and the numbers say why (66/66
  homophones, 18/18 clitics; `medium`/`high` add nothing, `high` has a 3.2s
  tail); Gemini 3.8 Flash matches Sonnet at Flash-Lite cost but with the worst
  tail in the table; Grok 4.20 is the fastest model and loses nothing to Haiku;
  GPT-5.2 replaces 5-mini as the GPT worth picking; and **GPT-5.4 nano should
  not run a Sunday** — 4 of 11 STT-shaped hard cases wrong ("at peace with God
  *in our sin*", "The *profit* Isaiah"), 12/18 clitics, 12/21 idioms. The
  earlier, scattered measurements are kept at the end of the document.

- **Two more translator models: `gpt-5.2` and `grok-4.3`.** Both found by
  probing the providers' current catalogues on the app's own prompt
  (2026-09-16, three sentences each, streaming, median time to first character,
  hidden reasoning tokens):

  | model | effort | first char | reasoning tokens | |
  |---|---|---|---|---|
  | `gpt-5.4-nano` | none | 0.90s | 0 | shipped |
  | **`gpt-5.2`** | none | 0.93s | 0 | **added** — the newest GPT-5 that fits a caption |
  | `gpt-5-nano` | minimal | 1.15s | 0 | older than 5.4-nano, no faster |
  | `gpt-5-mini` | minimal | 1.19s | 0 | shipped |
  | `gpt-5` | minimal | 1.26s | 0 | |
  | `gpt-5.5` | none | 2.50s | 0 | not offered: 2.5s to the first word |
  | `grok-4.3` | *default* | 8.8s | 376 | |
  | `grok-4.3` | low | 10.4s | 475 | |
  | **`grok-4.3`** | **none** | **1.0s** | **0** | **added, pinned** |
  | `grok-4.5` | none | *400* | | floor is `low`: 2.3s, 81 tokens — not offered |
  | `grok-4.6` | none | *400* | | not offered |

  From Grok 4.3 on, xAI ships one id per model and a `reasoning_effort` field
  instead of the separate `…-non-reasoning` id 4.20 has — the Gemini shape —
  so `translate_xai.PINNED_EFFORT` sends `none` on every 4.3 request, the
  catalogue classifier offers a pinned model as non-reasoning, and
  `_note_usage` warns once if reasoning tokens ever come back (the same guard
  Gemini has on `thoughtsTokenCount`). `gpt-5.2` rejects `minimal` and is
  pinned to `none` in `translate_openai.REASONING_EFFORT`. Both are in
  `config/model_pins.json` and in every battery (`gpt:5.2`, `grok:4.3`).
  Through the app: `grok-4.3` 0.55s to final, 10 completion tokens, cache
  warming as 4.20's does; `gpt-5.2` 0.7–0.9s, cache hit.

- **`validation/` — one home for everything that measures the app.** The
  thirteen batteries that lived among the runtime modules in `scripts/`
  (`figurative_stress`, `homophone_stress`, `cut_lab`, `endpoint_lab`,
  `idiom_mining`, `effort_sweep`, `reasoning_soak`, …) moved to
  `validation/scripts/`, with `validation/results/` for committed runs and
  write-ups and `validation/captures/` for the streams the labs replay.
  `validation/README.md` indexes every battery by the question it asks. Runtime
  code stays in `scripts/` and the batteries import it from there, so a battery
  always measures what ships; the Windows build bundles `scripts/` and not this
  folder, so it is slimmer for it. A `validation` *branch* was considered and
  rejected: the batteries import the live translator modules, so a branch would
  rot or become a standing merge chore, and its results would be invisible from
  `master`.

  Nine scripts and three result files that were stranded on unmerged branches
  came in with the move: from `claude/translation-benchmark-harness` (2026-08-30)
  the bidirectional `quality_stress` corpus, `latency_sweep`,
  `quality_by_config`, `spill_probe`, and the wetranslate.live comparison
  (`compare_wetranslate` + `build_stress_audio` + `wetranslate_run.js`); from
  `claude/aron-google-stt-romanian` (2026-09-04) the Gemini live-translate bench
  and its verdict (`results/gemini-live-romanian.md`: translates well, captions
  badly) with both graded runs; from `claude/bilingual-mode-and-model-pins`
  (2026-08-13) `integration_stress`. `docs/publishing-handoff.md` came off
  `claude/haiku-prompt-caching-check` (2026-09-01), whose LICENSE and README
  proposals for a public release were left for a deliberate decision — see the
  `archive/haiku-prompt-caching-check-txpobx` tag.

### Changed
- **Models are named as their APIs spell them, everywhere.** The picker,
  the stage chip, the Diagnostics `MT [en] …` line, the server's `[mt ]` line,
  `config/model_pins.json` and the validation tables now all say
  `claude-haiku-4-5`, `gpt-5.2`, `grok-4.20-0309-non-reasoning`,
  `gemini-3.8-flash` — no more "Haiku 4.5 (fast)" in one place, `haiku` in
  another and `Claude · Haiku 4.5` in a third. The battery config names follow
  (`claude-sonnet-5:low` rather than `sonnet:low`), so a column in a results
  table is the same string as the option in the picker.
- **`gpt-5-mini` and `gpt-5.4-nano` retired from the picker.** The one-day
  sweep put `gpt-5.2` ahead of 5-mini on every count and 0.3s faster, and
  5.4-nano got 4 of 11 STT-shaped hard cases wrong. `gpt-5.2` is the one
  OpenAI model offered and the OpenAI default; a saved pick of either retired
  id bounces to `claude-haiku-4-5` with a Diagnostics line, the same way a
  Grok id that left the catalogue does. Their effort pins stay in
  `translate_openai.REASONING_EFFORT` so a battery naming them still runs.
- **Branch cleanup.** Every branch and stash was tagged `archive/<name>` before
  deletion, so `git checkout archive/<name>` recovers any of it; 16 merged
  branches, 4 salvaged ones, the pre-rewrite backup and 3 August stashes are
  gone from the branch list. Two things did not merge and are only in the
  archive tags: the draft-lane obscenity gate from
  `archive/bilingual-mode-and-model-pins` (never shipped; a product decision,
  and a re-port against today's `index.html`), and the v3.0.0 public-release
  cut on `archive/haiku-prompt-caching-check-txpobx`.

- **Haiku 4.5's prompt cache: found where the 4096 went.** `count_tokens` on the
  cached prefix (prompt + glossary): 4208 tokens before "Remove the condense
  back-edge" on 2026-09-13, **4086** after it and today — the ⏩ paragraph was
  122 tokens and the floor is 4096. Ten tokens short. Not fixed here: the
  glossary decides what earns a slot (`validation/scripts/idiom_mining.py`).

- **The prompt-cache light now works for every translator, and the latency
  panel has a `Prompt cache` row.** OpenAI and xAI both return
  `prompt_tokens_details.cached_tokens` on the usage chunk the app already asks
  for (`stream_options.include_usage`) and were printing it to the console;
  each backend now also keeps it per thread (`last_cache_stats()`, the same
  shape Claude and Gemini use) and the server classifies it like the others, so
  the light on the Translation header answers for all four. The row sits under
  `Mouth → audio`:

  ```
  Prompt cache       off  67% hit  x3     4320 prompt tokens at full price
  ```

  last call's state, the hit rate over the same 30-call window the averages
  use, the count, and what the last call actually paid for. A miss is a cost
  the latency numbers never show, and the light alone only ever shows the last
  call. The cache block carries a new `prompt` field -- the whole prompt on
  every provider (Anthropic's `input_tokens` excludes the cached part; the
  other three count it in) -- so "read of prompt" reads the same everywhere.

  What a miss means differs by provider, and the tooltip and the warning now
  say so: Claude's cache is explicit, so a miss is the prefix under the model's
  minimum, permanently, and is warned at once; OpenAI's and xAI's are automatic
  and free to populate (never `write`), so the first miss of a session is
  normal and only the second in a row is warned. Measured on the way in, two
  calls per backend on the live prompt:

  | backend | call 1 | call 2 |
  |---|---|---|
  | `gpt-5.4-nano` | off, 3825 | hit, 2816 of 3864 |
  | `grok-4.20-0309-non-reasoning` | hit, 128 of 4031 | hit, 128 -- then 1408, then 3968 of 4031 by the 6th call: xAI warms its cache one step per call |
  | `gemini-3.5-flash-lite` | hit, 3767 of 3895 | hit (built at startup by `warm()`) |
  | `claude-sonnet-5` | write, 5569 | hit, 5569 of 5828 |
  | **`claude-haiku-4-5`** | **off, 4108** | **off, 4143** |

  The last line is the finding: the default model is not caching. Haiku 4.5's
  floor is 4096 tokens for the cached prefix; the prefix cleared it by ~100
  tokens on 2026-08-30 (see `translate_claude._build_request`) and has been
  trimmed under since, so every Haiku caption pays full input price, silently.
  The Claude miss tooltip used to suggest a trim, which is the wrong direction;
  it now says the prefix must grow past 4096 (earned glossary entries,
  `scripts/idiom_mining.py`) or the model be Sonnet 5, whose floor is 1024.

### Fixed
- `validation/scripts/endpoint_lab.py` ran `synthesize.py` from its own folder,
  which stopped being where `synthesize.py` lives when the batteries moved to
  `validation/`.
- **Haiku 4.5 caches again.** Four earned idioms in `config/glossary.tsv`
  (re-mined 2026-09-16 with `idiom_mining.py`, Haiku 4.5, 3 runs — each
  missed 3/3 unaided, and each the kind of thing that gets said: *a spăla
  putina*, *a-și pune pofta-n cui*, *a-i pune capac*, *a da colțul*, whose
  literal "turned the corner" inverts the meaning) take the cached prefix from
  4086 to **4167** tokens one-way (4280 bilingual), 71 over the 4096 floor.
  Live: `write 4161` on the first call, `hit 4161` on the second — the first
  Haiku cache hit since the condense paragraph came out on 2026-09-13.

- **Reverted v2.10.0's short-sentence exemption: one anti-fragment floor for
  every soft cut again.** The exemption let a complete sentence under the floor
  ship on an `endpoint` cut, on the premise that Soniox's `<end>` is acoustic
  evidence, independent of the punctuation, that the speaker stopped. Live the
  same day (Psalm 49-50 read aloud, Endpoint hurry 3) it was not independent:
  the `<end>` for the pause **between verses** arrived after Soniox had already
  finalised the **first word of the next verse**, punctuated as a one-word
  sentence, and sat right behind it in the same message (`held 0ms` in the log,
  the 0.8-1.6s "waiting for the pause" being the silence *before* it). The rule
  shipped that word alone -- `Cheamă.` -> "Call.", `Mănânci.` -> "I eat.",
  `Ascultă.`, `Israele.`, `Jertfele.`, `Nu.`, `și.` -- and the rest of each verse
  followed headless ("Me in the day of trouble, and I will deliver you").
  Twelve in 2.5 minutes at hurry 3, two in 3.5 minutes at the default; every
  one sentence-initial, which is the signature of a late endpoint sweeping in
  the next word rather than of a pause. The fragments also fed the exact-match
  dispatch guard (a re-read verse was dropped as "already dispatched") and the
  draft ledger (`draft debt expired` on most units).

  Held under the floor, the word rides with its own sentence and the spurious
  period costs the translator nothing. `scripts/captures/psalm50-hurry3.jsonl`
  (new) is a reconstruction shaped from that log; `cut_lab.py` replays it at
  Moderato as `Mănânci. Eu carnea taurilor? Oare beau Eu sângele țapilor?` and
  `Cheamă. Mă în ziua necazului, ...` whole under the restored rule, and as
  `Mănânci.` / `Cheamă.` alone under the reverted one. The price is what the
  lab measured in v2.10.0: a short liturgical sentence followed at once by a
  long one waits for it (1.4s median at Moderato); followed by silence it
  still ships on the hardidle backstop. The Endpoint hurry tooltip now says
  that at 3 the `<end>` lands after the Moderato idle timer has already fired,
  so 0 stays the validated default.
- **A projector switched on mid-service no longer replays the sermon so far.**
  The `/caption-feed` poll showed the last three segments on joining and left
  the rest out -- but only the three it showed were recorded as applied, and
  the store returns every segment it holds (40) on every change. So on the
  first new packet after joining, the other 37 were "new" to the page: they
  were appended after the live text and typed out at catch-up speed, in order.
  Reproduced with 40 segments in the store: one new packet after joining put
  history sentences 2 through 37 on the wall over 25 seconds (108 repaints).
  The page still starts from the last `CT_PROJECTOR_LINES` segments plus the
  live draft, but everything before them is now *retired* -- the same state a
  segment reaches when it falls off the top: ignored for good, an operator's
  later edit to one of those rows included. Same 40-segment store, same new
  packet: the wall shows the three context sentences, then the new one, and
  nothing else.
- **The projector no longer goes blank during speech and then dumps a wall of
  text at the first pause.** In a host that pauses `requestAnimationFrame` for a
  page it treats as hidden -- ProPresenter's web object, an OBS browser source
  (`document.hidden` is true there) -- the strip's typewriter never ran, and the
  watchdog added in v2.9.15 to cover exactly that case could be starved: it
  revealed the backlog only when "nothing painted for 350ms", but a draft
  update counted as a paint, and Soniox sends one every few hundred ms while
  someone is speaking. Reproduced with a 15-sentence stream (drafts every
  200ms, finals 1.5s behind) against the page with rAF paused:

  | | first word on the wall | reveal cadence | most spans in the DOM at once |
  |---|---|---|---|
  | before | 10.0s (the first pause) | one dump of 128 spans, ~14 lines, the older 11 fading over 0.7s | 128 |
  | after | 0.30s | one word per 101ms (median), never more than 3 lines | 59 |

  From the room that was: nothing while the preacher talks, then a pile of
  lines landing at once and collapsing. The watchdog is gone (the dwell-aware
  form it took in v2.10.1 included: a per-line hold no longer needs telling
  apart from a stall, because there is no stall). Every typewriter
  step is now scheduled twice -- a `requestAnimationFrame` and a 100ms timer --
  and whichever fires first runs it and cancels the other, so a paused rAF
  costs nothing: the wall paces at the same 10 words a second either way. In a
  normal browser rAF always wins and the timer is never seen. A fallback that
  *is* the typewriter cannot be starved by traffic.
- **A complete short sentence no longer waits for the next one.** `sxCut` applied
  a single anti-fragment floor (`minUnitChars()`, 40 chars at Moderato) to both
  kinds of cut. That floor exists to stop a **comma** cut shipping a fragment,
  because a comma cut is the app's *guess* about where a clause ends. A terminal
  is not a guess — Soniox punctuated it — and conflating the two put the cost
  entirely on short sentences, which in a service means the liturgical ones:
  "Amin." (5 chars), "Să ne rugăm." (12), "Slavă Domnului!" (15), "Har și pace
  vouă." (17) are all under the floor.

  Held, such a sentence does not merely wait out a timer — it is glued to
  whatever is said **next** and rides to the projector on the *next* sentence's
  endpoint. Replaying a real 10-sentence capture (`scripts/cut_lab.py`, new):

  | Pace | units | projector arrival sooner (median) | worst case |
  |---|---|---|---|
  | Pronto | 9 → 10 | 1.10s | 5.99s |
  | Moderato | 6 → 10 | 1.40s | 6.21s |
  | Lento | 4 → 10 | 3.44s | 8.82s |

  A terminal cut is now exempt from the floor when `reason === 'endpoint'` **and
  the span is one sentence** — when Soniox's own detector independently agrees
  the speaker stopped, and the punctuation is not the over-punctuation Soniox
  sometimes produces. Requiring **all** of that is what makes it safe rather
  than merely fast:

  - The danger case is a spurious terminal mid-utterance, and Soniox produces
    them: "Dumnezeu este bun si mila Lui tine in veac" came back as "Dumnezeu
    este bun. **Și, mila.** Lui tine in veac". At Pronto's 700ms endpoint an
    `<end>` *does* land on one of those invented periods, so the endpoint alone
    is not enough — an earlier cut of this shipped "Dumnezeu este bun. Și,
    mila." as a unit. Two terminals inside a sub-floor span is the signature of
    over-punctuation and never of speech (nobody says two sentences in 28
    characters), so requiring exactly one restores the protection the floor had
    been providing at Moderato and Lento, at no cost to the win.
  - On a hesitant speaker (0.9s pauses mid-sentence) the replay is **byte
    identical** between the two rules, which is what a change that cannot fire
    without a terminal should do.
  - An `idle` flush still respects the floor; only the endpoint is trusted.
  - Audited over five captures (liturgical, rapid, mixed, hesitant, run-on) at
    all three Pace stops with a detector validated against a deliberately broken
    rule: **zero** units cut mid-clause on a soft boundary. The only mid-sentence
    cuts the assembler makes are the comma relief valve, which at Pronto splits a
    long run-on (1.67 units per spoken sentence) and at Moderato and Lento never
    fires.

  `scripts/cut_lab.py` replays a capture through a faithful port of today's
  `sxCut` and A/Bs a candidate against it. It supersedes `tune_segmentation.py`,
  which still models the older two-buffer segmenter rather than today's
  append-only buffer and monotonic cursor.

### Added
- **Soniox endpoint tuning, on the Speech-to-text panel.** Soniox exposes three
  endpoint controls and the app was sending one. `scripts/endpoint_lab.py` (new)
  measures what each actually does: it synthesises Romanian with Soniox TTS,
  trims each clip so the last sample really is the last sound, lays the
  sentences out with a known gap, streams at real-time pace, and times every
  `<end>` against those known marks. Measured over 6 sentences x 3 runs on
  `stt-rt-v5`:

  | setting | endpoint latency (end of speech -> `<end>`) |
  |---|---|
  | `max_endpoint_delay_ms` 700 / 1300 / 2200 | 0.34s / 0.32s / 0.31s |
  | `endpoint_latency_adjustment_level` 0/1/2/3 | 0.31s / **0.21s** / 0.15s / 1.70s |
  | `endpoint_sensitivity` −0.5 / 0 / +0.5 / +1 | 0.33s / 0.32s / 0.32s / 0.31s |

  Three findings, all surprises:

  - **The one knob the app was sending does nothing.** `max_endpoint_delay_ms`
    is a *ceiling* (default 2000ms) and the detector fires around 300ms, nowhere
    near it — so the Pace bar's pause value, which is wired to it, never reaches
    Soniox's behaviour. Pace still earns its keep on the browser-side idle
    timers; it just is not what Soniox is doing.
  - **`endpoint_latency_adjustment_level=1` is a real ~100ms win**, and the
    spread *tightens* with it (0.19–0.45s → 0.11–0.30s), with no extra endpoints
    and an unchanged transcript.
  - **Levels 2 and 3 contradict their own documentation** ("higher values reduce
    endpoint latency more aggressively"). Level 3 is not broken though, it is
    *patient*: on a clip with a 0.9s pause inside each sentence it is the only
    level that does not split there (0 wrong splits, against 3 of 3 at levels 0,
    1 and 2). The axis is fast-vs-patient, not fast-vs-broken. Note the
    splitting already happens at today's default, so level 1 adds no new risk.

  `endpoint_sensitivity` measured flat, which is a limit of the clip rather than
  a verdict on the knob: digital silence after clean TTS gives the detector
  nothing ambiguous to be sensitive about, and that is precisely what it is for.
  Both knobs are therefore on the panel — defaulting to today's behaviour, so
  nothing changes until the operator moves them — to be settled in a real room
  rather than guessed at from a lab clip. They are connect-time settings, so the
  UI says they apply on the next Start, and the server names a non-default
  setting in its `[stream] Soniox RT open` line so one Sunday can be compared
  with another.

- **The latency panel now splits the assembler's bill.** `tail` (the silence
  waited out after the speaker stopped) was computed in `flushSonioxThought`
  from the start and never recorded, which left the arguable half invisible —
  `Assembler hold` mixes the speaker still talking, which nothing can fix, with
  waiting to be sure they had stopped, which is exactly what these knobs move. A
  `dispatched by` tally sits under it: `endpoint` means Soniox's `<end>` won the
  race and tuning it will move the caption, while `idle` means the browser's
  backstop got there first and the knobs are being overruled by Pace.
- **Google Gemini as a fourth translator backend** (`scripts/translate_gemini.py`),
  same interface, same system prompt, same caption-safety hardening as the
  Claude / OpenAI / xAI backends — switching to it in the Model dropdown changes
  only the model. Needs `GEMINI_API_KEY`; without it the options are greyed out
  and a saved pick bounces back to the Claude default, as with the other
  providers. Two models are offered, chosen by measurement rather than by
  catalogue order:

  | model | TTFT p50 | TTFT p95 | figurative /61 | homophone /66 | ro-clitic /18 |
  |---|---|---|---|---|---|
  | `gemini-3.5-flash-lite` (default) | 0.54s | 0.67s | 57 / 57 / 56 | 63 / 65 / 64 | 16 / 17 / 16 |
  | `gemini-3.8-flash` | 0.96s | 2.17s | 56 / 56 / 58 | 65 / 64 / 66 | 18 / 17 / 18 |

  Flash-Lite is the faster of the two, and its p95 is the tightest part of the
  result — the tail is what a congregation actually notices. On figurative
  language the two are indistinguishable (that battery moves ±2 cases run to
  run).

  These numbers are **Gemini-internal**: they were measured from a cloud
  container with only a Gemini key present, so they rank the two Gemini models
  against each other and are not comparable with the Claude/GPT/Grok figures
  recorded elsewhere in this file, which were taken on the venue network. Re-run
  `scripts/figurative_stress.py` with every key set to compare providers.

  The one axis where the difference held in **every** run is `ro-clitic`:
  recovering the hyphen Romanian STT drops (*va dat* → *v-a dat*, *mai ascultat*
  → *m-ai ascultat*). 3.8 Flash averaged 17.7/18 to Flash-Lite's 16.3/18, and
  Flash-Lite's misses change the tense — "The Lord *will give* you a new heart"
  for what was said as *has given*. That is the most STT-relevant failure mode
  this app has, which is what earns 3.8 Flash its place as the slower, steadier
  pick when the room's audio is rough.

  `gemini-3.5-flash` was measured and deliberately **not** offered — slower than
  Flash-Lite (0.77s p50) and no better on the battery, so choosing it could only
  cost the operator something.

- **Gemini model pins** (`config/model_pins.json`) with a `gemini` provider
  fingerprint in `scripts/model_pins.py`. The pinned field that matters is
  `thinking_level`, for the reason below.

- **Explicit prompt caching for Gemini**, on by default. The shared system
  prompt is uploaded once as a `cachedContents` object and referenced by handle,
  instead of being re-sent and re-billed on every caption:

  | | prompt tokens | served from cache | p50 |
  |---|---|---|---|
  | inline `system_instruction` | 3893 | 0 | 0.83s |
  | `cachedContent` handle | 3893 | **3872 (99.5%)** | 0.83s |

  Note the latency is **unchanged** — this is a cost feature, not a
  caption-latency one. Knobs: `CT_GEMINI_CACHE=0` disables it,
  `CT_GEMINI_CACHE_TTL` sets the lifetime (default 3600s, minimum 120s; a bad
  value falls back to the default rather than stopping the app from starting).

  It is built to be impossible to lose a caption to:
  - The cache is created on a **background thread**, so no caption ever waits
    for one. `warm()` starts it at server startup, so the first caption of a
    service is already a hit.
  - Every failure falls back to sending the prompt inline — the pre-caching
    behaviour, which always works. A stale handle (403) is retried inline
    in-place and the handle dropped so the next call rebuilds.
  - A prompt under the API's 1024-token minimum (measured: 1023 fails, 1024
    passes) is marked permanently un-cacheable and never retried, so an
    operator who guts the glossary gets a slightly larger bill, not an error.
  - Caches are keyed by **model + prompt hash**, so the two Gemini models and a
    bilingual session's `pair` prompt each get their own rather than colliding.

  Cached objects bill storage while they live, so they are also cleaned up:
  `atexit` deletes what the process built on a clean shutdown or Ctrl-C. That
  does **not** cover SIGTERM or a pulled plug (measured — the object survives),
  so each cache is stamped with a `displayName` of its model + prompt hash and a
  later run **adopts** a still-live match instead of building a duplicate. Net
  effect: restarting the app repeatedly during setup leaves one cache, not one
  per run. An adopted cache is never deleted on exit, since another machine on
  the same key may still be using it; its TTL is the backstop.

- **The Translation panel's cache light now works for Gemini**, not just Claude.
  Both report exact per-call counters, so `hit` / `off` is a real measurement
  rather than a guess; OpenAI and xAI still leave it dark. Gemini never shows
  `write` — its cache is built by a separate request, so no single caption is
  the one that pays to create it.

### Changed
- **Pace bar: "Mid" is now "Moderato"**, so all three stops are consistent
  tempo terms (Pronto / Moderato / Lento). Display only — the setting persists
  as a numeric index, so saved settings are unaffected.

### Notes
- **Every Gemini 3.x model reasons by default**, and unlike Grok there is no
  separate non-reasoning model id to pin: the same id is a reasoning or a
  non-reasoning model depending on one request field. Measured on a
  one-sentence translation, the defaults spend ~490 hidden tokens before the
  first word (`gemini-3.6-flash`: 4.1s). Every request therefore pins
  `thinkingLevel` explicitly, and `thoughtsTokenCount` is checked on every
  response — a non-zero value warns once per model. This is the grok-4.3
  mistake (v2.7.0) with a different spelling, and it is guarded the same way.
  The floor is **per model** and not guessable from the version number: 3.5/3.6
  Flash accept `minimal`, while 3.7/3.8 Flash reject it with a 400 and floor at
  `low`. An unknown model tries `minimal`, falls back once, and remembers.
- **A floor is not a guarantee — for one of the two.** The difference is
  *margin*, not luck. Sweeping thinking levels on one input (thought tokens):

  | | minimal | low | medium | high |
  |---|---|---|---|---|
  | `gemini-3.5-flash-lite` | 0 | 0 | 2797 | 3964 |
  | `gemini-3.8-flash` | *(400 error)* | 438 | 994 | 1643 |

  Flash-Lite is not incapable of reasoning — asked at `medium` it reasons hard.
  It is pinned **two levels below its own threshold**, so the pin has room to be
  wrong in. 3.8 Flash has none: `minimal` is refused outright, leaving its floor
  sitting *on* its reasoning threshold. `LEAKY_FLOOR` records which models are
  in that position so the log tells expected-occasional thinking (a quiet
  `NOTE`) apart from a pin that actually broke (a `WARNING`) — an alarm that
  cries wolf on known behaviour is one the operator learns to ignore.

- **Soak-tested for reasoning spill** (`scripts/reasoning_soak.py`, new).
  `gemini-3.5-flash-lite` at `minimal`: **1600 calls, zero thought tokens** —
  1200 with the prompt cache on, 400 with it off, across nine stress conditions
  built from 293 real sentences in the repo's own batteries (plain,
  three-sentence, comma run-on, mid-clause fragment, diacritic- and
  hyphen-stripped STT damage, six-turn history, draft anchor, bilingual pair,
  and the fixed repeated input the first leak was caught on). 95% upper bound on
  the leak rate, by the rule of three: **0.19%**.

  The harness runs `gemini-3.8-flash` as a **positive control** and refuses to
  report a reassuring zero if that control comes back clean — a negative result
  is only worth having if the detector is shown to detect. It caught the control
  leaking 13 times in 180 calls (7.2%), 8 of 20 on the repeated input alone.

  What this does *not* prove is that Google will keep `minimal` meaning what it
  means today — 3.7 and 3.8 Flash have already had that level taken away. That
  is a catalogue risk rather than a per-call one, which is what the pins file
  and the warn-once check are for.
- **Gemini's implicit cache never fires for this workload** — over six
  back-to-back calls with a byte-identical ~3.9K-token prefix,
  `cachedContentTokenCount` stayed 0. Why is not something the API explains, and
  it is recorded as an observation rather than guessed at. It is the reason the
  caching below is explicit rather than automatic.
- **The translation-specialised Gemini model is not usable here.**
  `gemini-3.5-live-translate-preview` exists, but its
  `supportedGenerationMethods` is `["bidiGenerateContent"]` only — it is a Live
  API speech-to-speech model reached over a WebSocket, not a text translator.
  It would be a fourth *engine* alongside Soniox+LLM+TTS, not a fourth entry in
  this picker.


## [v2.9.16] — 2026-09-13

### Changed
- Version bump from v2.9.15 to v2.9.16
- Built standalone Windows executable


## [v2.9.15] — 2026-09-13

### Changed
- Version bump from v2.9.14 to v2.9.15
- Built standalone Windows executable


## [v2.9.14] — 2026-09-13

### Changed
- Version bump from v2.9.13 to v2.9.14
- Built standalone Windows executable


## [v2.9.13] — 2026-09-13

### Changed
- Version bump from v2.9.12 to v2.9.13
- Built standalone Windows executable


## [v2.9.12] — 2026-09-13

### Changed
- Version bump from v2.9.11 to v2.9.12
- Built standalone Windows executable


## [v2.9.11] — 2026-09-13

### Changed
- Version bump from v2.9.10 to v2.9.11
- Built standalone Windows executable


## [v2.9.10] — 2026-09-13

### Changed
- Version bump from v2.9.9 to v2.9.10
- Built standalone Windows executable


## [v2.9.9] — 2026-09-13

### Changed
- Version bump from v2.9.8 to v2.9.9
- Built standalone Windows executable


## [v2.9.8] — 2026-09-13

### Changed
- Version bump from v2.9.7 to v2.9.8
- Built standalone Windows executable


## [v2.9.7] — 2026-09-13

### Changed
- Version bump from v2.9.6 to v2.9.7
- Built standalone Windows executable


## [v2.9.6] — 2026-09-12

### Changed
- Version bump from v2.9.5 to v2.9.6
- Built standalone Windows executable


## [v2.9.5] — 2026-09-11

### Changed
- Version bump from v2.9.4 to v2.9.5
- Built standalone Windows executable


## [v2.9.4] — 2026-09-11

### Added
- **Version banner at startup.** The server now prints `[app] Church Translate
  v<version>` as its first line, so which build is running is unambiguous from the
  console (previously the only tell was whether optional features logged their
  own status). The version is read from `version.txt`, which is now bundled into
  the PyInstaller build so the frozen exe reports it too.

## [v2.9.3] — 2026-09-10

### Added
- **Typewriter / rolling projection for ProPresenter.** With
  `CT_PROPRESENTER_TYPE=word`, each finalized caption is revealed a few words at a
  time into a fixed-height, bottom-aligned lower third instead of replacing the
  whole line at once; as new words type in, older lines roll off the top.
  ProPresenter has no typewriter of its own, so the broker re-sends the Message
  token as the text grows. A single reveal thread does the timing and **adapts to
  its backlog** — a growing queue reveals more words per step and a large backlog
  snaps ahead, so the caption never lags the room — and it suppresses redundant
  frames. New knobs (all optional; default `off` leaves the original whole-line
  behaviour untouched):
  - `CT_PROPRESENTER_TYPE` — `off` | `word`
  - `CT_PROPRESENTER_TYPE_MS` — milliseconds between reveals (default 120)
  - `CT_PROPRESENTER_TYPE_WORDS` — words revealed per step (default 1)
  - `CT_PROPRESENTER_LINES` — visible caption lines / rolling-window height (default 2)
  - `CT_PROPRESENTER_COLS` — approx. characters per line, for wrapping (default 42)

  In ProPresenter, `word` mode expects the Message's text box to be
  `CT_PROPRESENTER_LINES` lines tall, vertically bottom-aligned, with "Shrink text
  to fit" off and the theme's transitions set to none (rapid re-triggers would
  otherwise re-run the build animation and flicker).

## [v2.9.2] — 2026-09-09

### Changed
- Version bump from v2.9.1 to v2.9.2
- Built standalone Windows executable


## [v2.9.1] — 2026-09-09

### Fixed
- **ProPresenter projection failed with "No connection adapters were found"
  when the `.env` value carried an inline comment.** `.env.example` annotates
  each key with a trailing `# ...` note (e.g. `CT_PROPRESENTER_URL=... #
  http://<ip>:<port>`), but the `.env` loader only skipped lines that *began*
  with `#` -- so a value filled in ahead of that note swallowed the whole
  comment, turning the URL into `presenter...:1025          # http://...` and
  the message name into `Placeholder # the Message's name...`. The loader now
  strips an inline comment (a `#` preceded by whitespace) from unquoted values,
  while a quoted value keeps a literal `#`.
- **A ProPresenter URL given as a bare `host:port` now works.** `requests`
  needs a scheme or it raises "No connection adapters were found", so
  `CT_PROPRESENTER_URL` without `://` now defaults to the `http://` the local
  ProPresenter API speaks.

## [v2.9.0] — 2026-09-08

### Changed
- Version bump from v2.8.0 to v2.9.0
- Built standalone Windows executable


## [v2.8.0] — 2026-08-31

### Changed
- Version bump from v2.7.0 to v2.8.0
- Built standalone Windows executable


## [Unreleased]

### Fixed
- **A complete short sentence no longer waits for the next one.** `sxCut` applied
  a single anti-fragment floor (`minUnitChars()`, 40 chars at Moderato) to both
  kinds of cut. That floor exists to stop a **comma** cut shipping a fragment,
  because a comma cut is the app's *guess* about where a clause ends. A terminal
  is not a guess — Soniox punctuated it — and conflating the two put the cost
  entirely on short sentences, which in a service means the liturgical ones:
  "Amin." (5 chars), "Să ne rugăm." (12), "Slavă Domnului!" (15), "Har și pace
  vouă." (17) are all under the floor.

  Held, such a sentence does not merely wait out a timer — it is glued to
  whatever is said **next** and rides to the projector on the *next* sentence's
  endpoint. Replaying a real 10-sentence capture (`scripts/cut_lab.py`, new):

  | Pace | units | projector arrival sooner (median) | worst case |
  |---|---|---|---|
  | Pronto | 9 → 10 | 1.10s | 5.99s |
  | Moderato | 6 → 10 | 1.40s | 6.21s |
  | Lento | 4 → 10 | 3.44s | 8.82s |

  A terminal cut is now exempt from the floor when `reason === 'endpoint'` **and
  the span is one sentence** — when Soniox's own detector independently agrees
  the speaker stopped, and the punctuation is not the over-punctuation Soniox
  sometimes produces. Requiring **all** of that is what makes it safe rather
  than merely fast:

  - The danger case is a spurious terminal mid-utterance, and Soniox produces
    them: "Dumnezeu este bun si mila Lui tine in veac" came back as "Dumnezeu
    este bun. **Și, mila.** Lui tine in veac". At Pronto's 700ms endpoint an
    `<end>` *does* land on one of those invented periods, so the endpoint alone
    is not enough — an earlier cut of this shipped "Dumnezeu este bun. Și,
    mila." as a unit. Two terminals inside a sub-floor span is the signature of
    over-punctuation and never of speech (nobody says two sentences in 28
    characters), so requiring exactly one restores the protection the floor had
    been providing at Moderato and Lento, at no cost to the win.
  - On a hesitant speaker (0.9s pauses mid-sentence) the replay is **byte
    identical** between the two rules, which is what a change that cannot fire
    without a terminal should do.
  - An `idle` flush still respects the floor; only the endpoint is trusted.
  - Audited over five captures (liturgical, rapid, mixed, hesitant, run-on) at
    all three Pace stops with a detector validated against a deliberately broken
    rule: **zero** units cut mid-clause on a soft boundary. The only mid-sentence
    cuts the assembler makes are the comma relief valve, which at Pronto splits a
    long run-on (1.67 units per spoken sentence) and at Moderato and Lento never
    fires.

  `scripts/cut_lab.py` replays a capture through a faithful port of today's
  `sxCut` and A/Bs a candidate against it. It supersedes `tune_segmentation.py`,
  which still models the older two-buffer segmenter rather than today's
  append-only buffer and monotonic cursor.

### Added
- **Soniox endpoint tuning, on the Speech-to-text panel.** Soniox exposes three
  endpoint controls and the app was sending one. `scripts/endpoint_lab.py` (new)
  measures what each actually does: it synthesises Romanian with Soniox TTS,
  trims each clip so the last sample really is the last sound, lays the
  sentences out with a known gap, streams at real-time pace, and times every
  `<end>` against those known marks. Measured over 6 sentences x 3 runs on
  `stt-rt-v5`:

  | setting | endpoint latency (end of speech -> `<end>`) |
  |---|---|
  | `max_endpoint_delay_ms` 700 / 1300 / 2200 | 0.34s / 0.32s / 0.31s |
  | `endpoint_latency_adjustment_level` 0/1/2/3 | 0.31s / **0.21s** / 0.15s / 1.70s |
  | `endpoint_sensitivity` −0.5 / 0 / +0.5 / +1 | 0.33s / 0.32s / 0.32s / 0.31s |

  Three findings, all surprises:

  - **The one knob the app was sending does nothing.** `max_endpoint_delay_ms`
    is a *ceiling* (default 2000ms) and the detector fires around 300ms, nowhere
    near it — so the Pace bar's pause value, which is wired to it, never reaches
    Soniox's behaviour. Pace still earns its keep on the browser-side idle
    timers; it just is not what Soniox is doing.
  - **`endpoint_latency_adjustment_level=1` is a real ~100ms win**, and the
    spread *tightens* with it (0.19–0.45s → 0.11–0.30s), with no extra endpoints
    and an unchanged transcript.
  - **Levels 2 and 3 contradict their own documentation** ("higher values reduce
    endpoint latency more aggressively"). Level 3 is not broken though, it is
    *patient*: on a clip with a 0.9s pause inside each sentence it is the only
    level that does not split there (0 wrong splits, against 3 of 3 at levels 0,
    1 and 2). The axis is fast-vs-patient, not fast-vs-broken. Note the
    splitting already happens at today's default, so level 1 adds no new risk.

  `endpoint_sensitivity` measured flat, which is a limit of the clip rather than
  a verdict on the knob: digital silence after clean TTS gives the detector
  nothing ambiguous to be sensitive about, and that is precisely what it is for.
  Both knobs are therefore on the panel — defaulting to today's behaviour, so
  nothing changes until the operator moves them — to be settled in a real room
  rather than guessed at from a lab clip. They are connect-time settings, so the
  UI says they apply on the next Start, and the server names a non-default
  setting in its `[stream] Soniox RT open` line so one Sunday can be compared
  with another.

- **The latency panel now splits the assembler's bill.** `tail` (the silence
  waited out after the speaker stopped) was computed in `flushSonioxThought`
  from the start and never recorded, which left the arguable half invisible —
  `Assembler hold` mixes the speaker still talking, which nothing can fix, with
  waiting to be sure they had stopped, which is exactly what these knobs move. A
  `dispatched by` tally sits under it: `endpoint` means Soniox's `<end>` won the
  race and tuning it will move the caption, while `idle` means the browser's
  backstop got there first and the knobs are being overruled by Pace.
- **`scripts/idiom_mining.py` + `config/idiom_candidates.tsv`** - a sieve for
  the question "can the glossary reach the 4096-token cache floor without
  padding?". 136 candidate Romanian idioms, regionalisms and church-register
  terms, each with a test sentence, run through the translator with an **empty
  glossary**; only the ones that come out wrong have any claim on a slot.

  First run (Haiku 4.5, 3 runs each): **69 known, 7 mixed, 60 missed - 67 earn
  a place**, costing 1189 tokens. That puts the prompt at ~3454 bilingual,
  **642 short** of 4096, needing roughly 36 more earned entries (~73 more
  candidates at the current 49% yield). So the floor is reachable on earned
  entries alone - but see the caveat below.

  The sharpest result is a negative one: **church register scored 20/20 known.**
  Haiku renders neprihanire, partasie, faradelege, nadejde, osanda, ispravnic
  and ravna correctly with no help at all, including Cornilescu's distinctive
  vocabulary. The category that feels most obviously worth glossing is worth
  nothing. The value is in idioms (43/78 missed outright) and regional
  vocabulary (17/38) - papusoi came back as "scarecrow", curechi as "cucumbers",
  perje as "I picked feathers for a magpie".

  **Earned is not the same as frequent.** The sieve proves a model gets an
  expression wrong, not that a preacher will ever say it. Entries beyond the
  first ~67 are progressively rarer idioms, so marginal value keeps falling
  even though every entry still passes the test. Reaching the floor by adding
  entries optimises for the cache, not for the captions.

  Results are per-model: `--models` re-mines for whichever translator is
  actually in use, since these are Haiku's gaps specifically.

### Changed
- **A fourth rung on the drift ladder.** Spoken output now plays at **1.4x**
  once it falls more than `RATE3_AT` (16s) behind the speaker, above the
  existing 1.1x (>4s) and 1.25x (>10s) tiers. The gap it fills: between 10s and
  the 25s skip-ahead there was only 1.25x, which claws back 0.25s per second
  spoken -- a full minute to recover the 15s band, long enough that a fast
  speaker outruns it and the skip fires, losing the text rather than hurrying
  it. At 1.4x the same backlog drains in ~38s idle, and ~84s rather than ~120s
  against a speaker still adding to it.

  This is `playbackRate` on the output element, pitch-preserved and
  client-side, so it is unconstrained by the TTS provider's own speed limit --
  the Speed slider stops at 1.20x because that is ElevenLabs' documented
  ceiling for `voice_settings.speed`, and that knob is a fixed synthesis rate
  for every sentence rather than a response to falling behind. Behaviour below
  16s of drift is unchanged.

## [v2.7.0] — 2026-08-30

### Changed
- Version bump from v2.5.0 to v2.7.0
- Built standalone Windows executable


## [v2.5.0] — 2026-08-30

### Changed
- Version bump from v2.4.0 to v2.5.0
- Built standalone Windows executable


## [v2.4.0] — 2026-08-25

### Changed
- Version bump from v2.3.0 to v2.4.0
- Built standalone Windows executable


## [v2.3.0] — 2026-08-24

### Changed
- Version bump from v2.2.0 to v2.3.0
- Built standalone Windows executable


## [Unreleased]

### Fixed
- **A complete short sentence no longer waits for the next one.** `sxCut` applied
  a single anti-fragment floor (`minUnitChars()`, 40 chars at Moderato) to both
  kinds of cut. That floor exists to stop a **comma** cut shipping a fragment,
  because a comma cut is the app's *guess* about where a clause ends. A terminal
  is not a guess — Soniox punctuated it — and conflating the two put the cost
  entirely on short sentences, which in a service means the liturgical ones:
  "Amin." (5 chars), "Să ne rugăm." (12), "Slavă Domnului!" (15), "Har și pace
  vouă." (17) are all under the floor.

  Held, such a sentence does not merely wait out a timer — it is glued to
  whatever is said **next** and rides to the projector on the *next* sentence's
  endpoint. Replaying a real 10-sentence capture (`scripts/cut_lab.py`, new):

  | Pace | units | projector arrival sooner (median) | worst case |
  |---|---|---|---|
  | Pronto | 9 → 10 | 1.10s | 5.99s |
  | Moderato | 6 → 10 | 1.40s | 6.21s |
  | Lento | 4 → 10 | 3.44s | 8.82s |

  A terminal cut is now exempt from the floor when `reason === 'endpoint'` **and
  the span is one sentence** — when Soniox's own detector independently agrees
  the speaker stopped, and the punctuation is not the over-punctuation Soniox
  sometimes produces. Requiring **all** of that is what makes it safe rather
  than merely fast:

  - The danger case is a spurious terminal mid-utterance, and Soniox produces
    them: "Dumnezeu este bun si mila Lui tine in veac" came back as "Dumnezeu
    este bun. **Și, mila.** Lui tine in veac". At Pronto's 700ms endpoint an
    `<end>` *does* land on one of those invented periods, so the endpoint alone
    is not enough — an earlier cut of this shipped "Dumnezeu este bun. Și,
    mila." as a unit. Two terminals inside a sub-floor span is the signature of
    over-punctuation and never of speech (nobody says two sentences in 28
    characters), so requiring exactly one restores the protection the floor had
    been providing at Moderato and Lento, at no cost to the win.
  - On a hesitant speaker (0.9s pauses mid-sentence) the replay is **byte
    identical** between the two rules, which is what a change that cannot fire
    without a terminal should do.
  - An `idle` flush still respects the floor; only the endpoint is trusted.
  - Audited over five captures (liturgical, rapid, mixed, hesitant, run-on) at
    all three Pace stops with a detector validated against a deliberately broken
    rule: **zero** units cut mid-clause on a soft boundary. The only mid-sentence
    cuts the assembler makes are the comma relief valve, which at Pronto splits a
    long run-on (1.67 units per spoken sentence) and at Moderato and Lento never
    fires.

  `scripts/cut_lab.py` replays a capture through a faithful port of today's
  `sxCut` and A/Bs a candidate against it. It supersedes `tune_segmentation.py`,
  which still models the older two-buffer segmenter rather than today's
  append-only buffer and monotonic cursor.

### Added
- **Soniox endpoint tuning, on the Speech-to-text panel.** Soniox exposes three
  endpoint controls and the app was sending one. `scripts/endpoint_lab.py` (new)
  measures what each actually does: it synthesises Romanian with Soniox TTS,
  trims each clip so the last sample really is the last sound, lays the
  sentences out with a known gap, streams at real-time pace, and times every
  `<end>` against those known marks. Measured over 6 sentences x 3 runs on
  `stt-rt-v5`:

  | setting | endpoint latency (end of speech -> `<end>`) |
  |---|---|
  | `max_endpoint_delay_ms` 700 / 1300 / 2200 | 0.34s / 0.32s / 0.31s |
  | `endpoint_latency_adjustment_level` 0/1/2/3 | 0.31s / **0.21s** / 0.15s / 1.70s |
  | `endpoint_sensitivity` −0.5 / 0 / +0.5 / +1 | 0.33s / 0.32s / 0.32s / 0.31s |

  Three findings, all surprises:

  - **The one knob the app was sending does nothing.** `max_endpoint_delay_ms`
    is a *ceiling* (default 2000ms) and the detector fires around 300ms, nowhere
    near it — so the Pace bar's pause value, which is wired to it, never reaches
    Soniox's behaviour. Pace still earns its keep on the browser-side idle
    timers; it just is not what Soniox is doing.
  - **`endpoint_latency_adjustment_level=1` is a real ~100ms win**, and the
    spread *tightens* with it (0.19–0.45s → 0.11–0.30s), with no extra endpoints
    and an unchanged transcript.
  - **Levels 2 and 3 contradict their own documentation** ("higher values reduce
    endpoint latency more aggressively"). Level 3 is not broken though, it is
    *patient*: on a clip with a 0.9s pause inside each sentence it is the only
    level that does not split there (0 wrong splits, against 3 of 3 at levels 0,
    1 and 2). The axis is fast-vs-patient, not fast-vs-broken. Note the
    splitting already happens at today's default, so level 1 adds no new risk.

  `endpoint_sensitivity` measured flat, which is a limit of the clip rather than
  a verdict on the knob: digital silence after clean TTS gives the detector
  nothing ambiguous to be sensitive about, and that is precisely what it is for.
  Both knobs are therefore on the panel — defaulting to today's behaviour, so
  nothing changes until the operator moves them — to be settled in a real room
  rather than guessed at from a lab clip. They are connect-time settings, so the
  UI says they apply on the next Start, and the server names a non-default
  setting in its `[stream] Soniox RT open` line so one Sunday can be compared
  with another.

- **The latency panel now splits the assembler's bill.** `tail` (the silence
  waited out after the speaker stopped) was computed in `flushSonioxThought`
  from the start and never recorded, which left the arguable half invisible —
  `Assembler hold` mixes the speaker still talking, which nothing can fix, with
  waiting to be sure they had stopped, which is exactly what these knobs move. A
  `dispatched by` tally sits under it: `endpoint` means Soniox's `<end>` won the
  race and tuning it will move the caption, while `idle` means the browser's
  backstop got there first and the knobs are being overruled by Pace.
- **Voice capture can now drop the speaker's accent.** A clone reproduces
  accent along with timbre, so a Romanian speaker cloned into English sounded
  like a Romanian speaking English — faithful to the person, wrong for a service
  translating *into* English. Soniox offers no lever for it; ElevenLabs does, so
  soundcheck capture now works on **either** backend and gains a **Neutral
  accent** option on ElevenLabs.
  - Ticking it clones the take, then remixes the clone towards native
    pronunciation in the **current target language** (`POST
    /v1/text-to-voice/{id}/remix`), keeps the remix and deletes the raw clone,
    which would otherwise hold a voice slot sounding wrong. Adds about a minute,
    once, at soundcheck — nothing changes in the live path.
  - **Strength** (light / medium / strong) is how far the remix may travel from
    the recording. Both ends are failure modes — light leaves the accent in,
    strong can stop sounding like the speaker — so it is three named steps
    rather than a raw slider, and the tooltip says to recapture and step up if a
    take lands wrong.
  - The remix is conditioned on a demo script as well as the description, and
    that script is rendered into the target language first via the translator
    the app already runs. ElevenLabs' own `auto_generate_text` writes it in
    **English** even when the description asks for a native Spanish voice
    (measured against the live API) — which conditions the remix to speak
    English with a Spanish accent, the exact thing being removed. It stays as
    the fallback when the translator is unreachable.
  - A failed accent pass is **not** an error: the plain clone is kept and the
    app says the voice carries the speaker's own accent, rather than throwing
    away a take the speaker already stood there and recorded.
  - The reference clip is uploaded with `remove_background_noise` on, so the
    clone is the speaker rather than the room the soundcheck happened in.
  - Deleting a voice that is already gone counts as success. ElevenLabs reports
    that as a **400** with status `voice_does_not_exist`, not a 404, so the
    status code alone can't be trusted — the first cut showed the operator an
    error for a delete that had done exactly what they asked.
  - The ElevenLabs voice picker now marks captured voices (`cloned` and
    `generated` categories) and floats them above the library, matching how the
    Soniox picker already behaved; **Test** and **Delete** follow the pick on
    both backends, and the voice list cache is dropped after a capture or delete
    so a new voice appears immediately.
- **The service can be saved off — audio, timings and text together.** Every
  clip the TTS stage produces is now kept as it streams, alongside the sentence
  it speaks, the source line it was translated from and when it was spoken.
  **⭳ Audio** (`A`) downloads one `.zip` holding `audio.mp3` (the whole service
  as one file), `captions.srt` / `.vtt` timed to it, `segments.json` mapping
  every clip to its text, its position in the audio *and* its wall-clock time,
  and a side-by-side `transcript.html`.
  - Buffered **server-side**, where the mp3 bytes already are: recording them
    costs one reference rather than a second copy of the traffic, and a reloaded
    or crashed tab no longer takes the recording with it.
  - Clip lengths are summed from the mp3's **own frame headers** rather than
    divided out of a nominal bitrate, so a subtitle cue lands on the words even
    if a provider ever ships VBR. Concatenated frames are a valid mp3, so saving
    is a join — nothing is re-encoded and no decoder runs.
  - Two clocks per clip, because they answer different questions: seconds into
    the saved file, and when it was actually spoken. The gap between them grows
    all service, since the file holds only the spoken parts.
  - **Auto-save on exit** (ticked by default): closing the window beacons a
    save, and the server also writes the buffer out on its own way down, so a
    window closed with the server running and a server stopped without the
    window are both covered. Controls live in the **3 · Text-to-speech** panel
    (*Record speech*, *Save now*, *Discard*); `CT_RECORD`, `CT_RECORD_AUTOSAVE`,
    `CT_RECORD_DIR` and `CT_RECORD_MAX_MB` set the defaults.
  - `/translate`'s `audio_chunk` lines now name the sentence they speak on the
    seq-0 line, which is what lines a clip up with its words — a caption is a
    whole batch, a clip is one sentence of it. In condensed mode the two differ,
    and Replay's tooltip now says what will actually be spoken.

### Changed
- **The translator now avoids unintended double meanings.** Where a faithful
  rendering allows more than one natural wording, the prompt picks the one that
  cannot be heard as innuendo: Romanian *"am lucrat la sapă"* is literally *"I
  worked with a hoe"*, while *"I worked the fields"* says exactly the same thing
  and cannot be laughed at. Explicitly a choice **between equally faithful
  wordings** — not a licence to soften, blur or drop meaning — and it leaves the
  existing rule untouched: blunt scriptural language stays exactly as blunt as
  Scripture is. The point is that nothing becomes suggestive that wasn't, not
  that anything suggestive gets cleaned up.
- **Spoken output starts sooner, on both backends.** Four things were making
  every clip slower than it needed to be, none of them the providers' fault:
  - The first sentence of a service paid a full DNS + TCP + TLS handshake
    (~0.6s measured) before synthesis even began, because nothing had contacted
    the TTS host yet. Pressing **Start** now opens that connection in the
    background, while the speaker is still clearing their throat.
  - The server kept *two* connection pools to `api.elevenlabs.io` — one for
    synthesis, one for the credit/voice polling. The polling was keeping the
    wrong one warm. They are now a single pool, so the 30-second credit check
    doubles as a keep-alive for the connection the next clip actually speaks
    over.
  - All synthesis shared one global mutex, which bought no ordering (clips are
    already kept in order per request) but did make the first sentence of one
    segment wait for the last sentence of the previous one — and let a Replay
    tap stall the live voice outright. Up to three clips may now be in flight
    at once (`CT_TTS_MAX_INFLIGHT`).
  - Each clip was decoded from the provider's PCM into float32 and then
    re-encoded back to identical 16-bit PCM before being sent. The audio now
    travels from the provider to the browser without being decoded at all.
- **Spoken output starts while the sentence is still being generated.** Soniox's
  endpoint is a *realtime* one: the first audio arrives about a third of a second
  in, and it keeps generating at ~1.2× the speed the words are spoken. We were
  reading the whole response before playing any of it, which threw that away —
  a long sentence sat silent for ~11 seconds waiting for audio whose first bytes
  had been ready since 0.4s. Audio is now relayed to the browser in slices as it
  arrives, and playback begins once a third of a second is in hand. Measured on a
  full sentence through the live pipeline: **first word at 3.0s instead of 8.4s.**
  Because generation outruns playback, the buffer only grows from there, so the
  saving is not paid back later in stalls.
  - Spoken audio is now **mp3** rather than raw PCM end to end. Playing partial
    audio in the browser means MediaSource, and MediaSource requires a real
    container — it will not take WAV. mp3 also cuts the audio bandwidth to the
    browser by about two thirds.
  - Sentences are appended to **one** long-lived audio element instead of a new
    one per clip, so they run together on a single continuous timeline. The gap
    that used to fall between sentences is gone, and the chosen output device is
    routed once per service rather than once per sentence.
  - The catch-up ladder (×1.1 / ×1.25 / ⏩ condense / skip-ahead) is unchanged and
    still pitch-preserved; drift is now measured from the playback buffer
    directly. Browsers that can't stream mp3 through MediaSource fall back
    automatically to the previous per-sentence clip playback.
- **A stalled TTS connection can no longer freeze spoken output.** The cloud
  calls had a single 30-second budget covering both connect and generation, so
  a connection that never established held a synthesis slot for the full half
  minute. Connect now gets 3 seconds of that; generation keeps the rest.

### Fixed
- **The translator no longer waits for the voice to finish.** `/translate` sent
  its `final` line only after synthesizing the whole batch, and the browser holds
  one batch at a time until `final` — so a request occupied the pipeline for as
  long as its speech took to generate. Soniox generates at roughly realtime and a
  translation takes about as long to say as the original, so each batch cost
  about as much time as it bought: measured at **7.0s held per call against 0.9s
  of actual model time**, with the room 13s behind and falling further. The
  caption is now sent the moment the model finishes and the audio streams after
  it, so the next translation runs while the current one is still being spoken.
  Model calls stay strictly sequential, so the rolling sermon context is still
  built in spoken order — only the audio tails overlap.
  - Because those tails overlap, audio can no longer go straight to the player:
    two translations would interleave mid-sentence on the single timeline. Each
    batch now takes a ticket at dispatch and only the oldest open ticket may
    append, so speech stays in spoken order however the responses arrive.
  - A request now has two halves with different failure rules. Before `final`
    there is no translation and the existing retry is the recovery; after it the
    caption is already on the wall, the projector and the transcript, so a
    failure costs that batch its voice and nothing else — retrying would
    re-translate and re-speak a sentence the room has already read.
  - Replay appears a beat after the caption it belongs to, since it needs the
    finished clips.
- **Condensed speech now triggers during the backlog it exists to relieve.** The
  ⏩ request keyed off the playback buffer alone, but under a backlog the unspoken
  words are sitting in the translate queue, not the buffer — so the buffer stayed
  under the 10s trigger while the room fell 13s behind, and condense fired zero
  times in a service that needed it throughout. It now counts queued-but-not-yet-
  translated speech as well. The catch-up ladder still keys off the buffer, as it
  must: playback rate and skip-ahead can only act on audio that exists.
- **A failed translation can no longer stop the translator for the rest of the
  service.** `translating` — the flag that lets one batch out at a time — was
  released *after* the try/catch rather than inside the `finally`, so it was
  only cleared if the error handler itself also ran cleanly. That handler paints
  into a transcript cell and settles the draft ledger, neither of which is
  guaranteed to survive (Clear can remove the cell out from under it). One throw
  there closed the gate permanently: speech-to-text kept filling the Original
  column, every translation stayed blank, nothing was logged, and only Stop/Start
  brought it back. Released in the `finally` now, on every exit path.
- **The translator's backlog is now visible instead of inferred.** The
  Translation box shows how many units are queued behind the current call, in
  warn colour past three, and the event log says once per backlog whether a call
  is genuinely out (and for how long) or the gate is shut with nothing in
  flight — the difference between "falling behind" and "stopped", which look
  identical from the room.
- **A retried translation keeps its projector segment.** The retry dropped the
  segment id, so the caption strip appended a second copy of the text instead of
  replacing the failed partial — which its own comment said it would do.
- **Gate music switched off no longer strands the pipeline.** Unchecking the box
  while the *detector* was holding a song left the mode stuck on Music with the
  Soniox socket closed — and with the detector barred from moving it, nothing
  left could reopen it, so captions stopped until someone noticed the badge.
  Turning the gate off now releases a detector-placed hold; a hold the operator
  set by hand is an instruction and stays put. Switching it back on re-arms the
  dwell timers, so the first automatic move rests on fresh evidence rather than
  a verdict that ripened while nothing was acting on it.

### Added
- **The transcript shows which line is being spoken.** A ♪ and a green bar mark
  the translation currently coming out of the loudspeaker, and the mark walks
  down the rows as playback advances. The captions run ahead of the voice by
  design, so this is the one thing in the window that says how far back the room
  actually is — the drift readout gives that in seconds, this gives it in
  sentences, which is the unit an operator can act on. Each batch's speech is
  mapped to its position on the audio timeline as it is appended, so the mark
  follows the loudspeaker rather than the order the translations arrived in.
  The same ♪ turns **amber** when the voice has finished that line and has
  nothing else to say — caught up, waiting on the next sentence — so an empty
  pipeline is visible at a glance instead of reading as "still reciting". Both
  marks come off once the session is idle.
- **Latency for every stage.** Until now the translator was the only part of the
  pipe that reported a number, so "the voice is behind" had no answer beyond
  guesswork. Each stage box now carries its own average along the bottom, and
  **Debug** shows the full table — five figures, each with the last value beside
  a rolling average over the last 30 samples:
  - **STT lag** — how far behind the room the transcript is: the gap between
    audio leaving the microphone and Soniox's final token for it coming back.
    Measured against the audio actually sent rather than the wall clock, so a
    music hold can't inflate it.
  - **Assembler hold** — first word of a unit to the moment it's sent for
    translation. This is the one delay that is *chosen* rather than incurred
    (waiting for a whole sentence), and the event log now breaks it into time
    the speaker was still talking versus time spent confirming they'd stopped —
    which is what the **Sentence pause** slider actually moves.
  - **Translate** — first word back, with the whole reply alongside it.
  - **Voice 1st byte** — the TTS provider's own answer time, measured on the
    server so it can be told apart from time spent queued behind other clips
    (shown separately when it isn't zero, which means `CT_TTS_MAX_INFLIGHT` is
    too low for the speaker).
  - **Mouth → audio** — the total, from the speaker's last word to the first
    sound out, with **→ caption** alongside for the projector's half (the only
    one that still reports with **Speak** off).

  The stage boxes show averages only, and only once a stage has produced one: a
  figure that moves several times a second is something to watch in Debug, not
  something to read at a glance mid-service. Averages are windowed rather than
  cumulative so a change made at the desk shows up within a minute instead of
  being buried under the hour before it, and **Clear** resets them along with the
  captions — the two are one gesture, and an average carried across it would be
  describing a run nobody is looking at any more. **Copy** now includes the
  table, so a service can be reported as figures rather than impressions.
- **Soniox as a second text-to-speech backend, alongside ElevenLabs.** A new
  **Speech** dropdown switches between them live, mid-service; only backends
  with a key behind them are offered, so the control disappears entirely when
  there's just one. Soniox reuses the `SONIOX_API_KEY` already required for
  speech-to-text — if captions work, spoken output now works too, with nothing
  further to configure — and brings 70 built-in voices across 63 languages,
  covering every target language the app offers.
  Cost is the reason to care: Soniox bills **per generated hour** (~$0.70/hr)
  rather than per character, which works out roughly **4–8× cheaper** than
  ElevenLabs at normal speaking rates and stops a wordy translation from
  costing more than a terse one.
- **"Tighten pauses"** (Soniox `reduce_silence`) shortens the gaps between
  words — measured ~8–15% shorter audio, which also trims how far spoken output
  drifts behind the live speaker.
- **Soundcheck voice capture.** With Soniox selected, **Capture voice** records
  a 30-second reference take (stop early at any point) and turns it into a
  voice the translation is then spoken in — so a Romanian rendering can carry
  the speaker's own voice. Measured end to end at ~3 seconds from stopping the
  recording to the voice being usable, and cross-lingual: a voice captured
  speaking English goes on to speak Romanian, Spanish or Korean at the same
  latency as a built-in voice. **Test** speaks a line in the current target
  language before you commit to it; **Delete** removes a capture.

  Deliberately a pre-service step rather than something that happens
  automatically to whoever is talking:
  - A capture reproduces **pace, accent and breathing**, not just tone, so it
    wants one clean take of one speaker — a quiet room, no music, no
    congregation — which is exactly what a soundcheck is and a live service
    isn't.
  - It should be **the speaker's own decision**. This crosses from captioning
    what someone said to making their voice say words they didn't say, in a
    language they may not speak; if a translation goes wrong it now sounds like
    they personally said it. Worth agreeing beforehand, including whether the
    congregation is told.
  - Takes that are too short (<5s) or near-silent are refused **before** upload,
    since a bad capture still costs one of the 20 slots.
  - Soniox allows **20 captured voices per organisation** (not per project), so
    deletion is offered in-app rather than left to their console, and a capture
    that fails to become usable is cleaned up rather than left as dead weight.

### Changed
- The ElevenLabs model picker now lists each model's per-character cost, and
  marks `turbo` as deprecated in favour of `flash` (functionally equivalent,
  lower latency) per ElevenLabs' own guidance.
- The TTS stage chip names the backend actually speaking, instead of always
  claiming ElevenLabs.

### Notes
- Existing setups are unaffected: ElevenLabs remains the default when its key
  is present, and every ElevenLabs control behaves exactly as before. The
  stability/style knobs are hidden under Soniox, which has no equivalent —
  speed is the only control the two backends share.
- Unlike ElevenLabs, Soniox does not infer the language from the text, so the
  app now sends the active target language with each request. A replayed line
  carries the language it was *originally* translated into, so replay still
  speaks correctly after the target picker has moved on.

## [v2.2.0] — 2026-08-23

**The translation can now be read on any phone, anywhere — and a worship set
no longer costs a thing.**

### Added
- **Stream captions to your own website.** An opt-in relay puts the finalized
  translation on a public page people open on their phones from anywhere, not
  just the in-room projector. Tick the new **Web** toggle and each committed
  caption (and any hand-edit) is forwarded — through this server, so the secret
  token never reaches a browser and there is no CORS — to a small PHP endpoint
  on your own web host; **Clear** wipes the remote wall too. Text only, about a
  second behind the spoken word, and live only during a service. Best-effort:
  if the web host is unreachable the in-room captions and projector are
  unaffected. Shipped with drop-in files for a shared PHP host such as Bluehost,
  which cannot run WebSockets, so the viewer polls a tiny JSON feed (~1/second)
  instead — see `web/captions/`. Needs `CT_PUBLISH_URL` + `CT_PUBLISH_TOKEN`.
- **Music gate (YAMNet).** The room's audio is classified on-device, and when
  it hears music the whole pipeline holds — no speech-to-text, no translation,
  no voice, nothing projected — so a worship set costs nothing. The level-bar
  indicator is a manual override (click it, or press 1 / 2) and the detector
  waits five seconds before arguing back. YAMNet is vendored, so the
  classification needs no cloud call.

### Fixed
- `deploy.py` no longer aborts with a `UnicodeEncodeError` on a native Windows
  (cp1252) console — its progress output forced UTF-8, like the server does.

## [v2.1.0] — 2026-08-23

**A mistranslation can now be fixed on the wall in seconds, a third
translator (xAI Grok) joins the picker, and a silently-remapped model is
caught by its own latency.**

### Added
- **Click-to-edit translations.** Cloud MT gets a name, a number or a turn
  of phrase wrong now and then; rather than let it stand in front of the
  room, the operator clicks the settled translation line, corrects the text,
  and presses Enter (Esc cancels, click-away commits). The fix propagates
  everywhere the translation lives — the transcript row, the HTML export
  (both read the cell's text node) and the projector strip (re-cast under the
  same segment id, so it replaces the wrong text in place rather than
  appending a second copy) — and Replay is rebound to speak the corrected
  words instead of the stale clips. Only *finalized* target cells become
  editable, so an edit can never race the draft→final morph; the source
  (heard) column is never editable — it stays the faithful record of what was
  said. Latency / coalesce / language badges survive an edit, and an edited
  line carries a gold left-border.
- **xAI Grok as a third translator backend**, alongside Claude and GPT-5
  mini/nano. Routed purely by model name and sharing Claude's prompt and
  hardening; the picker is built from xAI's *live* catalogue (served on
  `/caps`) so it follows their month-to-month turnover instead of rotting.
  Needs `XAI_API_KEY`, or the option is hidden. Reasoning models are refused
  on the live path — their thinking lands entirely on time-to-first-word,
  which is one latency a caption cannot spend.
- **Model-pin drift detection.** Each pinned model records what it was when
  last validated plus a latency baseline; at startup the identities are
  re-checked, and at runtime a rolling median that runs well past the pinned
  baseline raises a one-time warning. A silent remap onto a slower model is
  invisible to a catalogue check but cannot hide from the median — so it is
  caught before a Sunday rather than during one. Advisory throughout: shown
  on `/caps`, never changing which model is used.
- **Glossary-dependence stress test** (`scripts/glossary_dependence.py`) for
  measuring how much a translation leans on the pinned glossary.

## [v2.0] — 2026-08-13

**Live draft: the translation is on the wall about a second after it is
spoken.** Soniox now translates while it transcribes, so the projector shows a
draft almost immediately and the LLM paves over it with the proper translation
as each sentence lands — the room reads continuously instead of waiting out the
gap between a sentence ending and its translation appearing.

Around that: **bilingual services** (tick two languages, and each sentence goes
into whichever one is *not* being spoken, direction following the speaker),
a caption pipeline where **duplication is structurally impossible** rather than
merely guarded against, **four translator providers** to choose between, and
**drift detection** on the pinned models so a silently-swapped model is caught
before a Sunday rather than during one.

### Changed
- **The three stage panels collapse to their own headers.** Input device,
  translator model, voice and knobs are *setup* — chosen before a service and
  untouched during one — but they occupied the top third of the operator's
  screen throughout. Collapsed, each box shrinks to a 33px sliver showing just
  its heading and its status light, so the row answers the only question that
  stays live (is each stage connected?) in a tenth of the height.

  The header **is** the control, rather than a separate ribbon above it: a
  ribbon repeating `1 · Speech-to-text / 2 · Translation / 3 · Text-to-speech`
  over boxes with those same three headings was the same words twice. Keeping
  the headers also keeps the thirds — the titles stay spread across the row on
  the boxes' own flex geometry instead of clustering at the left of a ribbon.

  One drawer, not three: any of the three headers toggles the whole row, and
  hovering one lights all three so that reads as intended rather than as a bug.
  Per-box collapse was rejected because `.stages` stretches its boxes to equal
  height, so one box open and two shut renders as two tall empty boxes.
  Open/closed persists in `ct_settings`, defaulting to closed.

### Removed
- **Fast dispatch is gone** — checkbox, setting, and the whole speculation path.
  It existed to cut latency by translating Soniox's tentative text before
  finalization; the live draft lane now covers that, and it was the only feature
  that required reconciling revisable text (and the source of the duplicate-
  caption bug below). Non-final tokens are now **display only**: they render as
  the grey tail on the live row, are thrown away and rebuilt on every packet, and
  never reach the translator. Nothing is carried across packets, so there is
  nothing to reconcile. Net −4.2 KB of `app/index.html`.

### Fixed
- **The translator no longer finishes the speaker's sentences.** Grok 4.2 was
  observed rendering `"Noi ne gândim la o perdea cum vedem noi la geamurile
  noastre,"` as *"We think of a curtain like we see on our windows, a little
  curtain there that stays, but the veil in the temple was a very thick and heavy
  curtain that separated the Holy Place from the Most Holy Place."* — an entire
  explanation the preacher never gave, put on the wall and read aloud as though
  he had. Segments arrive mid-thought, so the model is handed incomplete clauses
  constantly and the licence to "translate what the speaker MEANT" was being
  over-extended into supplying what he was *about* to say.

  `config/translation_prompt.txt` gains an **ADD NOTHING** paragraph: translate
  the fragment as a fragment and stop where it stops; never finish the sentence,
  continue the argument, or supply the explanation, definition, background, or
  Scripture reference that was coming — even when the passage is familiar and
  even when the result reads unfinished, because the next segment completes it
  and no one in the room can tell an invented clause from a spoken one.
  Verified on four completion-inviting fragments across Grok 4.2 and Haiku 4.5
  (all now stop at the source's end), and regression-checked that it causes no
  *under*-translation: complete sentences, idioms-by-meaning, TTS unit expansion,
  Scripture-reference expansion, and mis-hear recovery all still behave.

  Note this deliberately changes the system prompt for **all** sessions — it is
  no longer byte-identical to what the draft-anchoring, glossary-dependence, and
  effort-sweep baselines were measured against. Re-run those before comparing to
  older numbers. The prompt is now 2152 tokens one-way / 2265 bilingual (from
  1884 / 1997), still well under Haiku 4.5's 4096-token cache floor.
- **The stream assembler is now an append-only transcript plus a monotonic
  cursor, which makes duplication structurally impossible.** Root cause of the
  repeated captions, found by reading Soniox's token contract against the code:

  > "Final tokens are sent only once and never repeated." Non-final tokens are
  > resent in full each packet and "may change, disappear, or be replaced."

  Fast dispatch committed a sentence from the *tentative* text, then reconciled
  the finalized re-emission by **counting sentence terminals**. But the count is
  a property of text the protocol explicitly allows to be revised. When Soniox
  finalized the same audio with different punctuation — `…jertfit, …născut.`
  (one terminal) becoming `…jertfit. Care …născut.` (two) — the skip stopped in
  the wrong place and released already-dispatched text back into the buffer,
  where it was sent again as the head of the next unit. That is exactly the
  observed spill: one row's translation ending in the next row's opening words.

  The assembler now keeps one authoritative string (`sxFinal`, only appended to)
  and one cursor into it (`sxSent`, only increased). Dispatch is always "slice
  `[sxSent, cut)`, then set `sxSent = cut`", so a range cannot be emitted twice —
  the cursor has already moved past it. Speculative (tentative) dispatch is
  reconciled **by position**, rounding forward to a word boundary, so a revision
  drops a word rather than repeating one. `sxCut()` is the only code that decides
  a cut and `flushSonioxThought()` the only code that moves the cursor, so
  "dispatched exactly once" is checkable by reading two functions.

  This replaces `absorbSentences` / `skipAbsorb` / `trimSkippedForDisplay` and
  the two mutable buffers they shuffled text between. Verified against the exact
  failing revision, both revision directions, and 300 randomized runs across both
  dispatch paths with punctuation changing between guess and finalization: zero
  overlaps, zero dropped characters.
- **Duplicate captions are dropped rather than shown.** A service produced rows
  whose translations accumulated — each successive row restated the previous
  row's text and added to it — while the Original column stayed correctly split.
  Two guards now enforce the house rule that a gap beats a repeat:
  `alreadyDispatched()` refuses to queue source text byte-identical to something
  recently sent (which would cost a duplicated caption *and* duplicated speech),
  and `dropCommittedPrefix()` strips leading sentences from an arriving
  translation when they merely repeat a caption already on screen. Both reuse the
  staleness test the draft drain already relies on, and both refuse to remove the
  last sentence, so the genuinely new tail can never be lost.

  **The root cause is not identified.** The dispatcher was exercised against
  word-by-word finals, `<end>` boundaries, interleaved partials, the idle and
  hard-idle backstops, and Fast dispatch with punctuation revised between the
  tentative and final text; every path produced disjoint units. A polluted draft
  anchor and a populated rolling history were each tested against the live model
  and neither reproduced the restatement. So these are guards, not a fix, and
  they log loudly (`caption de-duplicated`, `unit dropped`) precisely so a
  recurrence arrives with evidence attached.

  **Known limit:** TTS audio is synthesized per sentence *during* the response
  stream, so a duplicated sentence may already have been queued for speech before
  the caption-level guard can see it. The screen and the projector are protected;
  the speaker is not. Closing that needs the de-duplication to move server-side,
  ahead of synthesis.

### Changed
- **One language control replaces the source and target menus.** A single picker
  in the top bar, and the NUMBER of languages ticked is the mode: tick one to
  translate anything spoken into that language (what the June redesign gave us,
  unchanged), tick two for a bilingual service. Ticking a third replaces the
  oldest, so a third click reads as "swap that one out" rather than as a click
  that did nothing. There is no source picker any more — Soniox identifies the
  source perfectly well on its own, so naming it was friction that bought
  nothing. A single tick deliberately sends NO hint: in one-way mode that
  language is the *target*, and hinting it would bias transcription toward the
  one language the speaker is least likely to be using.
- **Direction gets two controls over one piece of state.** `Swap` is an action
  (set the direction now); `Auto` is a mode (may the engine move it by itself?).
  They are not alternatives — pressing Swap while Auto is on is a *correction*,
  and Auto keeps tracking from the corrected position, so an operator fixing a
  bad flip mid-sermon has nothing to remember to switch back on. With Auto off,
  Swap is the only thing that ever moves the direction. Both are inert on a
  single language. This also fills a real gap: the flip rule's known cost (a
  standalone quoted verse flips for one unit) previously had no operator remedy.

  The picker's face follows the same split: it states the **configuration**, not
  the live direction. With Auto on, direction is observed state rather than
  something the operator set, so an arrow there would dress a picker up as a
  direction control — it reads "English + Romanian". With Auto off the direction
  *is* the configuration, so it reads "Romanian → English". The column headings
  stay bare ("Original" / "Translation") for the same reason: which language sits
  in which column is fixed, but which way the pair runs changes per speaker, and
  a heading claiming otherwise would contradict the rows beneath it. Per-line
  detected language is still shown on each line's own badge, which is the honest
  per-packet answer.

### Removed
- **Grok reasoning models are no longer offered**, and are refused server-side if
  a saved setting still names one. The reason is latency, not quality: reasoning
  happens *before* the first token, so the whole cost lands on the caption's
  time-to-first-word with the room watching a blank screen. They were previously
  listed with a "reasons — slower" label, but that is not a trade an operator
  would knowingly take mid-service, so the honest thing is to not offer it.
  Rejection is based on *positive* knowledge — ids the catalogue showed as
  reasoning, remembered rather than discarded, plus the name shape — so an xAI
  outage (empty catalogue) never turns into "your model choice is ignored".

### Added
- **Model pins (`config/model_pins.json`, `scripts/model_pins.py`).** A pinned
  model id fails in two ways and only one is loud: *hard retirement* (the id
  404s — self-announcing) and *silent remap* (the id still works, still returns
  200, still returns good translations, but is served by a different model).
  The second already happened here, which is why an existence check is not
  enough. So the pin records a *fingerprint* — the properties the app actually
  depends on — and startup reports drift in any of them, generalising
  `translate_xai.check_default_model()` to all three providers. Pins are
  deliberately aliases (`claude-haiku-4-5`, not the dated id), so each provider
  is asked about one id rather than handed a list to search: an alias never
  appears in a catalogue listing, and `served_as` drift is precisely the signal
  wanted. `--adopt` re-records from the live catalogues and refuses to adopt an
  absent model, since recording "absent" as the baseline would make the check
  pass forever on a model that isn't there. An unreachable provider reports
  `unknown`, never `drifted` — a check that cries wolf is one you learn to
  ignore.
- **Runtime latency alarm.** A rolling per-model median of translate latency,
  compared against that model's pinned baseline rather than a fixed threshold
  (Sonnet is legitimately slower than Haiku; one global number would either cry
  wolf or say nothing). This is the runtime half of the same idea: a silent
  remap onto a reasoning model is invisible to a catalogue check but cannot hide
  a doubled time-to-first-word from a median. Warns once per model, surfaces as
  a chip beside the model name, and — when no baseline is pinned — reports the
  observed median instead, so a normal service tells you what to pin.
- Bilingual mode: tick two languages in the picker described above. Each unit is
  translated into whichever of the pair is *not* currently being spoken, so a
  Romanian sermon captions into English and an English speaker taking over
  captions into Romanian, with no operator intervention. Both hints go to Soniox
  together, and the live draft lane switches to Soniox's own `two_way` mode — so
  a direction change never re-handshakes the socket, only a change of *mode* or
  of the pair does.

  **Direction is sticky, and moves on evidence rather than elapsed time.** A unit
  inherits the active direction unless it overturns it, which needs the unit to
  be ≥ `SONIOX_MIN_CHARS` (40) *and* ≥ 80% one language by token count — or, after
  a silence of ≥ 2.5s, purity alone, since a pause is what a handover to a new
  speaker actually looks like. That split is deliberate: an interjection is
  *embedded*, so it makes its unit mixed and arrives with no pause in front of it,
  while a handover is a whole unit after a gap. Both are readable immediately, so
  neither costs latency to detect — a time-based bar would have bought stability
  by leaving half the room with no translation for its whole duration, which is
  exactly the handover case. Wrong flips are made *cheap* rather than rare: the
  rule is symmetric, so the next qualifying unit flips straight back, and a
  standalone quoted verse in the other language costs one unit of column churn.
  A 2s guard after any flip stops a stray unit oscillating the direction.

  Consequences handled: language identification is now switched on whenever a
  pair is in play (the engine reads per-token `language`; a single pinned hint
  still leaves it off, exactly as before); the translation worker batches only
  units that share a target, since one call carries one target; history is pooled
  across both directions on the pair key so a handover doesn't halve the sermon's
  context, with each replayed turn tagged by *its own* target rather than the
  current one; the Grok prompt-cache `x-grok-conv-id` follows the same key, which
  it is documented to track; and a `two_way` draft that disagrees with the sticky
  direction is dropped rather than anchored, since the draft rule cannot absorb an
  anchor in the wrong language. One-way sessions are unaffected — the system
  prompt they send is byte-identical to before (verified against `HEAD`), which is
  what keeps the existing A/B measurements honest.
- Disfluencies are dropped from the translation (`config/translation_prompt.txt`,
  in the section that already handles speech-to-text artifacts). Soniox transcribes
  hesitation sounds faithfully and they were carried through into the caption,
  where they are an eyesore on screen and are also read aloud by TTS. Covers "uh",
  "um", "er", "erm", "mm", "ah" and the Romanian "ăă"/"îî"/"mmm" wherever they
  appear, plus the stammered restart of a word or phrase, of which one clean copy
  is kept ("they live—they live in the era" → "they live in the era"). Deliberate
  repetition for emphasis is content and stays — "Holy, holy, holy", "Truly, truly
  I say to you", a phrase repeated across a sentence for rhetorical effect — which
  matters in preaching, where the two look identical to a naive filter.
  Applies to every translation, anchored or not: the draft-anchoring rule says
  explicitly that the draft carries no authority over this, so a draft that keeps
  its fillers (Soniox does) does not drag them into the final. Verified on two
  disfluent pairs in both arms: fillers and the stammer gone in all four outputs.
  Not added to `_DEFAULT_PROMPT`, which is a reduced emergency fallback for a
  missing config file rather than a mirror of it.
- "Anchor to draft" checkbox (Translation stage, needs Live draft): the draft the
  room is already reading is sent to the model with the segment, asking it to keep
  that wording wherever keeping it costs no quality — so fewer words move when the
  draft resolves into the final. Every word the two translations agree on is a word
  that does not move, and stillness is what makes a caption readable.
  Measured A/B on five Romanian→English pairs, same model, `history=None` on both
  arms so the only variable is the prompt: words of the final that already exist in
  the draft rose 54% → 68%, and words already in the SAME SLOT — the number that
  actually decides screen motion — rose **24% → 54%**. One pair landed a perfect
  15/15 in-slot match, i.e. nothing moved at all; the line only cooled from grey to
  solid.
  The instruction states plainly that matching is COSMETIC and that translation
  quality always takes precedence — including a clause forbidding the draft from
  pulling the model away from the phrasing a well-known passage should have. That
  precedence is not free and is not meant to be: it costs a few points of alignment
  (an earlier, softer wording scored 72%/58% but rendered Titus 2:11 as "Because
  the grace of God…" against the unanchored arm's "For the grace of God…"). With
  the stronger wording that pair now returns byte-identical text on both arms.
  One residual: Matthew 6:21 still opens "Because where your treasure is…" when
  anchored, where the unanchored arm gives the more familiar "For where…". Meaning
  is unaffected and no output was wrong in either arm.
  Anchoring also *prevented* a hallucination — asked for a shortened Philippians
  4:6 the unanchored arm padded the verse back out from memory ("by prayer and
  petition, with thanksgiving", none of it in the source) while the anchored arm
  stayed faithful to what was actually said.
  The instruction rides in the USER turn beside the draft rather than in the system
  prompt: it cannot then exist without the draft it refers to, the cached system
  prefix is untouched, and with the box off the request body is byte-identical to
  what it was before the feature existed — which is what makes the A/B honest
  (verified across all four checkbox combinations: `draft` is absent from the body
  unless BOTH boxes are on). It costs ~90 tokens on an anchored call and nothing
  otherwise. Shared by all three translator backends through one `anchored_turn()`
  helper in `translate_claude`, so the prompt cannot drift between providers.
  The draft handed over is a TRUNCATED PREFIX as often as not — Soniox's
  translation lags its own transcription, so at dispatch the tail clause may not be
  translated at all — so the instruction explicitly releases it: whatever the draft
  does not reach carries no constraint, and where it stops is not the end of the
  segment. Both truncated test pairs translated their unreached tails normally.
  It is captured in `queueUnit()`, not `markDraftRow()`: markDraftRow runs after
  queueUnit and freezes the span, and queueUnit calls pumpTranslate() synchronously,
  so the request can be in flight before the next statement runs. A coalesced
  batch joins its units' drafts the same way it joins their sources.
  The anchor is POLICED before it is sent, and refused rather than repaired. The
  draft lane can legitimately still hold the PREVIOUS unit's translation when the
  next unit is dispatched: Soniox lags its own transcription, so when a
  zero-terminal unit (one cut at a comma — what an under-punctuating speaker
  produces all service) is credited, the fragment path force-drops the buffer by
  the LLM's volume while Soniox has not finished emitting that unit's translation,
  and the trailing part arrives into an empty buffer as the NEW row's share. For
  the grey column that trade is benign, as the changelog says — the morph wipes it
  a second later and nothing is kept. As an anchor it is not: the model is told to
  reuse that wording, so it reproduces the previous row's sentence verbatim at the
  head of this one, and unlike the grey artifact that lands in the transcript, the
  HTML export and the spoken audio. Observed live within minutes of enabling it.
  Two guards, both logged as warnings so a drop is visible in Diagnostics rather
  than silent: the draft is refused if its first four words are an in-order
  subsequence of the last committed translation (normalised word keys, so it
  survives Soniox's dash and punctuation noise), and refused if it is more than
  twice the length of the source unit (a fail-safe salvage, or a drain that never
  happened). Verified against the observed spill: caught, while the clean draft for
  that same row still anchors normally. Known residual: a leftover of one to three
  words is shorter than the probe and slips through — a far smaller spill than the
  whole-sentence case, and the model generally absorbs it.
  A missing anchor costs a little screen motion; a spilled one costs duplicated
  sermon text in three places that keep it. Same principle as the draft column's
  own bounds — delete rather than spill.
- "Live draft" checkbox (Translation stage): Soniox translates while it
  transcribes (`translation: {type: one_way}` on the realtime socket), and the
  projector shows that draft within about a second of the words being spoken.
  The LLM still translates each assembled unit properly and **paves over** the
  draft as each unit lands. The main window shows the same draft as grey text in
  the Translation column of the live row — the mirror of the grey provisional
  tokens on the left — and the projector shows it on the strip. It renders as an
  element, not text, so `cellText()` keeps it out of the HTML export; the draft
  is never spoken and never becomes transcript content.
  The two lanes carry no shared ids, so they are reconciled with a
  sentence-count ratchet (the same shape as the Fast-dispatch skip logic): when
  the LLM commits a unit of N sentences, N sentences retire off the front of the
  draft. If the draft holds fewer than N it retires whole; if it drifts long a
  cap trims it; if the LLM fails outright the draft is *kept*, so the room sees
  a translation instead of the blank a failed batch leaves today. While the
  draft lane is on, streamed LLM deltas are no longer cast to the projector —
  the final lands as one clean overwrite, so no line is ever printed twice.
  Off by default; toggling it (or the target language) mid-session
  re-handshakes the Soniox socket without disturbing the mic.
  The draft is not painted as it arrives — Soniox emits it in bursts, which read
  as popping. A typesetter reveals it left to right one character at a time on a
  `requestAnimationFrame` loop, at a rate proportional to the backlog so a fast
  speaker is typed out faster rather than queuing an ever-growing delay behind
  the audio (measured: ~0.4s behind at ordinary speech, ~0.5s at fast speech, and
  a 43-character sentence lands in ~0.85s). A frame gap over 500ms means the tab
  was suspended, so the backlog snaps in rather than typing out stale text. The
  projector strip receives whole words only — it animates per word and would
  restart its fade on every character — while the main window gets the character
  glide.
  When the LLM's translation lands the draft is wiped entirely rather than
  retired sentence by sentence: the lanes don't stay aligned in practice (Soniox
  merges and splits sentences differently, and its not-yet-final tokens belong to
  no sentence at all), so scraps kept dangling into the next row. Draft text is
  now attributed to rows by COUNTING sentences rather than by cutting the buffer
  at a position: `xlOwed` tracks units that have been dispatched but whose
  translation the draft still owes to rows that are no longer live, and the main
  window renders only what follows that many complete sentences — rendering
  nothing while fewer exist. So a new row starts blank in both cells, the source
  populates first, and the translation follows once it is actually that row's.
  A positional mark taken at dispatch does *not* work and was tried first:
  Soniox's translation lags its own transcription, so at the instant a unit is
  dispatched its translation may not have been emitted at all, arrives after the
  mark, and renders in the next row — the exact staleness being fixed.
  `xlDue` records units the LLM has since translated; their draft sentence is
  dropped opportunistically, so if Soniox has not caught up the debt stays
  outstanding and is paid the moment the sentence completes. A length fail-safe
  stops an unpunctuated run from blanking the column indefinitely, and logs a
  warning when it fires so drift is visible rather than silent.
  Both counters are measured in sentence TERMINALS, not units, which is the
  correctness argument: the draft can only pay its debt in sentence ends, so a
  debt booked per unit is one the draft may be unable to settle. A unit cut at a
  comma (`SONIOX_COMMA_CHARS`, common with an under-punctuating speaker) or an
  unpunctuated tail from a hard flush contains no terminal and neither will its
  translation — booked as one unit it left the live row waiting for a sentence
  end that was never coming, so the draft column simply went blank until the
  fail-safe gave up. Such a unit books zero debt and is settled by TIME instead,
  using the only self-timing signal available — the LLM's own answer: the live row
  renders nothing while any fragment is outstanding (`xlHold`), and when the LLM
  returns, whatever the draft has accumulated by then is dropped wholesale as that
  fragment's translation. Dropping rather than merely hiding it also keeps the
  buffer bounded, since draining is driven by sentence ends and a fragment stream
  never produces any. Measured over 150-unit soaks in four regimes (all
  punctuated, all comma-cut, mixed, two-sentence units): no stale text and the
  buffer fully drains in every one. Two leaks closed alongside: a
  batch the translator gives up on is forgiven (it was never credited, so its
  debt blocked the column permanently), and a credit is clamped to the
  outstanding debt so an in-flight batch returning after a reset cannot drain the
  live row's own sentences. The retained buffer is also hard-bounded — the drain
  only removes what the LLM credits, so a Soniox that splits sentences more
  finely than the assembler dispatches them accumulated a surplus (~11 characters
  per unit at a 2:1 split) that would eventually trail long-committed text on the
  projector.

- The LLM's translation no longer replaces the draft, it RESOLVES into it. The
  row being sealed now keeps the draft it was showing (frozen in place, still
  grey) instead of the span moving on to the next row and leaving the cell empty
  until the LLM answered — that empty second was the flash. When the translation
  arrives the two are aligned word by word (normalised keys, prefix/suffix + LCS):
  agreed words stay in their exact pixels and merely cool from grey to solid,
  moved words glide to their new slot, superseded words dissolve where they
  stand, and genuinely new words fade in last, each phase staggered left to right
  so the line resolves in reading order (measured on a real pair: 7 of 11 words
  held their pixels). It is drawn as an absolutely-positioned overlay measured
  with a `Range` over the real text nodes and thrown away when it finishes, so
  the cell's settled state stays the plain text node it always was — resting
  layout, wrapping and spacing are untouched, unlike an earlier attempt that
  rendered captions as word spans permanently and read as jumpier than what it
  replaced. Teardown is on a timer rather than an animation event, so a window
  backgrounded mid-morph can't be returned to with the overlay still up. Skipped
  entirely under `prefers-reduced-motion` or while hidden.

### Fixed
- Already-committed sentences went on stacking up in front of the live row's own
  draft text — observed with two of them, 218 characters of grey, before the words
  that actually belonged to that row. Counting alone cannot retire them: a debt
  that EXPIRES (Soniox lagging past `XL_DUE_TTL`) forgives its count *before*
  Soniox has emitted the text that debt existed to skip, so that text arrives into
  a zero-debt buffer and renders as the live row's own. Dropping text at expiry
  cannot help — it is not there yet.
  So the draft is now also retired by CONTENT: a complete leading sentence whose
  words the last three commits already cover has been superseded — the LLM has said
  it, in better words, in a row above — and is binned. Word-overlap (70%) rather
  than equality, because the two lanes never word things identically; a paraphrase
  of a commit is retired where an exact-prefix test would miss it.
  What makes an aggressive drain safe here is that only COMPLETE leading sentences
  are ever considered. The live row's in-progress text is the trailing incomplete
  fragment, so this can never eat it, and a too-eager drop costs a moment of
  shorter grey draft while the LLM's translation — the authoritative one — is
  untouched either way. Verified on the observed buffer (218c → 55c, leaving
  exactly the row's own words) and against six cases that must NOT drop: an
  undispatched completed sentence of new content, a trailing fragment, no commits
  recorded yet, a sub-5-word sentence, and text sharing vocabulary with a commit
  but saying something new.
  The commit memory is shared with the anchor policing added above, so there is one
  record of what has already been said (`recentCommits`, replacing the single
  `lastCommittedTgt`); anchor behaviour is unchanged, re-verified.
- The draft→final morph never actually ran on a whole sentence, so the final
  appeared to flash over the draft and the row had to be read twice. `setTgtLine`
  was called on every streamed delta, and `morphCellTo` drops the frozen draft on
  its first run — deltas are raw token chunks, so the morph fired against a
  ~3-character first chunk and every later delta was a bare `textContent` write.
  Measured over a stubbed token stream: the cell collapsed to 3 characters ("And")
  and retyped the sentence from nothing, in ~17 repaints. The main window now
  follows the rule the projector cast already did — while a frozen draft stands in
  the cell, deltas are not painted, and the translation lands once as a single
  word-aligned morph out of the draft (verified: 2 render states, not 17). The
  guard is the frozen span itself rather than the checkbox, so a row with nothing
  to preserve — draft lane off, or a coalesced batch's later rows — streams as
  ever (verified unchanged: 13 progressive repaints).
- A puddle of stale draft text built up in the live row's translation cell after a
  few minutes, overflowing it and painting over the rows below. `capDraftBuffer`
  bounds the RETAINED buffer at `XL_BUFFER_MAX` (600c), but with no debt
  outstanding `rowDraftFrom()` returns 0 — so the row rendered the whole retained
  buffer, including the ordinary surplus from Soniox splitting sentences more
  finely than the assembler dispatches them (~11 characters a unit). Measured: 600
  characters in a 327px-tall cell, against 99px after the fix. Retaining text is
  cheap and showing it is not, so the two limits are now separate: `XL_ROW_MAX`
  (220c) bounds what the live row may DISPLAY, always the tail, cut at a sentence
  boundary where one falls inside the limit and at a word boundary otherwise. That
  also covers a long unpunctuated run, which yields no terminal to drain at and
  would fill the cell on its own. A welcome side effect is that the frozen draft is
  bounded too, so the morph never aligns a 600-character overlay.
  Both fail-safes in `rowDraftFrom()` used to answer drift by RELEASING the buffer
  (`xlOwed=0; return 0`), which put everything retained on screen at once — and the
  front of the buffer is exactly the stale part, the text the unmet debt was
  waiting to skip past, most of it already committed to rows above. They now
  discard the front and keep only the tail (verified: buffer permanently trimmed
  520c → 176c, every counter reset, `xlShown` clamped). Deleting draft text is
  always the safe direction: it is provisional, never spoken, and never reaches the
  transcript or the HTML export.
  `XL_BUFFER_MAX` deliberately stays well above `XL_OWED_MAX` and is now commented
  as such — capping the buffer at or below it would make both fail-safes
  unreachable and a stuck debt would blank the column for ever. That is why the
  clamp is on display rather than on the buffer.
- The morph overlay is clipped to its own cell (`overflow:hidden`). Its word spans
  are placed from a measurement of the PREVIOUS text, so a tall draft resolving
  into a short final left absolutely-positioned words painting over the row below.
  Clipped, a mis-measured overlay costs a word, never a spill.
- Two draft-lane stalls, both of which looked like Soniox dying: the live column
  went blank, returned briefly, then stalled again.
  - Debts are booked per unit at dispatch but were settled against the batch's
    JOINED source. A coalesced batch holding a fragment *and* a sentence has a
    terminal in its joined text, so it took the sentence path only and the
    fragment's hold was never released — the column then stayed blank until the
    length fail-safe gave up, and re-stuck on the next coalesced batch. Settling
    is now per unit.
  - A debt the draft can never meet (it yields fewer sentence ends than the source
    booked — Soniox merging two spoken sentences into one is enough) went on
    skipping text belonging to LATER rows. The drain is now bounded by the volume
    the LLM actually returned: the first sentence a debt settles always goes
    through however long it runs, but once a debt has settled something, anything
    beyond the committed volume is a later row's and the debt is written off on
    the spot. A 2.5s TTL backstops the case where no sentence arrives at all.
    Verified across five 60-unit regimes (punctuated, comma-cut, Soniox merging,
    Soniox splitting, mixed) plus coalesced mixed batches: no blank rows and no
    stale rows in any of them, with lag protection still intact.
- Committing a translation drained the draft buffer but never repainted, so the
  projector kept showing text it had just superseded until the next Soniox token
  arrived — which at a pause is exactly when no token comes. Visible as the strip
  briefly holding a committed sentence twice. The projector
  still receives the whole continuous stream, so its draft-to-committed hand-off
  is untouched, and paying a debt never disturbs the live row's text (no blink).
  The single draft span is also swept whenever it is built or relocated, so a
  reference orphaned by code mutating those cells cannot strand old text.
- Transcript rows reserve two lines each and grow in rather than appearing. The
  floor is unconditional — a live row's height used to track its text as the
  draft typed out (1 line → 2 → back to 1 when a shorter final landed), and since
  rows are prepended every resize shoved the whole transcript. Rows can still grow
  past two lines but never shrink. New rows animate their top margin from
  −height to 0 over 220ms, so the rows below are pushed down smoothly instead of
  being displaced in a single frame (margin, not height: `min-height` overrides an
  animated height, which would pin the row at the floor for half the animation).
  Skipped while the window is hidden, and cancelled on `visibilitychange`, since
  a frameless window would otherwise hold a row collapsed at its first keyframe.
- "Fast dispatch" checkbox (Speech-to-text stage): sends a completed sentence to
  the translator as soon as it appears in Soniox's tentative (not-yet-final)
  text, instead of waiting for finalization — lower STT→translation latency.
  Same dispatch rules as before (sentence delimited by terminal punctuation,
  same minimum size); the finalized re-emission of an already-dispatched
  sentence is swallowed automatically so nothing is translated twice, with a
  fail-open safety valve that keeps text rather than ever dropping it.
- OpenAI GPT-5 mini and GPT-5.4 nano as alternative translator models
  (`scripts/translate_openai.py`), selectable in the Model dropdown when
  `OPENAI_API_KEY` is set in `.env`. Same system prompt, glossary, rolling
  history, and caption-safety hardening as the Claude path — only the provider
  changes; reasoning effort pinned to each model's lowest for latency
  (gpt-5-mini → `minimal`; gpt-5.4-nano → `none`, which rejects `minimal`).
- GPT-5 configs (`gpt:mini` / `gpt:nano`) in all four test batteries
  (`effort_sweep.py`, `homophone_stress.py`, `figurative_stress.py`,
  `context_stress.py`) via a shared `mt_router.py`, plus `openai_diag.py` —
  a one-command live check of connectivity, prompt caching (visible
  `cached_tokens` per call), HTTP connection persistence, and a 6-case idiom
  smoke test. The OpenAI path now reports token usage (incl. cache hits) on
  every call and drains streamed responses so the shared session's keep-alive
  connection is actually reused.

### Fixed
- Claude translator paid a fresh TCP+TLS handshake for nearly every caption:
  the Anthropic SDK's default connection pool expires idle connections after
  5 s, but caption segments typically arrive 5–20 s apart. The shared client
  now uses a 2-minute keepalive, and both translator backends pre-open their
  TLS connection at server startup (`warm()`) so the first caption of a
  service doesn't pay client construction + handshake either.


## [v1.5.0] — 2026-07-03

### Changed
- Version bump from v1.1.0 to v1.1.0
- Built standalone Windows executable


## [v1.1.0] — 2026-07-03

### Changed
- Version bump from v1.1.1 to v1.1.0
- Built standalone Windows executable


## [v1.1.1] — 2026-07-03

### Changed
- Version bump from v1.1.0 to v1.1.1
- Built standalone Windows executable


## [v1.1.2] — 2026-07-03

### Changed
- Version bump from v1.1.1 to v1.1.2
- Built standalone Windows executable


## [v1.1.1] — 2026-07-03

### Changed
- Version bump from v1.1.0 to v1.1.1
- Built standalone Windows executable


All notable changes to Church Translate.

## [1.1.0] - Initial Release

### Added
- Real-time speech translation for church services
- Soniox multilingual speech-to-text (60+ languages)
- Claude Haiku 4.5 / Sonnet 5 translation
- Optional ElevenLabs text-to-speech
- In-browser Silero VAD for voice activity detection
- WASAPI audio device support (any Windows microphone, line-in, loopback)
- Live caption UI with language detection
- System prompt aware of Church/Scripture context
- Adaptive thinking for translation ambiguity resolution
- Idle auto-stop to prevent credit drain
- Dark/light theme toggle
- Large-caption projection mode
- Credit meter and usage tracking

### Technical
- Cloud-only pipeline (no local models)
- Flask server + Anthropic/Soniox/ElevenLabs APIs
- Built with Python 3.12+
- Deployable as single Windows .exe (PyInstaller)
