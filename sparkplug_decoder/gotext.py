"""Small helpers that print text the way the Go original prints it."""
import json


def decode_utf8(b):
    """Decode bytes; each invalid byte becomes U+FFFD (as Go does)."""
    out = []
    i, n = 0, len(b)
    while i < n:
        lead = b[i]
        size = 1 if lead < 0x80 else 2 if 0xC2 <= lead <= 0xDF else 3 if 0xE0 <= lead <= 0xEF else 4 if 0xF0 <= lead <= 0xF4 else 0
        if size:
            try:
                out.append(b[i:i + size].decode("utf-8"))
                i += size
                continue
            except UnicodeDecodeError:
                pass
        out.append("�")
        i += 1
    return "".join(out)


def jstr(s):
    """JSON string text like Go json.Marshal (escapes < > & and U+2028/9)."""
    if isinstance(s, bytes):
        s = decode_utf8(s)
    t = json.dumps(s, ensure_ascii=False)
    for ch, esc in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"),
                    (" ", "\\u2028"), (" ", "\\u2029")):
        t = t.replace(ch, esc)
    return t


_ESC = {7: "\\a", 8: "\\b", 12: "\\f", 10: "\\n", 13: "\\r", 9: "\\t", 11: "\\v", 34: '\\"', 92: "\\\\"}


def quote(s):
    """Quote text like Go %q (strconv.Quote). Accepts str or bytes."""
    if isinstance(s, str):
        s = s.encode("utf-8")
    out = ['"']
    i, n = 0, len(s)
    while i < n:
        lead = s[i]
        size = 1 if lead < 0x80 else 2 if 0xC2 <= lead <= 0xDF else 3 if 0xE0 <= lead <= 0xEF else 4 if 0xF0 <= lead <= 0xF4 else 0
        ch = None
        if size:
            try:
                ch = s[i:i + size].decode("utf-8")
            except UnicodeDecodeError:
                ch = None
        if ch is None:
            out.append("\\x%02x" % lead)
            i += 1
            continue
        i += size
        cp = ord(ch)
        if cp in _ESC:
            out.append(_ESC[cp])
        elif ch.isprintable():
            out.append(ch)
        elif cp < 0x20 or cp == 0x7F:
            out.append("\\x%02x" % cp)
        elif cp < 0x10000:
            out.append("\\u%04x" % cp)
        else:
            out.append("\\U%08x" % cp)
    out.append('"')
    return "".join(out)


def format_float(f, bits):
    """Shortest float text like Go FormatFloat(f, 'g', -1, bits); NaN and Inf as JSON strings."""
    import math
    import struct
    if math.isnan(f):
        return '"NaN"'
    if math.isinf(f):
        return '"+Inf"' if f > 0 else '"-Inf"'
    code = "<f" if bits == 32 else "<d"
    sign = "-" if math.copysign(1.0, f) < 0 else ""
    f = abs(f)
    text = None
    for prec in range(0, 18):
        text = "%.*e" % (prec, f)
        if struct.unpack(code, struct.pack(code, float(text)))[0] == f:
            break
    mant, exp = text.split("e")
    digits = mant.replace(".", "")
    exp = int(exp)
    if f == 0:
        return sign + "0"
    if exp < -4 or exp >= 6:
        rest = "." + digits[1:] if len(digits) > 1 else ""
        return "%s%s%se%s%02d" % (sign, digits[0], rest, "-" if exp < 0 else "+", abs(exp))
    if exp >= 0:
        whole = digits[:exp + 1].ljust(exp + 1, "0")
        frac = digits[exp + 1:]
        return sign + whole + ("." + frac if frac else "")
    return sign + "0." + "0" * (-exp - 1) + digits


def iso(ms):
    """UTC time text for ms since the epoch, like Go Format 2006-01-02T15:04:05.000Z."""
    ms = ms - (1 << 64) if ms >= (1 << 63) else ms  # Go casts uint64 to int64
    secs, milli = divmod(ms, 1000)
    days, rem = divmod(secs, 86400)
    z = days + 719468  # civil-from-days algorithm
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    if m <= 2:
        y += 1
    ys = ("-%04d" % -y) if y < 0 else "%04d" % y
    return "%s-%02d-%02dT%02d:%02d:%02d.%03dZ" % (ys, m, d, rem // 3600, rem % 3600 // 60, rem % 60, milli)


def indent(compact):
    """Indent compact JSON with 2 spaces, like Go json.Indent (keeps number text)."""
    out = []
    level = 0
    in_str = esc = False
    i, n = 0, len(compact)
    while i < n:
        c = compact[i]
        i += 1
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
            out.append(c)
        elif c in "{[":
            if i < n and compact[i] in "}]":
                out.append(c + compact[i])
                i += 1
            else:
                level += 1
                out.append(c + "\n" + "  " * level)
        elif c in "}]":
            level -= 1
            out.append("\n" + "  " * level + c)
        elif c == ",":
            out.append(",\n" + "  " * level)
        elif c == ":":
            out.append(": ")
        else:
            out.append(c)
    return "".join(out)
