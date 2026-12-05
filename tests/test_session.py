import unittest

from sparkplug_decoder import session, spb, synth
from sparkplug_decoder.session import check, severity_of

G = "spBv1.0/DemoGroup/"


def line(topic, p):
    return synth.line(0, topic, synth.encode(p))


def birth(node):
    return line(G + "NBIRTH/" + node, synth.node_birth(synth.T0, 0, 0))


def data(seq, *metrics):
    return synth.data(synth.T0, seq, *metrics)


def run(*lines):
    return check(("\n".join(lines) + "\n").encode())


def codes(fs):
    return [f.code for f in fs]


class RuleTests(unittest.TestCase):
    def fires(self, code, msg, *lines):
        fs = run(*lines)
        for f in fs:
            if f.code == code and msg in f.message:
                self.assertEqual(f.severity, severity_of(code))
                return
        self.fail("no %s with %r in %r" % (code, msg, fs))

    def test_spb001(self):
        self.fires("SPB001", "unknown message type", line(G + "NFOO/N1", synth.node_birth(synth.T0, 0, 0)))

    def test_spb002(self):
        self.fires("SPB002", "300", line(G + "NBIRTH/N1", synth.node_birth(synth.T0, 300, 0)))

    def test_spb002_no_seq(self):
        p = synth.node_birth(synth.T0, 0, 0)
        p.seq = None
        self.fires("SPB002", "has no seq", line(G + "NBIRTH/N1", p))

    def test_spb003(self):
        self.fires("SPB003", "seq 3 expected 2", birth("N1"), line(G + "NDATA/N1", data(1)),
                   line(G + "NDATA/N1", data(3)))

    def test_spb003_missing_seq(self):
        p = data(1)
        p.seq = None
        self.fires("SPB003", "seq missing, expected 1", birth("N1"), line(G + "NDATA/N1", p))

    def test_spb004_nbirth(self):
        p = synth.node_birth(synth.T0, 0, 0)
        p.metrics = p.metrics[1:]
        self.fires("SPB004", "NBIRTH", line(G + "NBIRTH/N1", p))

    def test_spb004_ndeath(self):
        self.fires("SPB004", "NDEATH", birth("N1"), line(G + "NDEATH/N1", synth.Payload()))

    def test_spb005_before(self):
        self.fires("SPB005", "before NBIRTH", line(G + "NDATA/N1", data(1)))

    def test_spb005_after(self):
        self.fires("SPB005", "after NDEATH", birth("N1"), line(G + "NDEATH/N1", synth.node_death(0)),
                   line(G + "NDATA/N1", data(1)))

    def test_spb006(self):
        self.fires("SPB006", "D1", birth("N1"), line(G + "DDATA/N1/D1", data(1)))

    def test_spb007(self):
        self.fires("SPB007", "alias 9", birth("N1"), line(G + "NDATA/N1", data(1, synth.A(9, synth.Double(2)))))

    def test_spb008(self):
        p = synth.node_birth(synth.T0, 0, 0)
        p.metrics[3].alias = 3
        self.fires("SPB008", "alias 3", line(G + "NBIRTH/N1", p))

    def test_spb009(self):
        m = synth.A(3, synth.Float(2))
        m.type = spb.FLOAT
        self.fires("SPB009", "Float", birth("N1"), line(G + "NDATA/N1", data(1, m)))

    def test_spb010(self):
        p = data(1, synth.A(3, synth.Double(2)))
        p.timestamp = None
        self.fires("SPB010", "timestamp", birth("N1"), line(G + "NDATA/N1", p))

    def test_spb011(self):
        p = synth.node_birth(synth.T0, 0, 0)
        p.metrics = p.metrics[:1] + p.metrics[2:]
        self.fires("SPB011", "Rebirth", line(G + "NBIRTH/N1", p))

    def test_spb012(self):
        self.fires("SPB012", "int_value", birth("N1"), line(G + "NDATA/N1", data(1, synth.A(3, synth.Int(7)))))

    def test_spb013(self):
        self.fires("SPB013", "truncated", synth.line(0, G + "NDATA/N1", bytes([0x12, 0x05, 0x01])))

    def test_spb013_bad_hex(self):
        self.fires("SPB013", "payload_hex: encoding/hex: invalid byte: U+0067 'g'",
                   '{"topic":"%sNDATA/N1","payload_hex":"gg"}' % G)

    def test_spb013_bad_base64(self):
        self.fires("SPB013", "payload_b64: illegal base64", '{"topic":"%sNDATA/N1","payload_b64":"!!"}' % G)

    def test_spb014(self):
        self.fires("SPB014", "3", line(G + "NBIRTH/N1", synth.node_birth(synth.T0, 3, 0)))

    def test_spb020(self):
        p = synth.node_birth(synth.T0, 0, 0)
        p.extra = bytes([0x98, 0x06, 0x01])
        self.fires("SPB020", "1 unknown", line(G + "NBIRTH/N1", p))

    def test_spb021(self):
        p = synth.node_birth(synth.T0, 0, 0)
        p.metrics.append(synth.M("Table", 6, spb.DATASET, synth.Raw(spb.F_DATASET, b"\x01")))
        self.fires("SPB021", "DataSet", line(G + "NBIRTH/N1", p))

    def test_spb022(self):
        self.fires("SPB022", "bdSeq 4", line(G + "NBIRTH/N1", synth.node_birth(synth.T0, 0, 5)),
                   line(G + "NDEATH/N1", synth.node_death(4)))

    def test_spb030(self):
        self.fires("SPB030", "online", synth.state_line(0, "spBv1.0/STATE/H1", '{"online":1,"timestamp":5}'))

    def test_spb030_timestamp(self):
        self.fires("SPB030", "timestamp", synth.state_line(0, "spBv1.0/STATE/H1", '{"online":true,"timestamp":5.5}'))

    def test_spb090(self):
        self.fires("SPB090", "JSON", "not json")

    def test_spb090_no_payload(self):
        self.fires("SPB090", "no payload", '{"topic":"%sNDATA/N1"}' % G)


