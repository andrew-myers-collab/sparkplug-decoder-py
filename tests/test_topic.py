import unittest

from sparkplug_decoder import topic


class TopicTests(unittest.TestCase):
    def test_valid(self):
        cases = [
            ("node form", "spBv1.0/G1/NDATA/N1", '{"namespace":"spBv1.0","group":"G1","type":"NDATA","edge":"N1"}'),
            ("device form", "spBv1.0/G1/DDATA/N1/D1",
             '{"namespace":"spBv1.0","group":"G1","type":"DDATA","edge":"N1","device":"D1"}'),
            ("STATE", "spBv1.0/STATE/Host1", '{"namespace":"spBv1.0","type":"STATE","host":"Host1"}'),
        ]
        for name, text, want in cases:
            with self.subTest(name):
                self.assertEqual(topic.parse(text).to_json(), want)

    def test_invalid(self):
        cases = [
            ("missing device", "spBv1.0/G1/DDATA/N1", "needs a device ID"),
            ("extra device on node type", "spBv1.0/G1/NDATA/N1/D1", "must not have a device ID"),
            ("bad namespace", "spAv1.0/G1/NDATA/N1", "namespace"),
            ("plus in an ID", "spBv1.0/G+1/NDATA/N1", "+ or #"),
            ("empty ID", "spBv1.0//NDATA/N1", "is empty"),
            ("unknown type", "spBv1.0/G1/NFOO/N1", "unknown message type"),
            ("too few levels", "spBv1.0/G1/NDATA", "levels"),
            ("STATE with extra level", "spBv1.0/STATE/H/x", "STATE topic must be"),
        ]
        for name, text, want in cases:
            with self.subTest(name):
                with self.assertRaises(topic.TopicError) as cm:
                    topic.parse(text)
                self.assertIn(want, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
