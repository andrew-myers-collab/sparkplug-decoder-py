"""Encode synthetic Sparkplug B payloads for samples, tests, and the demo only."""
import json
import os
import struct
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from . import spb

T0 = 1767225600000  # 2026-01-01T00:00:00Z in ms
GROUP = "spBv1.0/DemoGroup/"

Value = Tuple[int, int, bytes]  # field number, integer data, bytes data


def Int(v):
    return (spb.F_INT, v & 0xFFFFFFFF, b"")


def Long(v):
    return (spb.F_LONG, v, b"")


def Float(f):
    return (spb.F_FLOAT, struct.unpack("<I", struct.pack("<f", f))[0], b"")


def Double(f):
    return (spb.F_DOUBLE, struct.unpack("<Q", struct.pack("<d", f))[0], b"")


def Bool(b):
    return (spb.F_BOOL, 1 if b else 0, b"")


def Str(s):
    return (spb.F_STRING, 0, s.encode())


def Raw(field_no, b):
    return (field_no, 0, b)


@dataclass
class Metric:
    name: str = ""
    alias: Optional[int] = None
    type: int = 0
    is_null: bool = False
    value: Optional[Value] = None


@dataclass
class Payload:
    timestamp: Optional[int] = None
    seq: Optional[int] = None
    uuid: str = ""
    metrics: List[Metric] = field(default_factory=list)
    extra: bytes = b""


def _varint(v):
    out = bytearray()
    while v >= 0x80:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def _tag(field_no, wtype):
    return _varint(field_no << 3 | wtype)


def _len(field_no, data):
    return _tag(field_no, 2) + _varint(len(data)) + data


def _uint(field_no, v):
    return _tag(field_no, 0) + _varint(v)


def encode_metric(m):
    b = b""
    if m.name:
        b += _len(1, m.name.encode())
    if m.alias is not None:
        b += _uint(2, m.alias)
    if m.type:
        b += _uint(4, m.type)
    if m.is_null:
        b += _uint(7, 1)
    if m.value is not None:
        f, u, data = m.value
        if f in (spb.F_INT, spb.F_LONG, spb.F_BOOL):
            b += _uint(f, u)
        elif f == spb.F_FLOAT:
            b += _tag(f, 5) + struct.pack("<I", u)
        elif f == spb.F_DOUBLE:
            b += _tag(f, 1) + struct.pack("<Q", u)
        else:
            b += _len(f, data)
    return b


def encode(p):
    b = b""
    if p.timestamp is not None:
        b += _uint(1, p.timestamp)
    for m in p.metrics:
        b += _len(2, encode_metric(m))
    if p.seq is not None:
        b += _uint(3, p.seq)
    if p.uuid:
        b += _len(4, p.uuid.encode())
    return b + p.extra


def M(name, alias, typ, value):
    return Metric(name=name, alias=alias, type=typ, value=value)


def A(alias, value):
    """A DATA metric that gives only an alias and a value."""
    return Metric(alias=alias, value=value)


def node_birth(ts, seq, bd_seq):
    return Payload(ts, seq, metrics=[
        M("bdSeq", 1, spb.UINT64, Long(bd_seq)),
        M("Node Control/Rebirth", 2, spb.BOOLEAN, Bool(False)),
        M("Line/Speed", 3, spb.DOUBLE, Double(1.5)),
        M("Line/Count", 4, spb.INT32, Int(0)),
        M("Line/State", 5, spb.STRING, Str("IDLE")),
    ])


def device_birth(ts, seq):
    return Payload(ts, seq, metrics=[
        M("Fill/Level", 6, spb.FLOAT, Float(72.5)),
        M("Fill/Count", 7, spb.UINT32, Int(0)),
        M("Fill/Temp", 8, spb.INT16, Int(-12)),
        M("Fill/Started", 10, spb.DATETIME, Long(T0)),
    ])


def node_death(bd_seq):
    return Payload(metrics=[Metric(name="bdSeq", type=spb.UINT64, value=Long(bd_seq))])


def data(ts, seq, *metrics):
    return Payload(ts, seq, metrics=list(metrics))


