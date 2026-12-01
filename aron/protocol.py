"""The channel's messages, protocol 1 (V3-DESIGN.md §6, §15): reading what a client
sent. Nothing here trusts it."""
import json

PROTOCOL = 1
TOPICS = ("status", "settings", "attendant", "wall", "mic", "voice", "log", "transcript")
MESSAGE_MAX = 64 * 1024
CID_MAX = 64


class Bad(ValueError):
    """Not a message of this protocol."""


def parse(text):
    """One client message -> a dict of known shape, or Bad."""
    if not isinstance(text, str) or len(text) > MESSAGE_MAX:
        raise Bad("not a text message of a reasonable size")
    try:
        m = json.loads(text)
    except (ValueError, RecursionError):
        raise Bad("not JSON") from None
    if not isinstance(m, dict):
        raise Bad("not an object")
    t = m.get("type")
    if t == "hello":
        topics = m.get("topics")
        if not isinstance(topics, list) or not all(isinstance(x, str) for x in topics) or len(topics) > 32:
            raise Bad("topics")
        since = m.get("since")
        if since is not None:
            if not (isinstance(since, dict) and isinstance(since.get("epoch"), str) and _int(since.get("seq"))):
                raise Bad("since")
            since = (since["epoch"], since["seq"])
        return {"type": t, "protocol": m.get("protocol"), "client": _name(m.get("client")), "view": m.get("role") == "view",
                "topics": [x for x in TOPICS if x in topics], "since": since}
    if t == "cmd":
        args = m.get("args", {})
        if not isinstance(args, dict):
            raise Bad("args")
        return {"type": t, "cid": _name(m.get("cid")), "name": _name(m.get("name")), "args": args}
    if t == "sensor":
        if not isinstance(m.get("data"), dict):
            raise Bad("data")
        at = m.get("t")
        if at is not None and (isinstance(at, bool) or not isinstance(at, (int, float)) or not abs(at) < 1e15):
            raise Bad("t")
        return {"type": t, "name": _name(m.get("name")), "t": at, "data": m["data"]}
    if t == "pong":
        return {"type": t}
    raise Bad("type")


def _int(x):
    return isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 2 ** 53


def _name(x):
    if not isinstance(x, str) or not 0 < len(x) <= CID_MAX or not x.isprintable():
        raise Bad("name")
    return x


def dump(type_, **fields):
    return json.dumps({"type": type_, **fields}, ensure_ascii=False, separators=(",", ":"))
