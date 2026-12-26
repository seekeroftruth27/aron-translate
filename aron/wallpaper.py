"""The projector's wallpaper: one picture behind the captions, on every projector, on this
computer and (CT_LAN=1) on others. CT_PROJECTOR_WALLPAPER in .env names it. Its id is a hash of
the picture and goes out with the wall's pace, so a projector shows the one there is now.

Pictures only, told by their first bytes: PNG, JPEG, WebP or GIF. No SVG: it can carry script.
"""
import hashlib
import os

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


def _id(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError(f"the picture is over {MAX_BYTES // (1024 * 1024)} MB")
    if not kind(raw):
        raise ValueError("not a PNG, JPEG, WebP or GIF picture")
    return hashlib.sha256(raw).hexdigest()[:12]


def named(spec, folders):
    """The picture CT_PROJECTOR_WALLPAPER names, a path, or a file in one of `folders` (beside the
    .env): (its path, its id). ValueError says why not."""
    paths = list(dict.fromkeys(os.path.abspath(os.path.join(f, os.path.expanduser(spec))) for f in folders))
    at = next((p for p in paths if os.path.isfile(p)), None)
    if at is None:
        raise ValueError("there is no file " + " or ".join(paths))
    try:
        with open(at, "rb") as f:
            return at, _id(f.read(MAX_BYTES + 1))
    except OSError as exc:
        raise ValueError(f"{at} could not be read: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise ValueError(f"{at}: {exc}") from None


def load(at):
    """(bytes, MIME type) of the picture kept there, or None."""
    try:
        with open(at, "rb") as f:
            raw = f.read(MAX_BYTES)
    except OSError:
        return None
    t = kind(raw)
    return (raw, t) if t else None
