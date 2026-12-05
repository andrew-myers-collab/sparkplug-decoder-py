import math
import struct
import unittest

from sparkplug_decoder import spb, synth
from sparkplug_decoder.gotext import format_float, iso, quote


def metric(dt, field, v=0, data=b""):
    return spb.Metric(datatype=dt, value_field=field, value_uint=v, value_bytes=data)


def value(m):
    return m.value_json()[0]


class ValueTests(unittest.TestCase):
    def test_sign_extension(self):
        cases = [(spb.INT8, 0xFB, "-5"), (spb.INT8, 0xFFFFFFFB, "-5"), (spb.INT16, 0xFFFB, "-5"),
                 (spb.INT16, 0xFFFFFFFB, "-5"), (spb.INT32, 0xFFFFFFFB, "-5"),
                 (spb.INT32, 0xFFFE7960, "-100000"), (spb.UINT8, 0xFB, "251")]
        for dt, v, want in cases:
            with self.subTest(dt=dt, v=hex(v)):
                self.assertEqual(value(metric(dt, spb.F_INT, v)), want)

    def test_int64_negative(self):
        for v, want in ((2 ** 64 - 1, "-1"), (0xFFFFFFFFFFFFFFFB, "-5")):
            self.assertEqual(value(metric(spb.INT64, spb.F_LONG, v)), want)

    def test_datetime_iso(self):
        self.assertEqual(metric(spb.DATETIME, spb.F_LONG, 1767225600000).value_json(),
                         ("1767225600000", "2026-01-01T00:00:00.000Z"))

    def test_special_floats(self):
        bits = struct.unpack("<Q", struct.pack("<d", math.nan))[0]
        self.assertEqual(value(metric(None, spb.F_DOUBLE, bits)), '"NaN"')
        bits = struct.unpack("<Q", struct.pack("<d", math.inf))[0]
        self.assertEqual(value(metric(None, spb.F_DOUBLE, bits)), '"+Inf"')
        bits = struct.unpack("<I", struct.pack("<f", -math.inf))[0]
        self.assertEqual(value(metric(None, spb.F_FLOAT, bits)), '"-Inf"')

    def test_bytes_as_hex(self):
        self.assertEqual(value(metric(spb.BYTES, spb.F_BYTES, data=b"\xde\xad\x01")), '"dead01"')

    def test_skipped_dataset(self):
        p = synth.Payload(metrics=[synth.M("Table", 1, spb.DATASET, synth.Raw(spb.F_DATASET, b"\x01\x02\x03"))])
        self.assertIn('"value":{"skipped":"DataSet","bytes":3}', spb.decode(synth.encode(p)).to_json())

    def test_negative_sample(self):
        text = spb.decode(synth.negative()).to_json()
        self.assertIn('"datatype":"Int8","value":-5', text)
        self.assertIn('"datatype":"Int32","value":-100000', text)

    def test_has_flags_alias_zero(self):
        m = spb.decode(bytes([0x12, 0x04, 0x10, 0x00, 0x38, 0x00])).metrics[0]
        self.assertEqual((m.alias, m.is_null, m.name, m.datatype), (0, False, None, None))

    def test_null_metric_shows_null(self):
        p = synth.Payload(metrics=[synth.Metric(name="x", is_null=True)])
        self.assertIn('"is_null":true,"value":null', spb.decode(synth.encode(p)).to_json())


class TextHelperTests(unittest.TestCase):
    def test_format_float(self):
        cases = [(1.5, 64, "1.5"), (0.0, 64, "0"), (-0.0, 64, "-0"), (100000.0, 64, "100000"),
                 (1e6, 64, "1e+06"), (1.5e-7, 64, "1.5e-07"), (0.0001, 64, "0.0001"),
                 (0.00001, 64, "1e-05"), (123456789.0, 64, "1.23456789e+08"),
                 (struct.unpack("<f", struct.pack("<f", 0.1))[0], 32, "0.1"), (72.5, 32, "72.5")]
        for f, bits, want in cases:
            with self.subTest(f=f, bits=bits):
                self.assertEqual(format_float(f, bits), want)

    def test_iso_range(self):
        self.assertEqual(iso(0), "1970-01-01T00:00:00.000Z")
        self.assertEqual(iso(951782400000), "2000-02-29T00:00:00.000Z")

    def test_quote_like_go(self):
        self.assertEqual(quote("a\"b\n"), '"a\\"b\\n"')
        self.assertEqual(quote(b"\xff"), '"\\xff"')


if __name__ == "__main__":
    unittest.main()
