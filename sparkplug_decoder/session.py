"""Check a JSON Lines capture of Sparkplug B messages."""
import base64
import binascii
import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import spb, topic
from .gotext import jstr, quote

INFO, WARNING, ERROR = "info", "warning", "error"

CODES = [
    ("SPB001", ERROR, "topic does not parse"),
    ("SPB002", ERROR, "NBIRTH has no seq or seq above 255"),
    ("SPB003", ERROR, "seq of NDATA, DBIRTH, DDATA, or DDEATH is not (previous + 1) mod 256"),
    ("SPB004", ERROR, "NBIRTH has no bdSeq metric of type UInt64, or NDEATH has no bdSeq metric"),
    ("SPB005", ERROR, "NDATA, DBIRTH, DDATA, or DDEATH before NBIRTH of the node or after its NDEATH"),
    ("SPB006", ERROR, "DDATA or DDEATH before DBIRTH of the device"),
    ("SPB007", ERROR, "DATA metric name or alias not in the matching BIRTH"),
    ("SPB008", ERROR, "two metrics in one BIRTH share an alias"),
    ("SPB009", ERROR, "DATA metric datatype differs from the BIRTH"),
    ("SPB010", ERROR, "BIRTH or DATA payload has no timestamp"),
    ("SPB011", ERROR, "NBIRTH has no Node Control/Rebirth Boolean metric"),
    ("SPB012", ERROR, "value field does not fit the data type and is_null is not true"),
    ("SPB013", ERROR, "payload does not decode"),
    ("SPB014", INFO, "NBIRTH seq is not 0"),
    ("SPB020", INFO, "unknown fields present"),
    ("SPB021", INFO, "metric of a skipped type (DataSet, Template, PropertySet, arrays)"),
    ("SPB022", WARNING, "NDEATH bdSeq differs from the current NBIRTH bdSeq (stale death)"),
    ("SPB030", ERROR, "STATE payload is not an object with Boolean online and integer timestamp"),
    ("SPB090", ERROR, "capture line is not valid JSON or has no payload"),
]
_SEVERITY = {c: s for c, s, _ in CODES}
_RANK = {INFO: 0, WARNING: 1, ERROR: 2}


def severity_of(code):
    return _SEVERITY.get(code, ERROR)


def rank(sev):
    """Order severities: info 0, warning 1, error 2. Unknown name gives -1."""
    return _RANK.get(sev, -1)


@dataclass
class Finding:
    code: str
    severity: str
    line: int
    topic: str
    message: str


@dataclass
class _Info:
    name: bytes
    datatype: int
    has_type: bool


@dataclass
class _Birth:
    by_name: Dict[bytes, _Info] = field(default_factory=dict)
    by_alias: Dict[int, _Info] = field(default_factory=dict)


@dataclass
class _Device:
    online: bool
    birth: _Birth


@dataclass
class _Node:
    online: bool = False
    born: bool = False
    bd_seq: int = 0
    has_bd_seq: bool = False
    last_seq: int = -1  # -1 when not known
    birth: _Birth = field(default_factory=_Birth)
    devices: Dict[str, _Device] = field(default_factory=dict)


def count(findings):
    c = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        c[f.severity if f.severity in c else "info"] += 1
    return c


def filter_findings(findings, min_sev):
    return [f for f in findings if rank(f.severity) >= rank(min_sev)]


def summary(findings):
    if not findings:
        return "findings: 0"
    c = count(findings)
    return "findings: %d error, %d warning, %d info" % (c["error"], c["warning"], c["info"])


def text_report(findings):
    """One line for each finding, then the summary."""
    lines = ["%s %-6s line %d  %s  %s" % (f.code, f.severity, f.line, f.topic, f.message)
             for f in findings]
    lines.append(summary(findings))
    return "\n".join(lines) + "\n"


