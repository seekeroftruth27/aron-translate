"""When the room's voice falls behind a fast preacher: a long clip said shorter, and a clip that
matters little left out, decided before either is synthesized.

  shorten   a clip of MIN_CHARS or more that would start more than CUT_AT_S behind its moment goes
            to a model that may only delete words (and mend the grammar a cut breaks), keeping the
            meaning: Claude Sonnet 5.5, thinking off. Without an Anthropic key, gpt-6.1-terra at low
            reasoning; with neither, the clip is said as it is.
  leave out past SHED_AT_S behind, a clip Luna (the Router's Decisions API) scores under SHED_BAR
            -- 3 x P(essential) + 1.5 x P(useful) -- is not spoken at all.

Settings › Voice › When behind chooses (aron/tts.py _fit): "Say it shorter" (both, the default),
"Leave out what matters least" (Luna alone), or "Leave out what is 30 s late" (neither: the page
drops whatever sentence would start 30 s late). With Luna in play it scores every clip, kept on its
row for later study. The wall never changes, and the recording and the website still get every
clip whole: only the room hears it shorter or not at all (aron/tts.py _say_whole).

Nothing but a line of the clip's own language can reach the voice: the shortener answers in JSON
(structured output, no thinking), and check() keeps its line only when it is one line, clearly
shorter, made mostly of the clip's own words, with as many negations. A note, reasoning, another
language, a refusal, an error or a late answer: the clip is said as it was.

Measured 2026-12-07 on Sunday evening's English guest (2026-12-06, 18:42-19:08, 343 sentences
voiced in Romanian; to keep up the voice needed 1.31x; validation/results/2026-12-07-fast-speaker):
on 60 lines judged blind on meaning (grammar changes allowed), what the voice would say kept the
meaning of every line (5 shifted slightly; 7 said whole) at 74% of the length; Sonnet answered in
1.4 s, 1.9 s at the 90th percentile, for $0.0013 a line. Luna ranks lines much as one judge does
(AUC 0.87). Replayed through the page's pace (player.js): 90% of sentences within 24 s of his first
word (37 s before), 4% of the speech left out (9%, five sentences that carried the sermon among
them), past 1.1x a fifth of the time (four fifths).

    CT_VOICE_SHORTEN        on (default) | off: the server neither shortens nor leaves out, whatever
                            the page chooses
    CT_VOICE_SHORTEN_MODEL  claude-sonnet-5-5 (default; any Claude model)
"""
import json
import os
import re
import time
import unicodedata

import costs
import languages
import outbound

ON = (os.environ.get("CT_VOICE_SHORTEN") or "on").strip().lower() not in ("0", "off", "false", "no")
CLAUDE_MODEL = os.environ.get("CT_VOICE_SHORTEN_MODEL") or "claude-sonnet-5-5"
OPENAI_MODEL = "gpt-6.1-terra"
OPENAI_EFFORT = "low"   # Terra's reasoning; its lowest
LUNA_MODEL = os.environ.get("CT_ROUTER_MODEL", "gpt-6-luna")
CHAT_URL = "https://api.openai.com/v1/chat/completions"
DECISIONS_URL = "https://api.openai.com/v1/decisions"

CUT_AT_S = 6.0          # said shorter past this far behind its moment (where the page's pace starts to rise)
SHED_AT_S = 12.0        # left out past this far behind, when it matters little
SHED_BAR = 1.8          # Luna's score under which a clip matters little (0-3). Asked with the voice's
                        # line alone the scores run higher than with his words beside it (the lab's 1.5):
                        # under 1.8 lies a third of the speech, as with 1.5 there (replay.py)
MIN_CHARS = 60          # a shorter clip has little to cut
EARLIER = 2             # clips said before, as the shortener's context
IMP_EARLIER = 4         # and as Luna's (the Router gate's four)
CALL_TIMEOUT_S = 5.0    # the longest any answer is waited for
MIN_TIME_S = 1.5        # asked only with this long left before the voice needs the clip (1.4 s median)
IMP_TIMEOUT_S = 1.0
LINE = " (the shortened line)"

# The answer's shape: one field. Nothing outside it is read.
SCHEMA = {"type": "object", "properties": {"line": {"type": "string"}},
          "required": ["line"], "additionalProperties": False}
# Sonnet 5.5 refuses "disabled": with no tools, "between_tools" means no thinking (translate_claude);
# Haiku 5.5 takes "disabled" at low effort.
THINKING_OFF = {"claude-sonnet-5-5": {"type": "between_tools"}, "claude-haiku-5-5": {"type": "disabled"}}


