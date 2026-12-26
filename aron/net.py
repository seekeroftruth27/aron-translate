"""Runs Áron's two sound models (app/models: YAMNet and CAM++) with numpy alone.

They are ONNX files, and the browser ran them with onnxruntime-web until 2026-12-24. On the
server numpy is there already, and onnxruntime would be one more program library to ship, with
its own Windows runtime. So this reads the file and works through its steps. It knows the
operations those two models use and no others: a model that needs more is refused as it is read.
Its answers are onnxruntime's to about one part in a million (tests/test_sound.py keeps
onnxruntime's own answers), and a run is 22 ms for YAMNet's second of sound, 290 ms for CAM++'s
four seconds, on one core of a Raspberry Pi 5.

    net = Net(path)
    net(x) -> its outputs, in the file's order

What does not depend on the sound is worked out once: at load, and for a new length of sound at
its first run. numpy lets other threads run while it multiplies.
"""
import math
import struct

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

TYPES = {1: "<f4", 6: "<i4", 7: "<i8", 9: "?", 10: "<f2", 11: "<f8"}      # ONNX's numbers for them


# ---- the file (protobuf; the field numbers are onnx.proto's) ------------------------------
def _varint(b, i):
    v = s = 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return v, i


def _fields(b):
    """(field, wire type, value) of a message, in order."""
    i = 0
    while i < len(b):
        key, i = _varint(b, i)
        wire = key & 7
        if wire == 0:
            v, i = _varint(b, i)
        elif wire == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif wire in (1, 5):
            n = 8 if wire == 1 else 4
            v, i = b[i:i + n], i + n
        else:
            raise ValueError("not an ONNX file")
        yield key >> 3, wire, v


def _ints(wire, v):
    out, i = [], 0
    if wire == 0:
        out = [v]
    else:
        while i < len(v):
            x, i = _varint(v, i)
            out.append(x)
    return [x - (1 << 64) if x >> 63 else x for x in out]


def _text(v):
    return bytes(v).decode("utf-8")


def _tensor(b):
    dims, kind, raw, name, vals = [], 1, None, "", []
    for f, wire, v in _fields(b):
        if f == 1:
            dims += _ints(wire, v)
        elif f == 2:
            kind = v
        elif f == 4:
            vals += np.frombuffer(v, "<f4").tolist()
        elif f in (5, 7):
            vals += _ints(wire, v)
        elif f == 8:
            name = _text(v)
        elif f == 9:
            raw = v
    if kind not in TYPES:
        raise ValueError(f"numbers of type {kind}")
    return name, (np.frombuffer(raw, TYPES[kind]) if raw is not None else np.array(vals, TYPES[kind])).reshape(dims)


def _attribute(b):
    name, value, ints = "", None, []
    for f, wire, v in _fields(b):
        if f == 1:
            name = _text(v)
        elif f == 2:
            value = struct.unpack("<f", v)[0]
        elif f == 3:
            value = _ints(wire, v)[0]
        elif f == 5:
            value = _tensor(v)[1]
        elif f == 8:
            ints += _ints(wire, v)
    return name, ints or value


def _node(b):
    ins, outs, op, attrs = [], [], "", {}
    for f, _, v in _fields(b):
        if f == 1:
            ins.append(_text(v))
        elif f == 2:
            outs.append(_text(v))
        elif f == 4:
            op = _text(v)
        elif f == 5:
            name, value = _attribute(v)
            attrs[name] = value
    if op != "Constant" and op not in OPS:
        raise ValueError(f"the operation {op}")
    return op, ins, outs, attrs


# ---- the operations -----------------------------------------------------------------------
PART = 1 << 17                 # numbers in one multiplication: little memory, and what a processor keeps at hand


def _spread(v, ndim):
    """One number a channel, to go with (batch, channel, ...)."""
    return v.reshape((-1,) + (1,) * (ndim - 2))


