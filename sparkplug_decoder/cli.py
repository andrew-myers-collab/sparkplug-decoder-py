"""Command line: decode Sparkplug B payloads and check captures of messages."""
import os
import sys
import tempfile

from . import session, spb, synth, topic, wire
from .gotext import indent

USAGE = """usage:
  spdecode decode FILE [--hex] [--pretty]
  spdecode check CAPTURE.jsonl [--format text|json] [--min-severity info|warning|error]
  spdecode topic TOPIC
  spdecode gen-samples DIR
  spdecode codes
  spdecode demo
"""


class UsageError(Exception):
    pass


def _parse_args(args, known):
    """Split positional arguments and --flags. In known, True means the flag takes a value."""
    pos, flags = [], {}
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if not a.startswith("--"):
            pos.append(a)
            continue
        name, eq, val = a[2:].partition("=")
        if name not in known:
            raise UsageError("unknown flag --%s" % name)
        if known[name] and not eq:
            if i >= len(args):
                raise UsageError("--%s needs a value" % name)
            val = args[i]
            i += 1
        elif not known[name] and eq:
            raise UsageError("--%s takes no value" % name)
        flags[name] = val
    return pos, flags


def _os_error(e, path):
    reason = (e.strerror or str(e))
    return "open %s: %s" % (path, reason[:1].lower() + reason[1:])


def _bad_usage(err, out, e):
    if err is not None:
        e.write(str(err) + "\n")
    e.write(USAGE)
    return 2


def _decode(args, out, err):
    try:
        pos, fl = _parse_args(args, {"hex": False, "pretty": False})
    except UsageError as e:
        return _bad_usage(e, out, err)
    if len(pos) != 1:
        return _bad_usage(None, out, err)
    try:
        with open(pos[0], "rb") as f:
            data = f.read()
    except OSError as e:
        err.write("decode: %s\n" % _os_error(e, pos[0]))
        return 2
    if "hex" in fl:
        try:  # spaces and newlines in hex text are allowed
            data = session.hex_decode(b"".join(data.split()))
        except ValueError as e:
            err.write("decode: offset 0: bad hex text: %s\n" % e)
            return 2
    try:
        p = spb.decode(data)
    except wire.WireError as e:
        err.write("decode: %s\n" % e)
        return 2
    text = p.to_json()
    out.write((indent(text) if "pretty" in fl else text) + "\n")
    return 0


def _check(args, out, err):
    try:
        pos, fl = _parse_args(args, {"format": True, "min-severity": True})
    except UsageError as e:
        return _bad_usage(e, out, err)
    if len(pos) != 1:
        return _bad_usage(None, out, err)
    fmt = fl.get("format", "text")
    min_sev = fl.get("min-severity", session.INFO)
    if fmt not in ("text", "json"):
        return _bad_usage('bad --format "%s"' % fmt, out, err)
    if session.rank(min_sev) < 0:
        return _bad_usage('bad --min-severity "%s"' % min_sev, out, err)
    try:
        with open(pos[0], "rb") as f:
            data = f.read()
    except OSError as e:
        err.write("check: %s\n" % _os_error(e, pos[0]))
        return 2
    all_findings = session.check(data)
    shown = session.filter_findings(all_findings, min_sev)
    out.write(session.json_report(pos[0], shown) if fmt == "json" else session.text_report(shown))
    if any(f.code == "SPB090" for f in all_findings):
        return 2
    c = session.count(shown)
    return 1 if c["error"] + c["warning"] > 0 else 0


def _topic(args, out, err):
    if len(args) != 1:
        return _bad_usage(None, out, err)
    try:
        t = topic.parse(args[0])
    except topic.TopicError as e:
        out.write("SPB001 %s\n" % e)
        return 1
    out.write(t.to_json() + "\n")
    return 0


def _gen(args, out, err):
    if len(args) != 1:
        return _bad_usage(None, out, err)
    try:
        synth.write_samples(args[0])
    except OSError as e:
        err.write("gen-samples: %s\n" % e)
        return 2
    for name, _ in synth.samples():
        out.write("wrote %s\n" % name)
    return 0


def _codes(out):
    for code, sev, text in session.CODES:
        out.write("%s  %-7s  %s\n" % (code, sev, text))
    return 0


def _demo(out):
    """Write the samples to a temp folder, decode nbirth.bin, and check both captures."""
    with tempfile.TemporaryDirectory(prefix="spdecode-demo-") as d:
        synth.write_samples(d)
        out.write("== spdecode decode nbirth.bin --pretty ==\n")
        with open(os.path.join(d, "nbirth.bin"), "rb") as f:
            out.write(indent(spb.decode(f.read()).to_json()) + "\n")
        for name in ("good.jsonl", "bad.jsonl"):
            out.write("\n== spdecode check %s ==\n" % name)
            with open(os.path.join(d, name), "rb") as f:
                out.write(session.text_report(session.check(f.read())))
    return 0


def run(args, out, err):
    """Run one command and return the exit code."""
    if not args:
        err.write(USAGE)
        return 2
    cmd, rest = args[0], args[1:]
    if cmd == "decode":
        return _decode(rest, out, err)
    if cmd == "check":
        return _check(rest, out, err)
    if cmd == "topic":
        return _topic(rest, out, err)
    if cmd == "gen-samples":
        return _gen(rest, out, err)
    if cmd == "codes":
        return _codes(out)
    if cmd == "demo":
        return _demo(out)
    if cmd in ("help", "-h", "--help"):
        out.write(USAGE)
        return 0
    err.write('unknown command "%s"\n%s' % (cmd, USAGE))
    return 2


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    sys.exit(run(sys.argv[1:], sys.stdout, sys.stderr))