def json_report(file, findings):
    """The findings as one JSON report, indented by 2 spaces."""
    def obj(f, pad):
        keys = (("code", f.code), ("severity", f.severity), ("line", f.line),
                ("topic", f.topic), ("message", f.message))
        body = ",\n".join('%s  "%s": %s' % (pad, k, str(v) if k == "line" else jstr(v)) for k, v in keys)
        return pad + "{\n" + body + "\n" + pad + "}"

    c = count(findings)
    items = "[]" if not findings else "[\n" + ",\n".join(obj(f, "    ") for f in findings) + "\n  ]"
    return ('{\n  "file": %s,\n  "findings": %s,\n  "counts": {\n    "error": %d,\n    "warning": %d,\n'
            '    "info": %d\n  }\n}\n') % (jstr(file), items, c["error"], c["warning"], c["info"])


_HEX = set(b"0123456789abcdefABCDEF")


def _hex_decode(text):
    """Strict hex decode with the error text of the Go original."""
    raw = text.encode("utf-8")
    for b in raw[:len(raw) - len(raw) % 2]:
        if b not in _HEX:
            raise ValueError(_bad_byte(b))
    if len(raw) % 2:
        if raw[-1] not in _HEX:
            raise ValueError(_bad_byte(raw[-1]))
        raise ValueError("encoding/hex: odd length hex string")
    return binascii.unhexlify(raw)


def hex_decode(raw_bytes):
    """Decode hex bytes (used by the decode command)."""
    return _hex_decode(raw_bytes.decode("latin-1"))


def _bad_byte(b):
    ch = chr(b)
    if ch.isprintable():
        return "encoding/hex: invalid byte: U+%04X '%s'" % (b, ch)
    return "encoding/hex: invalid byte: U+%04X" % b


_B64 = re.compile(r"^[A-Za-z0-9+/]*={0,2}$")


def _b64_decode(text):
    text = text.replace("\r", "").replace("\n", "")  # Go ignores CR and LF
    try:
        if _B64.match(text) and len(text) % 4 == 0:
            return base64.b64decode(text, validate=True)
    except binascii.Error:
        pass
    bad = next((i for i, ch in enumerate(text) if not re.match(r"[A-Za-z0-9+/=]", ch)), len(text))
    raise ValueError("illegal base64 data at input byte %d" % bad)


_JSON_TYPE = {dict: "object", list: "array", str: "string", bool: "bool", int: "number", float: "number"}
_MISSING = object()


def _no_constant(name):
    raise ValueError("invalid character in literal " + name)


def _parse_line(text):
    """Return (topic, hex, b64, payload_json) or raise ValueError with the SPB090 reason."""
    try:
        obj = json.loads(text, parse_constant=_no_constant)
    except ValueError as e:
        raise ValueError("line is not valid JSON: %s" % e)
    if obj is None:
        return "", None, None, _MISSING
    if not isinstance(obj, dict):
        raise ValueError("line is not valid JSON: json: cannot unmarshal %s into Go value of type "
                         "session.capLine" % _JSON_TYPE[type(obj)])
    fields = {"ts": None, "topic": None, "payload_hex": None, "payload_b64": None}
    pj = _MISSING
    for key, val in obj.items():  # Go matches keys without case; the last one wins
        k = key.lower()
        if k in fields:
            if val is not None and not isinstance(val, str):
                raise ValueError("line is not valid JSON: json: cannot unmarshal %s into Go struct "
                                 "field capLine.%s of type string" % (_JSON_TYPE[type(val)], k))
            fields[k] = val
        elif k == "payload_json":
            pj = val
    return fields["topic"] or "", fields["payload_hex"], fields["payload_b64"], pj


