"""The projector's wallpaper: one picture behind the captions, kept beside the operator's
settings so it survives a restart. The operator's page uploads it; every projector shows
it, on this computer and (CT_LAN=1) on others. Its id is a hash of the picture, and the
`wallpaper` setting holds it, so a projector hears of a new one with the wall's pace.

Pictures only, told by their first bytes: PNG, JPEG, WebP or GIF. No SVG: it can carry script.
"""
import hashlib
import os

NAME = "projector-wallpaper"
MAX_BYTES = 25 * 1024 * 1024


def kind(raw):
    """The picture's MIME type, or None if it is not one we show."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def path(folder):
    return os.path.join(folder, NAME)


def save(folder, raw):
    """Keep `raw` as the wallpaper. Its id, or ValueError saying why not."""
    if not raw:
        raise ValueError("no picture received")
    if len(raw) > MAX_BYTES:
        raise ValueError(f"the picture is over {MAX_BYTES // (1024 * 1024)} MB")
    if not kind(raw):
        raise ValueError("not a PNG, JPEG, WebP or GIF picture")
    os.makedirs(folder, exist_ok=True)
    tmp = path(folder) + ".part"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, path(folder))          # never a half-written picture
    return hashlib.sha256(raw).hexdigest()[:12]


def load(folder):
    """(bytes, MIME type) of the wallpaper, or None."""
    try:
        with open(path(folder), "rb") as f:
            raw = f.read()
    except OSError:
        return None
    t = kind(raw)
    return (raw, t) if t else None


def remove(folder):
    try:
        os.remove(path(folder))
    except FileNotFoundError:
        pass
