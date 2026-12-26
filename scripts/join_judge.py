"""Where one caption meets the next: is the full stop between them a mistake, and do quoted words go on past
the mark that closed them? These are the questions; when each is asked and what is done with its answer is
in aron/pipeline/joins.py.

  doubt     Luna (the Router's Decisions API) sees the join as it stands and each way it may be mended, and
            says which is printed right; and whether the new caption could begin a sentence. Both are asked
            in either order, so a liking for the first choice or the last cancels out. One score comes of it.
  spelling  Luna sees the join with a capital and with a small letter: is the first word a name?
  stop      MODEL says with one digit whether a comma, no mark, or the full stop belongs there
  quote     MODEL says with one digit whether the new caption is still the quoted words

Luna points, MODEL decides. On three recordings the design had never met she pointed at 122 of 140 stray
full stops and at 108 of 509 sound ones; gpt-6.2-sol then took off 100 of the 122 and 4 of the 108,
gpt-6.1-terra 72 and 2. Luna deciding alone broke sound sentences. The wordings are the ones measured
(validation/results/2026-12-23-caption-joins), word for word: change them and measure again. English and
Romanian are asked as they were then. Elsewhere MODEL is also told to go by the text as it is printed:
Japanese and Korean, and at times Turkish or Hindi, close a sentence with its verb where the speech runs
on, and the next caption is then a sentence too (2026-12-24-joins-every-language).

    CT_JOIN_JUDGE        on (default) | log (asked, and noted in the session record; nothing changes) | off
    CT_JOIN_JUDGE_MODEL  gpt-6.2-sol (default; any OpenAI model of the Model menu)
"""
import math
import os
import time

import costs
import languages
import router_gate
import translate_openai

MODEL = os.environ.get("CT_JOIN_JUDGE_MODEL") or "gpt-6.2-sol"
if MODEL not in translate_openai.OPENAI_MODELS:
    print(f"[join] CT_JOIN_JUDGE_MODEL {MODEL!r} is not one of {', '.join(translate_openai.OPENAI_MODELS)}: gpt-6.2-sol judges", flush=True)
    MODEL = "gpt-6.2-sol"
MODEL_S = 4.0                      # joins.py waits no longer
LINE = "Punctuation"               # in the costs


def _head(S, T):
    return (f"A {S} sermon is translated live into {T} and shown on a church screen as one running text, a few words at a time. A sentence often takes several "
            "captions, so the NEW CAPTION may stop before its own sentence ends; that does not matter here.")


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
    return {"type": "choice", "name": tag, "instructions": _head(S, T) + " "
            "The speech recogniser puts a full stop where the preacher pauses, and now and then that is in the middle of a sentence. "
            "Look only at how the NEW CAPTION begins and what its first words hang on.",
            "choices": [
                {"value": "own", "description": "it begins a sentence of its own, finished here or in captions still to come: a statement, a question, a command, "
                 "a prayer, a short answer, words that introduce a quotation. And, But, Or, So or Because may begin one"},
                {"value": "tail", "description": "it is the tail of the SENTENCE ON THE SCREEN and could not begin a sentence in good prose: a clause or phrase that "
                 "hangs on that sentence's words (a relative clause, a purpose, a comparison, one more item of its list, an infinitive its verb asks for), cut off "
                 "by a stray full stop"}][::step]}


def _stop(S, T, printed=False):
    return _head(S, T) + (
        "\n\nThe recogniser ends a sentence wherever the preacher pauses, now and then in the middle of one. Look at the mark at the end of the SENTENCE ON THE SCREEN, "
        "and decide as a careful book editor would, one who keeps the preacher's own short sentences and changes a mark only where it is a mistake.\n\n"
        "1 = the mark is a mistake, and a comma belongs there: the NEW CAPTION is the rest of the same sentence, set off by a comma\n"
        "2 = the mark is a mistake, and nothing belongs there: the NEW CAPTION runs straight on from the last word\n"
        "3 = the mark stays: the NEW CAPTION begins a sentence of its own, finished here or in captions still to come (a statement, a question, a command, a prayer, "
        "a short answer, an exclamation, words that introduce a quotation). And, But, Or, So or Because may begin one\n\n"
        "It is a mistake when the NEW CAPTION could not begin a sentence in good prose (a purpose, a relative clause, a comparison, one more item of a list, a phrase of "
        "place, time or manner, a second verb that shares the subject), or when the SENTENCE ON THE SCREEN is not whole without it (an \"if\" or a \"once\" still waiting "
        "for its main clause, a subject still waiting for its verb).\n\n"
        + (f"The marks are those of the {T} text, as it is printed. It may have closed a sentence where the {S} runs on: where the SENTENCE ON THE SCREEN and "
           f"the NEW CAPTION are each a whole sentence in {T}, answer 3.\n\n" if printed else "") +
        "If you are not sure, answer 3. Answer with the digit alone.")