class Checker:
    """Walk the lines of a capture and collect findings."""

    def __init__(self):
        self.nodes: Dict[str, _Node] = {}
        self.out: List[Finding] = []
        self.line = 0
        self.topic = ""

    def add(self, code, message):
        self.out.append(Finding(code, severity_of(code), self.line, self.topic, message))

    def check_line(self, text):
        try:
            topic_text, hex_text, b64_text, pj = _parse_line(text)
        except ValueError as e:
            self.add("SPB090", str(e))
            return
        self.topic = topic_text
        try:
            t = topic.parse(topic_text)
        except topic.TopicError as e:
            self.add("SPB001", str(e))
            return
        state_obj = _MISSING
        if hex_text is not None:
            try:
                raw = _hex_decode(hex_text)
            except ValueError as e:
                self.add("SPB013", "payload_hex: %s" % e)
                return
        elif b64_text is not None:
            try:
                raw = _b64_decode(b64_text)
            except ValueError as e:
                self.add("SPB013", "payload_b64: %s" % e)
                return
        elif t.type == "STATE" and pj is not _MISSING:
            raw, state_obj = None, pj
        else:
            self.add("SPB090", "line has no payload")
            return
        if t.type == "STATE":
            self.check_state(raw, state_obj)
            return
        try:
            p = spb.decode(raw)
        except Exception as e:  # wire.WireError
            self.add("SPB013", str(e))
            return
        if p.unknown > 0:
            self.add("SPB020", "%d unknown fields" % p.unknown)
        n = self.nodes.setdefault(t.node(), _Node())
        if t.type == "NBIRTH":
            self.nbirth(n, p)
        elif t.type == "NDEATH":
            self.ndeath(n, p)
        elif t.type in ("NCMD", "DCMD"):
            pass  # commands get the decode checks only
        else:
            self.in_session(n, t, p)

    def check_state(self, raw, obj):
        """Rule SPB030."""
        if obj is _MISSING:
            try:
                obj = json.loads(raw.decode("utf-8", "replace"), parse_constant=_no_constant)
            except ValueError:
                obj = None
        if not isinstance(obj, dict):
            self.add("SPB030", "STATE payload is not a JSON object")
            return
        if not isinstance(obj.get("online"), bool):
            self.add("SPB030", "STATE online is missing or not a Boolean")
            return
        ts = obj.get("timestamp")
        if isinstance(ts, bool) or not isinstance(ts, int) or not -(1 << 63) <= ts < (1 << 63):
            self.add("SPB030", "STATE timestamp is missing or not an integer")

    def nbirth(self, n, p):
        if p.timestamp is None:
            self.add("SPB010", "NBIRTH has no timestamp")
        if p.seq is None:
            self.add("SPB002", "NBIRTH has no seq")
        elif p.seq > 255:
            self.add("SPB002", "NBIRTH seq %d above 255" % p.seq)
        elif p.seq != 0:
            self.add("SPB014", "NBIRTH seq %d is not 0" % p.seq)
        bd = _find_metric(p, b"bdSeq")
        if bd is None or bd.datatype != spb.UINT64:
            self.add("SPB004", "NBIRTH has no bdSeq metric of type UInt64")
        rb = _find_metric(p, b"Node Control/Rebirth")
        if rb is None or rb.datatype != spb.BOOLEAN:
            self.add("SPB011", "NBIRTH has no Node Control/Rebirth Boolean metric")
        n.birth = self.birth_metrics(p, "NBIRTH")  # a new NBIRTH starts a new node session
        n.online = n.born = True
        n.devices = {}
        n.has_bd_seq = bd is not None and _int_value(bd)
        n.bd_seq = bd.value_uint if bd is not None else 0
        n.last_seq = p.seq % 256 if p.seq is not None else -1

    def ndeath(self, n, p):
        bd = _find_metric(p, b"bdSeq")
        if bd is None:
            self.add("SPB004", "NDEATH has no bdSeq metric")
        elif n.online and n.has_bd_seq and _int_value(bd) and bd.value_uint != n.bd_seq:
            # A host ignores a stale death, so the session stays open.
            self.add("SPB022", "NDEATH bdSeq %d differs from NBIRTH bdSeq %d; node stays online"
                     % (bd.value_uint, n.bd_seq))
            return
        n.online = False  # a good NDEATH ends the node and its device sessions
        n.devices = {}

    def in_session(self, n, t, p):
        """Check NDATA, DBIRTH, DDATA, and DDEATH."""
        if not n.online:
            where = "after NDEATH" if n.born else "before NBIRTH"
            self.add("SPB005", "%s %s of node %s" % (t.type, where, t.node()))
            return
        self.check_seq(n, p)
        if t.type != "DDEATH" and p.timestamp is None:
            self.add("SPB010", "%s has no timestamp" % t.type)
        if t.type == "NDATA":
            self.data_metrics(p, n.birth, "NBIRTH")
        elif t.type == "DBIRTH":
            n.devices[t.device] = _Device(True, self.birth_metrics(p, "DBIRTH"))
        else:  # DDATA or DDEATH
            d = n.devices.get(t.device)
            if d is None or not d.online:
                self.add("SPB006", "%s before DBIRTH of device %s" % (t.type, t.device))
                return
            if t.type == "DDEATH":
                d.online = False
                return
            self.data_metrics(p, d.birth, "DBIRTH")

    def check_seq(self, n, p):
        """Check seq against (previous + 1) mod 256, then reset to the received value."""
        if p.seq is None:
            if n.last_seq >= 0:
                n.last_seq = (n.last_seq + 1) % 256
                self.add("SPB003", "seq missing, expected %d" % n.last_seq)
            else:
                self.add("SPB003", "seq missing")
            return
        if n.last_seq >= 0:
            exp = (n.last_seq + 1) % 256
            if p.seq != exp:
                self.add("SPB003", "seq %d expected %d" % (p.seq, exp))
        n.last_seq = p.seq % 256

    def birth_metrics(self, p, kind):
        """Record the metrics of a BIRTH and check aliases and values."""
        b = _Birth()
        for m in p.metrics:
            info = _Info(m.name or b"", m.datatype or 0, m.datatype is not None)
            if m.alias is not None:
                prev = b.by_alias.get(m.alias)
                if prev is not None:
                    self.add("SPB008", "%s metrics %s and %s share alias %d"
                             % (kind, quote(prev.name), quote(m.name or b""), m.alias))
                else:
                    b.by_alias[m.alias] = info
            if m.name is not None:
                b.by_name[m.name] = info
            self.value_checks(m, m.datatype)
        return b

    def data_metrics(self, p, birth, kind):
        """Check DATA metrics against the matching BIRTH."""
        for m in p.metrics:
            info = None
            if m.name is not None:
                info = birth.by_name.get(m.name)
            elif m.alias is not None:
                info = birth.by_alias.get(m.alias)
            if info is None:
                self.add("SPB007", "metric %s not in %s" % (_label(m), kind))
                continue
            dt = info.datatype if info.has_type else None
            if m.datatype is not None:
                if info.has_type and m.datatype != info.datatype:
                    self.add("SPB009", "metric %s datatype %s differs from %s datatype %s" % (
                        _label(m), spb.type_name(m.datatype), kind, spb.type_name(info.datatype)))
                dt = m.datatype
            self.value_checks(m, dt)

    def value_checks(self, m, dt):
        """Run SPB021 and SPB012 for one metric with its effective data type."""
        if dt is None:
            return
        if spb.skipped(dt):
            self.add("SPB021", "metric %s has skipped type %s" % (_label(m), spb.type_name(dt)))
        if m.value_field != 0 and not m.is_null and not spb.fits(dt, m.value_field):
            self.add("SPB012", "metric %s: %s value in %s" % (
                _label(m), spb.type_name(dt), spb.field_name(m.value_field)))


def _find_metric(p, name):
    return next((m for m in p.metrics if m.name == name), None)


def _label(m):
    if m.name is not None:
        return quote(m.name)
    if m.alias is not None:
        return "alias %d" % m.alias
    return "(no name or alias)"


def _int_value(m):
    return m.value_field in (spb.F_LONG, spb.F_INT)


def check(data):
    """Check a capture (bytes) and return the findings in capture order."""
    c = Checker()
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    for n, raw in enumerate(lines, start=1):
        if raw.endswith(b"\r"):
            raw = raw[:-1]
        text = raw.decode("utf-8", "replace")
        if text.startswith("﻿"):
            text = text[1:]
        text = text.strip()
        if text == "":
            continue
        c.line, c.topic = n, ""
        c.check_line(text)
    return c.out
