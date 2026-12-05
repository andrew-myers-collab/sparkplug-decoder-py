import os
import unittest

from sparkplug_decoder import synth

from .helpers import GOLDEN, cli, golden


class GoldenTests(unittest.TestCase):
    def test_clean_capture(self):
        code, out, _ = cli("check", os.path.join(GOLDEN, "good.jsonl"))
        self.assertEqual((code, out), (0, golden("good.expected.txt")))

    def test_planted_defects(self):
        code, out, _ = cli("check", os.path.join(GOLDEN, "bad.jsonl"))
        self.assertEqual(code, 1)
        self.assertEqual(out, golden("bad.expected.txt"))

    def test_edge_presence_flags(self):
        code, out, _ = cli("decode", os.path.join(GOLDEN, "has_flags.hex"), "--hex")
        self.assertEqual((code, out), (0, golden("has_flags.expected.json")))

    def test_key_order(self):
        code, out, _ = cli("decode", os.path.join(GOLDEN, "key_order.hex"), "--hex")
        self.assertEqual((code, out), (0, golden("key_order.expected.json")))

    def test_truncated_decode_error(self):
        code, out, err = cli("decode", os.path.join(GOLDEN, "truncated.hex"), "--hex")
        self.assertEqual((code, out, err), (2, "", golden("truncated.expected.txt")))

    def test_topics(self):
        rows = [r.split("\t") for r in golden("topics.tsv").splitlines()]
        self.assertEqual(len(rows), 3)
        for topic, want in rows:
            code, out, _ = cli("topic", topic)
            self.assertEqual((code, out), (0, want + "\n"))

    def test_golden_inputs_equal_generated_samples(self):
        made = dict(synth.samples())
        for name in ("good.jsonl", "bad.jsonl"):
            with open(os.path.join(GOLDEN, name), "rb") as f:
                self.assertEqual(f.read().replace(b"\r\n", b"\n"), made[name])


if __name__ == "__main__":
    unittest.main()