def _quote(S, T):
    return _head(S, T) + (
        "\n\nThe QUOTATION ON THE SCREEN (Bible words read or cited, a poem, or words someone said) has just been closed with a quotation mark. The recogniser closes a "
        "quotation at the first pause, often before the quoted words are over. Decide whose words the NEW CAPTION is.\n\n"
        "1 = the quoted words going on: the next words of the same verse, passage or poem (recall how it goes on, and allow for a word misheard or translated "
        "freely), or the same person still speaking or praying\n"
        "2 = anything else: the preacher's own comment, explanation, question, application or prayer; the story around the quoted words going on, who did or said "
        "what next; another quotation; another person's answer\n\n"
        "If you are not sure, answer 2. Answer with the digit alone.")


def _shown(data, S, T):
    what = "QUOTATION" if data["ask"] == "quote" else "SENTENCE"
    return ((f"Earlier on the screen: {data['earlier']}\n\n" if data.get("earlier") else "")
            + f"{what} ON THE SCREEN ({T}): {data['on']}\nas it was spoken ({S}): {data['on_src']}\n\n"
              f"NEW CAPTION ({T}): {data['new']}\nas it was spoken ({S}): {data['new_src']}")


def _lg(p):
    p = min(0.999, max(0.001, p))
    return math.log(p / (1 - p))


def _luna(data, S, T, timeout):
    ways, doubt = data["ways"], data["ask"] == "doubt"
    p = router_gate.answers(_shown(data, S, T), [_which(S, T, ways, "f"), _which(S, T, ways[::-1], "b"),
                                                 *((_tail(S, T, "t1"), _tail(S, T, "t2", -1)) if doubt else ())], timeout, LINE)
    if any(x is None for x in p.values()):
        return None                                      # refused
    right = {way: round((p["f"][str(n)] + p["b"][str(len(ways) + 1 - n)]) / 2, 4) for n, (way, _) in enumerate(ways, 1)}
    if not doubt:
        return {"small": right["comma, small"] + right["none, small"] > right["comma, capital"] + right["none, capital"]}
    tail = round((p["t1"]["tail"] + p["t2"]["tail"]) / 2, 4)
    return {"s": round((_lg(1 - right["keep"]) + _lg(tail)) / 2, 3), "tail": tail, **right}


def _model(data, S, T):
    told = _quote(S, T) if data["ask"] == "quote" else _stop(S, T, printed=data["lang"] not in ("en", "ro"))
    text, used = translate_openai.short_answer(MODEL, told, _shown(data, S, T), MODEL_S)
    costs.llm(MODEL, **used, line=LINE)
    return {"digit": text[0]} if text[:1] in ("1", "2", "3") else None


def answer(data, timeout=1.2):
    """data: a question of joins.py (Joins._question). -> doubt: {"s": the score, "tail" and each way: P};
    spelling: {"small": a small letter belongs there}; stop, quote: {"digit"}; each with "ms". None: no
    opinion. timeout: Luna's."""
    t0 = time.perf_counter()
    S, T = (languages.CAPTION.get(str(data.get(k) or "").lower(), "the other language") for k in ("src_lang", "lang"))
    out = _luna(data, S, T, timeout) if data["ask"] in ("doubt", "spelling") else _model(data, S, T)
    return out and {**out, "ms": round(1000 * (time.perf_counter() - t0))}
