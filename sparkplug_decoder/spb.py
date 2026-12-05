"""Map protobuf fields to the Sparkplug B Payload and Metric messages."""
import struct
from dataclasses import dataclass, field
from typing import List, Optional

from . import wire
from .gotext import format_float, iso, jstr

MAX_PAYLOAD = 1 << 20

(INT8, INT16, INT32, INT64, UINT8, UINT16, UINT32, UINT64, FLOAT, DOUBLE, BOOLEAN, STRING,
 DATETIME, TEXT, UUID, DATASET, BYTES, FILE, TEMPLATE, PROPERTYSET, PROPERTYSETLIST) = range(1, 22)
FIRST_ARRAY, LAST_ARRAY = 22, 34

F_INT, F_LONG, F_FLOAT, F_DOUBLE, F_BOOL, F_STRING, F_BYTES, F_DATASET, F_TEMPLATE, F_EXT = range(10, 20)

TYPE_NAMES = [
    "Unknown", "Int8", "Int16", "Int32", "Int64", "UInt8", "UInt16", "UInt32", "UInt64",
    "Float", "Double", "Boolean", "String", "DateTime", "Text", "UUID", "DataSet", "Bytes",
    "File", "Template", "PropertySet", "PropertySetList",
    "Int8Array", "Int16Array", "Int32Array", "Int64Array", "UInt8Array", "UInt16Array",
    "UInt32Array", "UInt64Array", "FloatArray", "DoubleArray", "BooleanArray",
    "StringArray", "DateTimeArray",
]

FIELD_NAMES = {
    F_INT: "int_value", F_LONG: "long_value", F_FLOAT: "float_value", F_DOUBLE: "double_value",
    F_BOOL: "boolean_value", F_STRING: "string_value", F_BYTES: "bytes_value",
    F_DATASET: "dataset_value", F_TEMPLATE: "template_value", F_EXT: "extension_value",
}


def type_name(t):
    return TYPE_NAMES[t] if t < len(TYPE_NAMES) else "Type%d" % t


def field_name(f):
    return FIELD_NAMES.get(f, "field %d" % f)


def skipped(t):
    """True when the decoder does not show the detail of this data type."""
    return t in (DATASET, TEMPLATE, PROPERTYSET, PROPERTYSETLIST) or FIRST_ARRAY <= t <= LAST_ARRAY


def fits(t, f):
    """True when a value field suits a data type. Unknown data types fit any field."""
    if t in (INT8, INT16, INT32, UINT8, UINT16):
        return f == F_INT
    if t == UINT32:
        return f in (F_INT, F_LONG)  # some encoders put UInt32 in long_value
    if t in (INT64, UINT64, DATETIME):
        return f == F_LONG
    if t == FLOAT:
        return f == F_FLOAT
    if t == DOUBLE:
        return f == F_DOUBLE
    if t == BOOLEAN:
        return f == F_BOOL
    if t in (STRING, TEXT, UUID):
        return f == F_STRING
    if t in (BYTES, FILE):
        return f == F_BYTES
    if t == DATASET:
        return f == F_DATASET
    if t == TEMPLATE:
        return f == F_TEMPLATE
    if FIRST_ARRAY <= t <= LAST_ARRAY:
        return f == F_BYTES
    return True


@dataclass
class Metric:
    """One decoded metric. None means the field is absent."""
    name: Optional[bytes] = None
    alias: Optional[int] = None
    timestamp: Optional[int] = None
    datatype: Optional[int] = None
    is_historical: Optional[bool] = None
    is_transient: Optional[bool] = None
    is_null: Optional[bool] = None
    metadata_len: Optional[int] = None
    properties_len: Optional[int] = None
    value_field: int = 0  # 10 to 19, or 0 for no value
    value_uint: int = 0  # int, long, bool (0 or 1), float or double bits
    value_bytes: bytes = b""

    def value_json(self):
        """Return (value text, iso text or "") or None when the metric has no value."""
        v, dt, vf = self.value_uint, self.datatype, self.value_field
        if vf == 0:
            return None
        if vf == F_INT:
            signed = {INT8: 8, INT16: 16, INT32: 32}
            if dt in signed:
                bits = signed[dt]
                low = v & ((1 << bits) - 1)
                return str(low - (1 << bits) if low >> (bits - 1) else low), ""
            if dt == UINT8:
                return str(v & 0xFF), ""
            if dt == UINT16:
                return str(v & 0xFFFF), ""
            return str(v), ""
        if vf == F_LONG:
            if dt == INT64:
                return str(v - (1 << 64) if v >> 63 else v), ""
            if dt == DATETIME:
                return str(v), iso(v)
            return str(v), ""
        if vf == F_FLOAT:
            return format_float(struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0], 32), ""
        if vf == F_DOUBLE:
            return format_float(struct.unpack("<d", struct.pack("<Q", v))[0], 64), ""
        if vf == F_BOOL:
            return ("true" if v else "false"), ""
        if vf == F_STRING:
            return jstr(self.value_bytes), ""
        if vf == F_BYTES:
            return jstr(self.value_bytes.hex()), ""
        if vf == F_DATASET:
            return _skipped_json("DataSet", len(self.value_bytes)), ""
        if vf == F_TEMPLATE:
            return _skipped_json("Template", len(self.value_bytes)), ""
        return _skipped_json("Extension", len(self.value_bytes)), ""

    def to_json(self):
        parts = []

        def add(key, text):
            parts.append(jstr(key) + ":" + text)

        if self.name is not None:
            add("name", jstr(self.name))
        if self.alias is not None:
            add("alias", str(self.alias))
        if self.timestamp is not None:
            add("timestamp", str(self.timestamp))
        if self.datatype is not None:
            add("datatype", jstr(type_name(self.datatype)))
        for key, val in (("is_historical", self.is_historical), ("is_transient", self.is_transient),
                         ("is_null", self.is_null)):
            if val is not None:
                add(key, "true" if val else "false")
        vj = self.value_json()
        if vj is not None:
            add("value", vj[0])
            if vj[1]:
                add("iso", jstr(vj[1]))
        elif self.is_null:
            add("value", "null")
        if self.metadata_len is not None:
            add("metadata", _skipped_json("MetaData", self.metadata_len))
        if self.properties_len is not None:
            add("properties", _skipped_json("PropertySet", self.properties_len))
        return "{" + ",".join(parts) + "}"