def backend():
    """Which model shortens: Claude with an Anthropic key, else Terra with an OpenAI key, else none."""
    if not ON:
        return None
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return None


def can_leave_out():
    return ON and bool(os.environ.get("OPENAI_API_KEY"))


def _name(code, other):
    return languages.CAPTION.get(str(code or "").lower(), other)


def system(lang):
    T = _name(lang, "the line's language")
    return (f"You shorten lines of a live {T} translation of a sermon, for a voice that has fallen behind the "
            "preacher. Shorten mostly by deleting words: repetitions, fillers, asides and the least necessary "
            "details. Keep the words you keep in their order; where a cut leaves the grammar broken you may mend "
            "it (a word's ending, a small linking word), but do not rephrase and add nothing the line does not "
            f"say. What is left must keep the line's meaning and read as natural {T}. Leave a Bible quotation "
            "whole. Never drop or change a negation or who does what to whom. Aim for about half of the length. "
            "If nothing can go without losing the meaning, return the line unchanged. Answer with the shortened "
            f"{T} line only.")


def user(line, earlier=()):
    earlier = [e for e in earlier if e][-EARLIER:]
    return ("Earlier lines: " + " ".join(earlier) + "\n" if earlier else "") + "The line: " + line


# ---- the check ---------------------------------------------------------------------------------
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*|\d+")
_MARKUP = re.compile(r"[\[\]{}<>*#_|⟦⟧⟫\\]")
NEW_WORDS = 0.3         # at most this share of the line's words may be new (a mended ending, a little word)...
NEW_MIN = 2             # ...or this many, whichever is more
SHORTER = 0.97          # it must be at least this much shorter to be worth saying instead
SHORTEST = 0.3          # and no shorter than this: the meaning cannot survive that
# Negations, for the languages a service has been voiced in; elsewhere the prompt alone guards them.
NEGATIONS = {"ro": ({"nu", "nici", "niciodată", "nimeni", "nimic", "fără", "nicăieri", "niciun", "nicio"},
                    ("n-", "nu-")),
             "en": ({"not", "no", "never", "nobody", "nothing", "none", "nor", "neither", "without", "cannot",
                     "nowhere"}, ())}


def _words(text):
    return [w.lower() for w in _WORD.findall(text)]


def _negations(words, lang):
    exact, starts = NEGATIONS.get(str(lang or "").lower(), (None, ()))
    if exact is None:
        return None
    return sum(1 for w in words if w in exact or w.startswith(starts) or w.endswith(("n't", "n’t")))


def check(original, short, lang=None):
    """`short` as the voice should say it instead of `original`, or None: say the original."""
    if not isinstance(short, str):
        return None
    line = short.strip()
    if not line or "\n" in line or _MARKUP.search(line) and not _MARKUP.search(original):
        return None
    if any(unicodedata.category(c) in ("Cc", "Cf") for c in line):
        return None                       # a soft hyphen or other invisible mark the voice may sound
    if len(line) > SHORTER * len(original.strip()) or len(line) < SHORTEST * len(original.strip()):
        return None
    ow, sw = _words(original), _words(line)
    if not sw:
        return None
    have = set(ow)
    if sum(1 for w in sw if w not in have) > max(NEW_MIN, NEW_WORDS * len(sw)):
        return None                       # another language, a note, a rewrite
    n_was, n_now = _negations(ow, lang), _negations(sw, lang)
    if n_was is not None and n_now != n_was:
        return None                       # a negation went, came, or only changed form: said whole, to be safe
    return line


# ---- the calls ---------------------------------------------------------------------------------
_anthropic = None
_session = None


def _claude(sys_text, user_text, timeout):
    global _anthropic
    if _anthropic is None:
        _anthropic = outbound.claude(timeout=CALL_TIMEOUT_S, max_retries=0)
    kwargs = dict(model=CLAUDE_MODEL, max_tokens=600, system=sys_text,
                  output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                  messages=[{"role": "user", "content": user_text}])
    if CLAUDE_MODEL in THINKING_OFF:
        kwargs["thinking"] = THINKING_OFF[CLAUDE_MODEL]
    r = _anthropic.with_options(timeout=timeout).messages.create(**kwargs)
    u = r.usage
    costs.llm(CLAUDE_MODEL, prompt=(u.input_tokens or 0) + (u.cache_read_input_tokens or 0),
              cached=u.cache_read_input_tokens or 0, output=u.output_tokens or 0, line="Voice shortener")
    if r.stop_reason != "end_turn":
        return None, r.stop_reason        # refused, or cut off: say it whole
    return "".join(b.text for b in r.content if b.type == "text"), None


