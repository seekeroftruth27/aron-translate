"""Talk over music, for Gate music on Loose (aron/mic.py): how much a window sounds like someone
talking rather than singing, from YAMNet's embedding of it.

YAMNet runs in the page (app/static/operator/sensors.js), which sends its 1024-number embedding
with each music reading, packed: one byte a number, each round(v / top * 255), base64, and `top`
(YAMNet's are never below 0). The head is a logistic regression on it, its scaling folded into
the weights (aron/talk_weights.py, written by validation/results/2026-12-09-talk-over-music/
train_head.py: the data, labels and results are there). It is kept here, not in the page: the
page measures, the server decides.
"""
import base64
import binascii
import math

import numpy as np

from .talk_weights import B, W

DIMS = 1024
_W = np.asarray(W, dtype=np.float64)


def unpack(emb, top):
    """The embedding the page packed, or None when it is not one."""
    if not isinstance(emb, str) or len(emb) > 2 * DIMS or isinstance(top, bool) or not isinstance(top, (int, float)) \
            or not 0 <= top <= 1000:                                   # NaN fails too
        return None
    try:
        raw = base64.b64decode(emb, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(raw) != DIMS:
        return None
    return np.frombuffer(raw, dtype=np.uint8).astype(np.float64) * (top / 255.0)


def talk(emb, top):
    """0 (a song) to 1 (talk), or None without an embedding to judge."""
    v = unpack(emb, top)
    if v is None:
        return None
    z = float(v @ _W) + B
    return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, z))))