def _conv(x, w, b=None, *, strides=None, pads=None, dilations=None, group=1, kernel_shape=None):
    nd, k = x.ndim - 2, w.shape[2:]
    step, spread, pads = strides or [1] * nd, dilations or [1] * nd, pads or [0] * 2 * nd
    if any(pads):
        x = np.pad(x, [(0, 0), (0, 0)] + [(pads[i], pads[nd + i]) for i in range(nd)])
    size = [(x.shape[2 + i] - (k[i] - 1) * spread[i] - 1) // step[i] + 1 for i in range(nd)]
    batch, channels, out = x.shape[0], x.shape[1], w.shape[0]

    def tapped(at):
        """The sound under one number of the kernel, for every place the kernel is put."""
        return x[(slice(None), slice(None)) + tuple(
            slice(at[i] * spread[i], at[i] * spread[i] + (size[i] - 1) * step[i] + 1, step[i]) for i in range(nd))]

    if group == channels == out and channels > 1:            # each channel by itself
        y = np.zeros((batch, out, *size), x.dtype)
        part = np.empty_like(y)
        for at in np.ndindex(*k):
            y += np.multiply(tapped(at), _spread(w[(slice(None), 0) + at], x.ndim), out=part)
    elif group != 1:
        raise ValueError("a convolution in groups")
    elif channels == 1 and nd == 1 and spread == [1]:        # one channel into many: each its own filter
        y = w[:, 0] @ sliding_window_view(x[:, 0], k[0], axis=1)[:, ::step[0]].transpose(0, 2, 1)
    else:                                                    # every channel into every one: a multiplication, in parts
        taps, y = math.prod(k), np.empty((batch, out, *size), x.dtype)
        w = np.moveaxis(w.reshape(out, channels, taps), 2, 1).reshape(out, -1)
        many = max(1, PART * size[0] // (taps * channels * math.prod(size)))
        for i in range(0, size[0], many):
            part = np.stack([tapped(at)[:, :, i:i + many] for at in np.ndindex(*k)], 1)
            y[:, :, i:i + many] = (w @ part.reshape(batch, taps * channels, -1)).reshape(batch, out, -1, *size[1:])
    if b is not None:
        y += _spread(b, x.ndim)
    return y


def _batch_norm(x, scale, b, mean, var, *, epsilon=1e-5, momentum=None):
    k = scale / np.sqrt(var + epsilon)
    y = x * _spread(k, x.ndim)
    y += _spread(b - mean * k, x.ndim)
    return y


def _average_pool(x, *, kernel_shape, strides, pads=None, ceil_mode=0, count_include_pad=0):
    (k,), (step,), n = kernel_shape, strides, x.shape[-1]
    if any(pads or ()):
        raise ValueError("a padded average")
    count = (n - k + (step - 1 if ceil_mode else 0)) // step + 1
    if (count - 1) * step >= n:
        count -= 1
    return np.stack([x[..., i * step:i * step + k].mean(-1) for i in range(count)], -1)


def _slice(x, starts, ends, axes=None, steps=None):
    at = [slice(None)] * x.ndim
    for i, axis in enumerate(range(len(starts)) if axes is None else axes):
        n, by = x.shape[int(axis)], 1 if steps is None else int(steps[i])
        end = int(ends[i])
        at[int(axis)] = slice(int(starts[i]), None if by < 0 and end < -n else end, by)
    return x[tuple(at)]


def _reshape(x, shape):
    return x.reshape([x.shape[i] if n == 0 else int(n) for i, n in enumerate(shape)])


def _unsqueeze(x, axes):
    for axis in sorted(int(a) % (x.ndim + len(axes)) for a in axes):
        x = np.expand_dims(x, axis)
    return x


def _reduce(fn):
    def run(x, *, axes=None, keepdims=1):
        return fn(x, axis=None if axes is None else tuple(axes), keepdims=bool(keepdims))
    return run


def _filled(shape, value=None):
    value = np.zeros(1, np.float32) if value is None else value
    return np.full([int(n) for n in shape], value.item(), value.dtype)


def _pad(x, pads, value=None):
    n = x.ndim
    return np.pad(x, [(int(pads[i]), int(pads[n + i])) for i in range(n)], constant_values=0 if value is None else value.item())


def _sigmoid(x):
    with np.errstate(over="ignore"):
        return 1 / (1 + np.exp(-x))


OPS = {
    "Add": np.add, "Sub": np.subtract, "Mul": np.multiply, "MatMul": np.matmul, "Sqrt": np.sqrt, "Log": np.log,
    "Ceil": np.ceil, "Where": np.where, "Equal": np.equal, "Sigmoid": _sigmoid,
    "Div": lambda a, b: a // b if a.dtype.kind == "i" else a / b,                    # sizes, never below 0
    "Pow": lambda a, b: np.power(a, b).astype(a.dtype), "Relu": lambda x: np.maximum(x, 0),
    "Max": lambda first, *more: first if not more else np.maximum(first, OPS["Max"](*more)),
    "Clip": lambda x, low=None, high=None: np.clip(x, low, high), "Cast": lambda x, to: x.astype(TYPES[to]),
    "Shape": lambda x: np.array(x.shape, np.int64), "Gather": lambda x, i, axis=0: np.take(x, i, axis),
    "Concat": lambda *parts, axis: np.concatenate(parts, axis), "Reshape": _reshape,
    "Transpose": lambda x, perm=None: np.transpose(x, perm), "Unsqueeze": _unsqueeze,
    "Squeeze": lambda x, axes=None: np.squeeze(x, None if axes is None else tuple(int(a) for a in axes)),
    "Slice": _slice, "Split": lambda x, sizes, axis=0: np.split(x, np.cumsum(sizes)[:-1], axis), "Pad": _pad,
    "Range": lambda start, end, by: np.arange(start.item(), end.item(), by.item(), start.dtype),
    "ConstantOfShape": _filled, "Conv": _conv, "BatchNormalization": _batch_norm, "AveragePool": _average_pool,
    "Expand": lambda x, shape: np.broadcast_to(x, np.broadcast_shapes(x.shape, tuple(int(n) for n in shape))),
    "GlobalAveragePool": lambda x: x.mean(tuple(range(2, x.ndim)), keepdims=True),
    "ReduceMean": _reduce(np.mean), "ReduceProd": _reduce(np.prod),
    "ReduceL2": _reduce(lambda x, **k: np.sqrt((x * x).sum(**k))),
}


def _run(node, have):
    op, ins, outs, attrs = node
    got = OPS[op](*[have[n] if n else None for n in ins], **attrs)
    return zip(outs, got if isinstance(got, list) else [np.asarray(got)])


class Net:
    """Any thread."""

    def __init__(self, path):
        with open(path, "rb") as f:
            graph = next((v for field, _, v in _fields(memoryview(f.read())) if field == 7), None)
        if graph is None:
            raise ValueError("not an ONNX file")
        nodes, known, ins, self.outputs = [], {}, [], []
        for field, _, v in _fields(graph):
            if field == 1:
                nodes.append(_node(v))
            elif field == 5:
                name, value = _tensor(v)
                known[name] = value
            elif field in (11, 12):
                (ins if field == 11 else self.outputs).append(next(_text(x) for k, _, x in _fields(v) if k == 1))
        self.input = next(n for n in ins if n not in known)
        left = []
        for node in nodes:
            if node[0] == "Constant":
                known[node[2][0]] = node[3]["value"]
            elif all(n in known for n in node[1] if n):
                known.update(_run(node, known))
            else:
                left.append(node)
        self._nodes, self._known, self._plans = left, self._needed(left, known), {}

    def _needed(self, nodes, known):
        used = {n for node in nodes for n in node[1]} | set(self.outputs)
        return {n: v for n, v in known.items() if n in used}

    def __call__(self, x):
        plan = self._plans.get(x.shape)
        if plan is None:
            plan = self._plans[x.shape] = self._plan(x)
        nodes, known, done = plan
        have = {**known, self.input: x}
        for node, over in zip(nodes, done):
            have.update(_run(node, have))
            for n in over:
                del have[n]
        return [have[n] for n in self.outputs]

    def _plan(self, x):
        """For sound of x's length: the steps that depend on the sound itself, what the others came
        to, and what is done with after each step."""
        known, have, left = dict(self._known), {**self._known, self.input: x}, []
        for node, over in zip(self._nodes, self._done(self._nodes, known)):
            got = dict(_run(node, have))
            have.update(got)
            if node[0] == "Shape" or all(n in known for n in node[1] if n):
                known.update(got)
            else:
                left.append(node)
            for n in over:
                del have[n]
        known = self._needed(left, known)
        return left, known, self._done(left, known)

    def _done(self, nodes, known):
        """What no later step needs, after each."""
        done, later = [], {*self.outputs, *known, self.input, ""}
        for _, ins, outs, _ in reversed(nodes):
            over = [n for n in dict.fromkeys(ins + outs) if n not in later]
            later.update(over)
            done.append(over)
        return done[::-1]