def _openai(sys_text, user_text, timeout):
    global _session
    if _session is None:
        _session = outbound.session()
    body = {"model": OPENAI_MODEL, "reasoning_effort": OPENAI_EFFORT, "max_completion_tokens": 2000,
            "messages": [{"role": "system", "content": sys_text}, {"role": "user", "content": user_text}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "line", "strict": True, "schema": SCHEMA}}}
    r = _session.post(CHAT_URL, json=body, headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                      timeout=(3, timeout))
    r.raise_for_status()
    j = r.json()
    u = j.get("usage") or {}
    costs.llm(OPENAI_MODEL, prompt=u.get("prompt_tokens") or 0,
              cached=(u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
              output=u.get("completion_tokens") or 0, line="Voice shortener")
    choice = (j.get("choices") or [{}])[0]
    if choice.get("finish_reason") != "stop":
        return None, choice.get("finish_reason")
    return (choice.get("message") or {}).get("content") or "", None


def shorten(line, earlier=(), lang=None, timeout=CALL_TIMEOUT_S):
    """(the line to say instead, or None to say it whole; {"ms", "why"?, "model"})."""
    which = backend()
    if which is None or timeout < MIN_TIME_S:
        return None, {"why": "off" if which is None else "no time"}
    t0 = time.perf_counter()
    info = {"model": CLAUDE_MODEL if which == "claude" else OPENAI_MODEL}
    try:
        text, stop = (_claude if which == "claude" else _openai)(system(lang), user(line, earlier),
                                                                 min(timeout, CALL_TIMEOUT_S))
    except Exception as exc:                       # noqa: BLE001 -- any failure: said whole
        info.update(ms=round(1000 * (time.perf_counter() - t0)), why=type(exc).__name__)
        return None, info
    info["ms"] = round(1000 * (time.perf_counter() - t0))
    if stop is not None:
        info["why"] = str(stop)
        return None, info
    try:
        answer = json.loads(text).get("line")
    except (ValueError, AttributeError):
        info["why"] = "not json"
        return None, info
    out = check(line, answer, lang)
    if out is None:
        info["why"] = "unchanged" if isinstance(answer, str) and answer.strip() == line.strip() else "checked out"
    return out, info


# ---- how much it matters -------------------------------------------------------------------------
def importance_question(lang):
    T = _name(lang, "another language")
    return {"type": "choice", "name": "imp",
            "instructions": f"A sermon in a church is translated live into {T} and spoken aloud by a voice that "
                            "cannot keep up with a fast preacher, so some lines must be left out of the voice. How "
                            "much would a listener who hears only the voice lose if the NEWEST segment were left out?",
            "choices": [{"value": "essential", "description": "essential: the main point -- the sermon's question "
                         "or its answer, a Bible verse read or cited, a claim the rest depends on, a call to respond"},
                        {"value": "useful", "description": "useful: an explanation, an example or a step in the "
                         "argument that helps, though the main point survives without it"},
                        {"value": "skippable", "description": "skippable: little or nothing -- a filler or aside, "
                         "an 'amen' or 'yes?' to the room, a false start or a fragment, a joke, a line that repeats "
                         "the one before, a remark about the sermon itself"}]}


def importance_input(line, earlier=()):
    earlier = [e for e in earlier if e][-IMP_EARLIER:]
    return ("Earlier, spoken by the voice: " + " ".join(earlier) + "\n\n" if earlier else "") + \
        "Newest segment: " + line


def importance(line, earlier=(), lang=None, timeout=IMP_TIMEOUT_S):
    """(3 x P(essential) + 1.5 x P(useful), or None with no answer; ms)."""
    global _session
    if not can_leave_out():
        return None, 0
    if _session is None:
        _session = outbound.session()
    t0 = time.perf_counter()
    try:
        r = _session.post(DECISIONS_URL, headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                          json={"model": LUNA_MODEL, "input": importance_input(line, earlier),
                                "questions": [importance_question(lang)]}, timeout=(2, timeout))
        r.raise_for_status()
        j = r.json()
        u = j.get("usage") or {}
        costs.llm(LUNA_MODEL, prompt=u.get("input_tokens") or 0,
                  cached=(u.get("input_tokens_details") or {}).get("cached_tokens") or 0,
                  output=u.get("output_tokens") or 0, line="Voice shortener")
        a = j["answers"][0]
        p = {x["value"]: x["probability"] for x in a["probabilities"]}
        score = 3 * p.get("essential", 0) + 1.5 * p.get("useful", 0)
    except Exception:                              # noqa: BLE001 -- no opinion: it is spoken
        return None, round(1000 * (time.perf_counter() - t0))
    return round(score, 3), round(1000 * (time.perf_counter() - t0))
