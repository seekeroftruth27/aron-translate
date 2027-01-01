"""Is the full stop between two captions a mistake? Luna's part of it (the Router's Decisions API), asked beside
the Router's two questions as a packet comes; what is done with her answer is in aron/pipeline/joins.py.

She sees the join as it stands and each way it may be mended, and says which is printed right; and whether the
new caption could begin a sentence. Both are asked in either order, so a liking for the first choice or the
last cancels out. One score comes of it.

Luna points, the Model decides: it writes the packet and the mark before it (translate_claude.MARK_RULE). She
pointed at 122 of 140 stray full stops and at 108 of 509 sound ones; deciding alone she broke sound sentences.
The wordings are the ones measured (validation/results/2026-12-23-caption-joins), word for word: change them
and measure again.

    CT_JOIN_JUDGE   on (default) | off: the marks between captions stay as Soniox sets them
"""
import math
import time

import languages
import router_gate

LINE = "Punctuation"               # in the costs
# The models that set the mark before a line better than Soniox does. Wrong marks of 929 on five recordings
# (validation/results/2026-12-26-the-mark-first), Soniox alone 86: gemini-3.8-flash 31 (but 1.6 s a line),
# gpt-6.2-sol and gpt-6.1-terra 35, gpt-6-sol 57, claude-sonnet-5-5 71. The others are not asked, and Soniox's
# marks stay: gemini-3.5-flash-lite 79, claude-haiku-5-5 90, claude-haiku-4-5 106, gpt-6-luna 108.
MODELS = ("gpt-6.2-sol", "gpt-6.2-sol-fast", "gpt-6.1-terra", "gpt-6.1-terra-fast", "gemini-3.8-flash", "gpt-6-sol", "gpt-6-sol-fast",
          "claude-sonnet-5-5")


def _which(S, T, ways, tag):
    """The join printed each way: which is right?"""
    return {"type": "choice", "name": tag, "instructions":
            f"A {S} sermon is translated live into {T} and shown on a church screen as one running text, a short caption at a time, so the text may stop in the "
            "middle of a sentence at its end; that is no mistake. The speech recogniser puts a full stop, or closes a quotation, where the preacher pauses, "
            "and now and then that is in the wrong place. The same place in the text is printed here in several ways that differ only in punctuation and capitals. "
            "Which one is printed correctly, as a careful book editor would leave it?",
            "choices": [{"value": str(n), "description": text} for n, (_, text) in enumerate(ways, 1)]}


def _tail(S, T, tag, step=1):
    """Could the new caption begin a sentence?"""
    return {"type": "choice", "name": tag, "instructions":
            f"A {S} sermon is translated live into {T} and shown on a church screen as one running text, a few words at a time. A sentence often takes several "
            "captions, so the NEW CAPTION may stop before its own sentence ends; that does not matter here. "
            "The speech recogniser puts a full stop where the preacher pauses, and now and then that is in the middle of a sentence. "
            "Look only at how the NEW CAPTION begins and what its first words hang on.",
            "choices": [
                {"value": "own", "description": "it begins a sentence of its own, finished here or in captions still to come: a statement, a question, a command, "
                 "a prayer, a short answer, words that introduce a quotation. And, But, Or, So or Because may begin one"},
                {"value": "tail", "description": "it is the tail of the SENTENCE ON THE SCREEN and could not begin a sentence in good prose: a clause or phrase that "
                 "hangs on that sentence's words (a relative clause, a purpose, a comparison, one more item of its list, an infinitive its verb asks for), cut off "
                 "by a stray full stop"}][::step]}


def _shown(data, S, T):
    return ((f"Earlier on the screen: {data['earlier']}\n\n" if data.get("earlier") else "")
            + f"SENTENCE ON THE SCREEN ({T}): {data['on']}\nas it was spoken ({S}): {data['on_src']}\n\n"
              f"NEW CAPTION ({T}): {data['new']}\nas it was spoken ({S}): {data['new_src']}")


def _lg(p):
    p = min(0.999, max(0.001, p))
    return math.log(p / (1 - p))


def doubt(data, timeout=1.2):
    """data: a question of joins.py (Joins.question). -> {"s": how likely the mark is a mistake, over joins.DOUBT it
    is doubted, "tail" and each way: P, "ms"}; None: no opinion."""
    t0 = time.perf_counter()
    S, T = (languages.CAPTION.get(str(data.get(k) or "").lower(), "the other language") for k in ("src_lang", "lang"))
    ways = data["ways"]
    p = router_gate.answers(_shown(data, S, T), [_which(S, T, ways, "f"), _which(S, T, ways[::-1], "b"), _tail(S, T, "t1"), _tail(S, T, "t2", -1)], timeout, LINE)
    if any(x is None for x in p.values()):
        return None                                      # refused
    right = {way: round((p["f"][str(n)] + p["b"][str(len(ways) + 1 - n)]) / 2, 4) for n, (way, _) in enumerate(ways, 1)}
    tail = round((p["t1"]["tail"] + p["t2"]["tail"]) / 2, 4)
    return {"s": round((_lg(1 - right["keep"]) + _lg(tail)) / 2, 3), "tail": tail, **right, "ms": round(1000 * (time.perf_counter() - t0))}
