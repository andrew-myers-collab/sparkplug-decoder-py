import io
import os
import tempfile

from sparkplug_decoder.cli import run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(ROOT, "golden")


def golden(name):
    """Read a golden file in text mode (CRLF becomes LF)."""
    with open(os.path.join(GOLDEN, name), encoding="utf-8", newline=None) as f:
        return f.read()


def cli(*args):
    """Run the CLI in process. Return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    code = run(list(args), out, err)
    return code, out.getvalue(), err.getvalue()


def write_temp(test, name, data):
    d = tempfile.mkdtemp()
    test.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
    path = os.path.join(d, name)
    with open(path, "wb") as f:
        f.write(data)
    return path
