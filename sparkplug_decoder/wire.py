"""Read the Protocol Buffers wire format by hand."""
import struct
from typing import NamedTuple, Optional

VARINT, I64, LEN, I32 = 0, 1, 2, 5
MAX_DEPTH = 8
MAX_FIELD = (1 << 29) - 1


class WireError(Exception):
    """A decode error at a byte offset of the top-level input."""

    def __init__(self, offset, msg):
        super().__init__("offset %d: %s" % (offset, msg))
        self.offset = offset
        self.msg = msg


class Field(NamedTuple):
    num: int
    type: int
    value: int  # varint, or raw bits of i64 and i32
    data: bytes  # LEN bytes
    offset: int  # offset of the tag
    data_offset: int  # offset of the first value byte


class Reader:
    """Reads fields from one message."""

    def __init__(self, buf, base=0, depth=1):
        self.buf = bytes(buf)
        self.pos = 0
        self.base = base
        self.depth = depth

    def done(self):
        return self.pos >= len(self.buf)

    def sub(self, f):
        """Return a reader for the bytes of a LEN field as a nested message."""
        if f.type != LEN:
            raise WireError(f.offset, "field %d is not a message" % f.num)
        if self.depth + 1 > MAX_DEPTH:
            raise WireError(f.offset, "nesting depth above %d" % MAX_DEPTH)
        return Reader(f.data, f.data_offset, self.depth + 1)

    def _err(self, pos, msg):
        return WireError(self.base + pos, msg)

    def _varint(self):
        """Read 7 bits per byte, low group first (rule W1)."""
        start = self.pos
        v = 0
        i = 0
        while True:
            if self.pos >= len(self.buf):
                raise self._err(start, "truncated varint")
            b = self.buf[self.pos]
            if i == 9 and b > 1:  # the 10th byte holds 1 bit; an 11th is never legal
                raise self._err(start, "varint overflow")
            self.pos += 1
            v |= (b & 0x7F) << (7 * i)
            if b < 0x80:
                return v & 0xFFFFFFFFFFFFFFFF
            i += 1

    def next(self):
        """Read the next field."""
        offset = self.base + self.pos
        tag = self._varint()
        num, wtype = tag >> 3, tag & 7
        if num == 0:
            raise WireError(offset, "field number 0")
        if num > MAX_FIELD:
            raise WireError(offset, "field number too large")
        value, data, data_offset = 0, b"", self.base + self.pos
        if wtype == VARINT:
            value = self._varint()
        elif wtype == I64:
            if len(self.buf) - self.pos < 8:
                raise self._err(self.pos, "truncated")
            value = struct.unpack_from("<Q", self.buf, self.pos)[0]
            self.pos += 8
        elif wtype == I32:
            if len(self.buf) - self.pos < 4:
                raise self._err(self.pos, "truncated")
            value = struct.unpack_from("<I", self.buf, self.pos)[0]
            self.pos += 4
        elif wtype == LEN:
            n = self._varint()
            if n > len(self.buf) - self.pos:
                raise self._err(self.pos, "truncated")
            data_offset = self.base + self.pos
            data = self.buf[self.pos:self.pos + n]
            self.pos += n
        elif wtype in (3, 4):
            raise WireError(offset, "group wire type %d not supported" % wtype)
        else:
            raise WireError(offset, "invalid wire type %d" % wtype)
        return Field(num, wtype, value, data, offset, data_offset)