def ts_text(n):
    """Capture time: 2026-11-02T08:00:00Z plus n x 100 ms."""
    t = datetime(2026, 11, 2, 8, 0, 0, tzinfo=timezone.utc) + timedelta(milliseconds=100 * n)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (t.microsecond // 1000)


def line(n, topic, payload):
    """One capture line with a hex payload."""
    return json.dumps({"ts": ts_text(n), "topic": topic, "payload_hex": payload.hex()},
                      separators=(",", ":"))


def state_line(n, topic, payload_json):
    return '{"ts":"%s","topic":%s,"payload_json":%s}' % (ts_text(n), json.dumps(topic), payload_json)


class _Capture:
    def __init__(self):
        self.lines = []

    def ts(self):
        return T0 + len(self.lines) * 100

    def add(self, topic, p):
        self.lines.append(line(len(self.lines), topic, encode(p)))

    def raw(self, topic, b):
        self.lines.append(line(len(self.lines), topic, b))

    def state(self, topic, js):
        self.lines.append(state_line(len(self.lines), topic, js))

    def text(self):
        return ("\n".join(self.lines) + "\n").encode()


def good():
    """A capture with no finding."""
    c = _Capture()
    c.state("spBv1.0/STATE/DemoHost", '{"online":true,"timestamp":1767225600000}')
    c.add(GROUP + "NBIRTH/Edge1", node_birth(c.ts(), 0, 0))
    c.add(GROUP + "DBIRTH/Edge1/Filler1", device_birth(c.ts(), 1))
    for i in range(5):
        c.add(GROUP + "DDATA/Edge1/Filler1",
              data(c.ts(), 2 + i, A(6, Float(72.5 + i)), A(7, Int(i + 1))))
    c.add(GROUP + "NDATA/Edge1", data(c.ts(), 7, A(3, Double(1.75)), A(4, Int(5))))
    c.add(GROUP + "DDEATH/Edge1/Filler1", data(c.ts(), 8))
    c.add(GROUP + "NDEATH/Edge1", node_death(0))
    return c.text()


BAD_CODES = ["SPB030", "SPB001", "SPB002", "SPB003", "SPB004", "SPB005", "SPB006", "SPB007",
             "SPB008", "SPB009", "SPB010", "SPB011", "SPB012", "SPB013", "SPB020", "SPB022"]


def bad():
    """A capture with one planted case for each code in BAD_CODES (one edge node per case)."""
    c = _Capture()

    def birth(node):
        c.add(GROUP + "NBIRTH/" + node, node_birth(c.ts(), 0, 0))

    c.state("spBv1.0/STATE/DemoHost", '{"online":"yes","timestamp":1767225600000}')  # SPB030
    c.add(GROUP + "NFOO/Edge9", node_birth(c.ts(), 0, 0))  # SPB001
    c.add(GROUP + "NBIRTH/SeqNode", node_birth(c.ts(), 300, 0))  # SPB002
    birth("GapNode")  # SPB003: seq gap 4 to 6
    for s in range(1, 5):
        c.add(GROUP + "NDATA/GapNode", data(c.ts(), s, A(3, Double(2))))
    c.add(GROUP + "NDATA/GapNode", data(c.ts(), 6, A(3, Double(2))))
    p = node_birth(c.ts(), 0, 0)  # SPB004: NBIRTH without bdSeq
    p.metrics = p.metrics[1:]
    c.add(GROUP + "NBIRTH/NoBdSeq", p)
    c.add(GROUP + "NDATA/Ghost", data(c.ts(), 1, A(3, Double(2))))  # SPB005
    birth("DevNode")  # SPB006
    c.add(GROUP + "DDATA/DevNode/Ghost1", data(c.ts(), 1))
    birth("AliasNode")  # SPB007: alias 9 is not in the NBIRTH
    c.add(GROUP + "NDATA/AliasNode", data(c.ts(), 1, A(9, Double(2))))
    p = node_birth(c.ts(), 0, 0)  # SPB008: two metrics with alias 3
    p.metrics[3].alias = 3
    c.add(GROUP + "NBIRTH/DupNode", p)
    birth("TypeNode")  # SPB009: DATA says Float, BIRTH says Double
    m = A(3, Float(2))
    m.type = spb.FLOAT
    c.add(GROUP + "NDATA/TypeNode", data(c.ts(), 1, m))
    birth("NoTsNode")  # SPB010
    p = data(0, 1, A(3, Double(2)))
    p.timestamp = None
    c.add(GROUP + "NDATA/NoTsNode", p)
    p = node_birth(c.ts(), 0, 0)  # SPB011: no Node Control/Rebirth
    p.metrics = p.metrics[:1] + p.metrics[2:]
    c.add(GROUP + "NBIRTH/NoRebirth", p)
    birth("FitNode")  # SPB012: Double metric with int_value
    c.add(GROUP + "NDATA/FitNode", data(c.ts(), 1, A(3, Int(7))))
    c.raw(GROUP + "NDATA/TruncNode", bytes([0x12, 0x05, 0x01]))  # SPB013
    p = node_birth(c.ts(), 0, 0)  # SPB020: unknown field 99 (varint)
    p.extra = bytes([0x98, 0x06, 0x01])
    c.add(GROUP + "NBIRTH/ExtraNode", p)
    c.add(GROUP + "NBIRTH/StaleNode", node_birth(c.ts(), 0, 5))  # SPB022
    c.add(GROUP + "NDEATH/StaleNode", node_death(4))
    return c.text()


def negative():
    """A payload with Int8 value -5 and Int32 value -100000."""
    return encode(Payload(T0, 0, metrics=[
        M("Neg/Int8", 1, spb.INT8, Int(-5)),
        M("Neg/Int32", 2, spb.INT32, Int(-100000)),
    ]))


def hex_text(b):
    """Bytes as hex text, 16 bytes on each line."""
    return ("\n".join(" ".join("%02x" % x for x in b[i:i + 16]) for i in range(0, len(b), 16)) + "\n").encode()


def samples():
    """All sample files as (name, bytes)."""
    nb = encode(node_birth(T0, 0, 0))
    return [("nbirth.bin", nb), ("nbirth.hex", hex_text(nb)), ("good.jsonl", good()),
            ("bad.jsonl", bad()), ("negative.bin", negative())]


def write_samples(directory):
    os.makedirs(directory, exist_ok=True)
    for name, data_bytes in samples():
        with open(os.path.join(directory, name), "wb") as f:
            f.write(data_bytes)
