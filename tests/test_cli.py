import json
import os
import tempfile
import unittest

from sparkplug_decoder import synth

from .helpers import cli, write_temp


class ExitCodeTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.dir, ignore_errors=True))
        synth.write_samples(self.dir)

    def p(self, name):
        return os.path.join(self.dir, name)

    def test_check_exit0_good(self):
        code, out, _ = cli("check", self.p("good.jsonl"))
        self.assertEqual(code, 0)
        self.assertIn("findings: 0", out)

    def test_check_exit1_bad_json(self):
        code, out, _ = cli("check", self.p("bad.jsonl"), "--format", "json")
        self.assertEqual(code, 1)
        self.assertIn('"code": "SPB003"', out)
        rep = json.loads(out)
        self.assertEqual(rep["counts"], {"error": 14, "warning": 1, "info": 1})
        self.assertEqual(list(rep["findings"][0]), ["code", "severity", "line", "topic", "message"])

    def test_min_severity_changes_exit_code(self):
        path = write_temp(self, "info.jsonl", (synth.line(0, "spBv1.0/DemoGroup/NBIRTH/N1",
                          synth.encode(synth.node_birth(synth.T0, 3, 0))) + "\n").encode())
        self.assertEqual(cli("check", path)[0], 0)  # only SPB014 info
        code, out, _ = cli("check", path, "--min-severity", "error")
        self.assertEqual((code, out), (0, "findings: 0\n"))

    def test_check_exit2_not_json(self):
        code, out, _ = cli("check", write_temp(self, "broken.jsonl", b"not json\n"))
        self.assertEqual(code, 2)
        self.assertIn("SPB090", out)

    def test_check_missing_file(self):
        self.assertEqual(cli("check", self.p("nope.jsonl"))[0], 2)

    def test_check_empty_file(self):
        code, out, _ = cli("check", write_temp(self, "e.jsonl", b""))
        self.assertEqual((code, out), (0, "findings: 0\n"))

    def test_check_bad_option_value(self):
        self.assertEqual(cli("check", self.p("good.jsonl"), "--format", "xml")[0], 2)
        self.assertEqual(cli("check", self.p("good.jsonl"), "--min-severity", "fatal")[0], 2)

    def test_wrong_option_and_arguments(self):
        self.assertEqual(cli("check", self.p("good.jsonl"), "--bogus")[0], 2)
        self.assertEqual(cli("check")[0], 2)
        self.assertEqual(cli("decode", "a", "b")[0], 2)
        self.assertEqual(cli("check", self.p("good.jsonl"), "--format")[0], 2)

    def test_unknown_command_and_no_command(self):
        self.assertEqual(cli("frobnicate")[0], 2)
        self.assertEqual(cli()[0], 2)

    def test_decode_hex_equals_bin(self):
        c1, binary, _ = cli("decode", self.p("nbirth.bin"))
        c2, hexed, _ = cli("decode", self.p("nbirth.hex"), "--hex")
        self.assertEqual((c1, c2), (0, 0))
        self.assertEqual(binary, hexed)
        self.assertIn('"name":"bdSeq"', binary)

    def test_decode_pretty(self):
        code, out, _ = cli("decode", self.p("nbirth.bin"), "--pretty")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith('{\n  "timestamp": 1767225600000,'))

    def test_decode_empty_file_is_empty_payload(self):
        code, out, _ = cli("decode", write_temp(self, "e.bin", b""))
        self.assertEqual((code, out), (0, '{"metrics":[],"unknown_fields":0}\n'))

    def test_decode_error_exit2(self):
        code, _, err = cli("decode", write_temp(self, "t.bin", bytes([0x12, 0x05, 0x01])))
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("decode: offset 2: truncated"))

    def test_decode_missing_file(self):
        self.assertEqual(cli("decode", self.p("nope.bin"))[0], 2)

    def test_decode_bad_hex(self):
        code, _, err = cli("decode", write_temp(self, "b.hex", b"0g"), "--hex")
        self.assertEqual(code, 2)
        self.assertIn("bad hex text", err)

    def test_topic_exit(self):
        self.assertEqual(cli("topic", "spBv1.0/G1/DDATA/N1/D1")[0], 0)
        code, out, _ = cli("topic", "spBv1.0/G1/DDATA/N1")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("SPB001"))

    def test_codes_lists_all(self):
        code, out, _ = cli("codes")
        self.assertEqual((code, len(out.splitlines())), (0, 19))

    def test_gen_samples(self):
        code, out, _ = cli("gen-samples", os.path.join(self.dir, "new"))
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 5)


class DemoTests(unittest.TestCase):
    def test_demo_exits_0_and_prints_summary(self):
        code, out, _ = cli("demo")
        self.assertEqual(code, 0)
        self.assertIn("== spdecode check good.jsonl ==\nfindings: 0", out)
        self.assertIn("SPB003", out)
        self.assertIn("findings: 14 error, 1 warning, 1 info", out)


if __name__ == "__main__":
    unittest.main()