class DoesNotFireTests(unittest.TestCase):
    def test_good_capture(self):
        self.assertEqual(check(synth.good()), [])

    def test_bad_capture_has_each_planted_code(self):
        self.assertEqual(codes(check(synth.bad())), synth.BAD_CODES)

    def test_seq_wrap_is_fine(self):
        lines = [birth("N1")] + [line(G + "NDATA/N1", data(s)) for s in range(1, 256)]
        lines.append(line(G + "NDATA/N1", data(0)))
        self.assertEqual(run(*lines), [])

    def test_stale_death_keeps_session(self):
        fs = run(line(G + "NBIRTH/N1", synth.node_birth(synth.T0, 0, 5)),
                 line(G + "NDEATH/N1", synth.node_death(4)), line(G + "NDATA/N1", data(1)))
        self.assertEqual(codes(fs), ["SPB022"])

    def test_commands_get_decode_checks_only(self):
        self.assertEqual(run(line(G + "NCMD/N1", data(9))), [])

    def test_blank_lines_skipped_but_counted(self):
        fs = check(b"\n\nnot json\n")
        self.assertEqual([(f.code, f.line) for f in fs], [("SPB090", 3)])

    def test_base64_payload_accepted(self):
        import base64
        b64 = base64.b64encode(synth.encode(synth.node_birth(synth.T0, 0, 0))).decode()
        self.assertEqual(run('{"topic":"%sNBIRTH/N1","payload_b64":"%s"}' % (G, b64)), [])


class ReportTests(unittest.TestCase):
    def test_text_format(self):
        f = [session.Finding("SPB003", "error", 7, "spBv1.0/DemoGroup/NDATA/Edge1", "seq 5 expected 4")]
        self.assertEqual(session.text_report(f), "SPB003 error  line 7  spBv1.0/DemoGroup/NDATA/Edge1  "
                         "seq 5 expected 4\nfindings: 1 error, 0 warning, 0 info\n")

    def test_filter_by_severity(self):
        fs = check(synth.bad())
        self.assertEqual(session.count(session.filter_findings(fs, "error")), {"error": 14, "warning": 0, "info": 0})
        self.assertEqual(len(session.filter_findings(fs, "warning")), 15)

    def test_json_report_shape(self):
        text = session.json_report("f.jsonl", [])
        self.assertEqual(text, '{\n  "file": "f.jsonl",\n  "findings": [],\n  "counts": {\n    "error": 0,\n'
                               '    "warning": 0,\n    "info": 0\n  }\n}\n')


if __name__ == "__main__":
    unittest.main()