def _skipped_json(kind, n):
    return '{"skipped":%s,"bytes":%d}' % (jstr(kind), n)


@dataclass
class Payload:
    timestamp: Optional[int] = None
    seq: Optional[int] = None
    uuid: Optional[bytes] = None
    body: Optional[bytes] = None
    metrics: List[Metric] = field(default_factory=list)
    unknown: int = 0  # unknown fields in the payload and in all metrics

    def to_json(self):
        """Compact JSON text with keys in a fixed order; absent fields are left out."""
        parts = []
        if self.timestamp is not None:
            parts.append('"timestamp":%d' % self.timestamp)
        if self.seq is not None:
            parts.append('"seq":%d' % self.seq)
        if self.uuid is not None:
            parts.append('"uuid":' + jstr(self.uuid))
        if self.body is not None:
            parts.append('"body":' + jstr(self.body.hex()))
        parts.append('"metrics":[' + ",".join(m.to_json() for m in self.metrics) + "]")
        parts.append('"unknown_fields":%d' % self.unknown)
        return "{" + ",".join(parts) + "}"


PAYLOAD_TYPES = {1: wire.VARINT, 2: wire.LEN, 3: wire.VARINT, 4: wire.LEN, 5: wire.LEN}
METRIC_TYPES = {
    1: wire.LEN, 2: wire.VARINT, 3: wire.VARINT, 4: wire.VARINT, 5: wire.VARINT,
    6: wire.VARINT, 7: wire.VARINT, 8: wire.LEN, 9: wire.LEN,
    10: wire.VARINT, 11: wire.VARINT, 12: wire.I32, 13: wire.I64, 14: wire.VARINT,
    15: wire.LEN, 16: wire.LEN, 17: wire.LEN, 18: wire.LEN, 19: wire.LEN,
}


def _known(types, f):
    """Return False for an unknown field; raise for a known field with a wrong wire type (W5)."""
    want = types.get(f.num)
    if want is None:
        return False
    if f.type != want:
        raise wire.WireError(f.offset, "field %d: wire type %d, want %d" % (f.num, f.type, want))
    return True


def decode(data):
    """Decode one Sparkplug B payload. Raises wire.WireError."""
    if len(data) > MAX_PAYLOAD:
        raise wire.WireError(0, "payload larger than 1 MiB")
    p = Payload()
    r = wire.Reader(data)
    while not r.done():
        f = r.next()
        if not _known(PAYLOAD_TYPES, f):
            p.unknown += 1
        elif f.num == 1:  # a repeated scalar field keeps the last value (W6)
            p.timestamp = f.value
        elif f.num == 2:
            m, unknown = _decode_metric(r.sub(f))
            p.unknown += unknown
            p.metrics.append(m)
        elif f.num == 3:
            p.seq = f.value
        elif f.num == 4:
            p.uuid = f.data
        else:
            p.body = f.data
    return p


def _decode_metric(r):
    m = Metric()
    unknown = 0
    while not r.done():
        f = r.next()
        if not _known(METRIC_TYPES, f):
            unknown += 1
        elif f.num == 1:
            m.name = f.data
        elif f.num == 2:
            m.alias = f.value
        elif f.num == 3:
            m.timestamp = f.value
        elif f.num == 4:
            m.datatype = f.value & 0xFFFFFFFF
        elif f.num == 5:
            m.is_historical = f.value != 0
        elif f.num == 6:
            m.is_transient = f.value != 0
        elif f.num == 7:
            m.is_null = f.value != 0
        elif f.num == 8:
            m.metadata_len = len(f.data)
        elif f.num == 9:
            m.properties_len = len(f.data)
        else:  # fields 10 to 19 are one value; the last one wins
            m.value_field, m.value_uint, m.value_bytes = f.num, f.value, f.data
            if f.num == F_INT:
                m.value_uint = f.value & 0xFFFFFFFF  # int_value is a uint32 field
            if f.num == F_BOOL and f.value != 0:
                m.value_uint = 1
    return m, unknown
