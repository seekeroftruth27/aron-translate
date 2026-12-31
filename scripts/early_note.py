"""What a translator is told of a caption that begins while its sentence is still being said (aron/pipeline/early.py).

Two questions. "Still speaking": the words so far, to be written on from what is on the screen, as far as they go; all of
it but its last word is shown. "Whole": the sentence has ended, and what is missing of its caption is written, so that it
reads as one text.

RULE goes at the end of the system prompt, so it is kept with it; the note goes with each question, and says how the
screen ends. The wordings are the ones measured (validation/results/2026-12-30-long-captions): change them and measure
again."""
import re

import languages

RULE = """A CAPTION THAT GROWS. When a sentence is long, its beginning goes up while the speaker is still talking, so that the room need not wait for its end. A note before the message says how the text on the screen ends at this moment. What is on the screen stays: it cannot be taken back, put right or said again. You write only what comes after its last word, the very next words, so that the whole reads as one text that a careful writer might have written.

1. The note says STILL SPEAKING: the message is what has been said so far; more is coming. Write on from the screen, as far as the words heard so far go. What you write goes up at once, all but its last word, and nothing of it can be changed when the rest is heard. So write only what will hold however the sentence goes on, and stop before the first word that may still turn out otherwise (a verb whose subject has not been said yet, a noun whose owner or adjective may follow, a word that has more than one sense). Never guess at what may come: no "and" before the last item you know of, no word that is only likely; the last words may well break off in the middle of a phrase.

2. The note says WHOLE: now you have all of the message. Reply with the rest of its caption. Of what the message says nothing may be missing from the screen and your reply together, and nothing may be said twice. The sentence need not end here: it ends as every message does, open where it is plainly unfinished. Where the words on the screen went ahead in a way that the rest does not fit, take them up and go on as well as the sentence allows; never start again. (On the screen "the first expression he uses", still to be said who: ", the apostle Paul, is".) If all of it is on the screen, reply with the mark that closes it, or with 0 where none does.

THE SEAM between the screen and your reply is yours. Look at it first, and read the last words on the screen and your first ones as one:
- where the sentence runs on, go on in lower case, with the comma or colon before it that a careful writer would have there ("as members of the body of Christ" + ", we must gather"; "this choice that the Lord makes" + ", the choice to call Levi"), or with none;
- where a sentence has ended on the screen and yours is another, begin with the full stop and go on with a capital (". The gifts are great"), also where the transcriber has left the stop out.
Your reply begins with a whole word or with a mark, never with the rest of a word that is on the screen. Where quoted words begin, open the quotation mark; where they end, close it; where they go on after "he said", open it again. A capital only begins a sentence, a name, or somebody's words."""

# The models that write on from the screen and write nothing else: two recordings each (2026-12-30). claude-haiku-5-5
# put remarks of its own on the wall ("The seam here: the screen ends…"), grok-4.20 said the whole screen again,
# gpt-6-luna and gemini-3.5-flash-lite went on with what does not follow.
MODELS = ("gpt-6.1-terra", "gpt-6.1-terra-fast", "gpt-6.2-sol", "gpt-6.2-sol-fast", "gpt-6-sol", "gpt-6-sol-fast",
          "claude-sonnet-5-5", "claude-haiku-4-5", "gemini-3.6-flash", "gemini-3.8-flash")

STILL = "STILL SPEAKING. The screen ends: {screen}. {of} Write on from there."
WHOLE = "WHOLE. The screen ends: {screen}. {of} Reply with what comes after that, to the end of the message."
NEWEST = " One more word is being heard at this moment, so far as “{newest}”; it may become another."
SCREEN_WORDS, SCREEN_LETTERS = 25, 60      # of the text before; and where it has no spaces between its words

_END = re.compile(rf"[{languages.SENTENCE_ENDS}][”»\"’'」)]*(?:\s+|(?<=[。！？」]))")


def of(draft):
    """The part of a request that is about a caption begun early, or None."""
    early = draft.get("early") if isinstance(draft, dict) else None
    return early if isinstance(early, dict) else None


def screen(before, up=""):
    """How the text on the screen ends: back to where the last sentence began, or a few words more. before: the captions
    in this language, the newest last; up: what is up of the caption itself."""
    text = " ".join(before[-4:])
    ends = [m.end() for m in _END.finditer(text) if m.end() < len(text)]
    last = text[ends[-1]:] if ends else text
    if len(last.split()) < 4 and len(ends) > 1 and " " in text:
        last = text[ends[-2]:]
    words = last.split()
    last = " ".join(words[-SCREEN_WORDS:]) if len(words) > 1 else last[-SCREEN_LETTERS:]
    return f"{last} {up}".strip() if up and last else up or last


def note(early):
    """What goes with the question. early: {"screen", "up", "newest", "whole"}."""
    up, on = (str(early.get(k) or "").strip() for k in ("up", "screen"))
    told = dict(screen=f"“{on}”" if on else "(it is empty)",
                of=f"Its last words, “{up}”, are the beginning of the next message’s caption." if up else "Nothing of the next message is on it yet.")
    if early.get("whole"):
        return WHOLE.format(**told)
    newest = str(early.get("newest") or "").strip()
    return STILL.format(**told) + (NEWEST.format(newest=newest) if newest else "")
