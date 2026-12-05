import math
import struct
import unittest

from sparkplug_decoder import spb, wire

# All byte vectors in this file are written by hand.


def first(b):
    return wire.Reader(bytes(b)).next()


class VarintTests(unittest.TestCase):
    def test_150(self):
        f = first([0x08, 0x96, 0x01])
        self.assertEqual((f.num, f.type, f.value), (1, wire.VARINT, 150))

    def test_zero(self):
        self.assertEqual(first([0x08, 0x00]).value, 0)

    def test_max_uint64(self):
        self.assertEqual(first([0x08] + [0xFF] * 9 + [0x01]).value, 2 ** 64 - 1)


class ErrorTests(unittest.TestCase):
    CASES = [
        ("overflow 10th byte", [0x08] + [0xFF] * 9 + [0x02], "varint overflow", 1),
        ("overflow 11 bytes", [0x08] + [0xFF] * 10 + [0x01], "varint overflow", 1),
        ("truncated varint", [0x08, 0x96], "truncated", 1),
        ("truncated LEN", [0x12, 0x05, 0x01, 0x02], "truncated", 2),
        ("truncated i64", [0x09, 0x01, 0x02], "truncated", 1),
        ("field 0", [0x00, 0x01], "field number 0", 0),
        ("group type 3", [0x0B], "group wire type 3", 0),
        ("wire type 6", [0x0E], "invalid wire type 6", 0),
    ]

    def test_errors(self):
        for name, data, msg, offset in self.CASES:
            with self.subTest(name):
                with self.assertRaises(wire.WireError) as cm:
                    first(data)
                self.assertIn(msg, cm.exception.msg)
                self.assertEqual(cm.exception.offset, offset)


class ValueTests(unittest.TestCase):
    def test_i32_float_bits(self):
        f = first([0x65, 0x00, 0x00, 0xC0, 0x3F])
        self.assertEqual((f.num, f.type), (12, wire.I32))
        self.assertEqual(struct.unpack("<f", struct.pack("<I", f.value))[0], 1.5)

    def test_i64_double_bits(self):
        f = first([0x69, 0, 0, 0, 0, 0, 0, 0x02, 0xC0])
        self.assertEqual((f.num, f.type), (13, wire.I64))
        self.assertEqual(struct.unpack("<d", struct.pack("<Q", f.value))[0], -2.25)


class DecodeTests(unittest.TestCase):
    def test_unknown_field_skipped(self):
        p = spb.decode(bytes([0xA0, 0x06, 0x05, 0x08, 0x96, 0x01]))
        self.assertEqual((p.unknown, p.timestamp), (1, 150))

    def test_wrong_wire_type(self):
        with self.assertRaises(wire.WireError) as cm:
            spb.decode(bytes([0x0A, 0x00]))
        self.assertIn("wire type 2, want 0", str(cm.exception))

    def test_depth_limit(self):
        b = b""
        for _ in range(10):
            b = bytes([0x0A, len(b)]) + b
        r = wire.Reader(b)
        for _ in range(10):
            f = r.next()
            try:
                r = r.sub(f)
            except wire.WireError as e:
                self.assertIn("depth", e.msg)
                self.assertEqual(r.depth, wire.MAX_DEPTH)
                return
        self.fail("no depth error")

    def test_empty_input(self):
        self.assertEqual(spb.decode(b"").to_json(), '{"metrics":[],"unknown_fields":0}')

    def test_last_value_wins(self):
        self.assertEqual(spb.decode(bytes([0x18, 0x01, 0x18, 0x02])).seq, 2)

    def test_metrics_repeat(self):
        self.assertEqual(len(spb.decode(bytes([0x12, 0, 0x12, 0])).metrics), 2)

    def test_nested_error_offset(self):
        with self.assertRaises(wire.WireError) as cm:
            spb.decode(bytes([0x12, 0x02, 0x0A, 0x05]))
        self.assertEqual((cm.exception.offset, cm.exception.msg), (4, "truncated"))

    def test_payload_too_large(self):
        with self.assertRaises(wire.WireError):
            spb.decode(bytes(spb.MAX_PAYLOAD + 1))


if __name__ == "__main__":
    unittest.main()
