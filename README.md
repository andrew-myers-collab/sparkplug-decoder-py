# sparkplug-decoder-py

[![ci](https://github.com/andrew-myers-collab/sparkplug-decoder-py/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/sparkplug-decoder-py/actions/workflows/ci.yml)

## Problem

MQTT Sparkplug B payloads are binary Protocol Buffers messages. You cannot read a captured message without generated code, and session errors (data before birth, sequence gaps, unknown aliases) stay hidden. `spdecode` decodes Sparkplug B payload files to JSON with a hand-written protobuf wire decoder. It also checks a saved capture of messages for topic, birth and death order, sequence, and alias rules. It never connects to a broker.

This is a Python port of `sparkplug-decoder` (Go). It has the same rules, rule IDs, messages, output fields, and exit codes, so a reader can compare the two implementations. Python 3.12 or later, standard library only.

## Quick start

```
python -m sparkplug_decoder demo
python -m sparkplug_decoder gen-samples samples
python -m sparkplug_decoder decode samples/nbirth.bin --pretty
python -m sparkplug_decoder check samples/bad.jsonl
python -m sparkplug_decoder topic "spBv1.0/G1/DDATA/N1/D1"
python -m unittest discover -s tests -t .
```

| Command | Exit codes |
|---|---|
| `decode FILE [--hex] [--pretty]` | 0 ok; 2 file or decode error (`decode: offset <n>: <message>` on stderr) |
| `check CAPTURE.jsonl [--format text\|json] [--min-severity info\|warning\|error]` | 0 no warning or error; 1 at least one; 2 file error or a line that is not valid JSON (SPB090) |
| `topic TOPIC` | 0 valid (parts as JSON); 1 not valid (SPB001 reason) |
| `gen-samples DIR` | 0 |
| `codes` | 0 |
| `demo` | 0 |

`--hex` reads hex text; spaces and newlines are allowed. The `--min-severity` filter also sets the exit code: only shown findings count. `demo` is the only command that the original has as a separate program (`cmd/demo`); here it is a command of the same tool.

## Sample output

Real output of `python -m sparkplug_decoder check samples/bad.jsonl` (exit code 1). It equals the `check` output printed in the README of the original.

```
SPB030 error  line 1  spBv1.0/STATE/DemoHost  STATE online is missing or not a Boolean
SPB001 error  line 2  spBv1.0/DemoGroup/NFOO/Edge9  unknown message type "NFOO"
SPB002 error  line 3  spBv1.0/DemoGroup/NBIRTH/SeqNode  NBIRTH seq 300 above 255
SPB003 error  line 9  spBv1.0/DemoGroup/NDATA/GapNode  seq 6 expected 5
SPB004 error  line 10  spBv1.0/DemoGroup/NBIRTH/NoBdSeq  NBIRTH has no bdSeq metric of type UInt64
SPB005 error  line 11  spBv1.0/DemoGroup/NDATA/Ghost  NDATA before NBIRTH of node DemoGroup/Ghost
SPB006 error  line 13  spBv1.0/DemoGroup/DDATA/DevNode/Ghost1  DDATA before DBIRTH of device Ghost1
SPB007 error  line 15  spBv1.0/DemoGroup/NDATA/AliasNode  metric alias 9 not in NBIRTH
SPB008 error  line 16  spBv1.0/DemoGroup/NBIRTH/DupNode  NBIRTH metrics "Line/Speed" and "Line/Count" share alias 3
SPB009 error  line 18  spBv1.0/DemoGroup/NDATA/TypeNode  metric alias 3 datatype Float differs from NBIRTH datatype Double
SPB010 error  line 20  spBv1.0/DemoGroup/NDATA/NoTsNode  NDATA has no timestamp
SPB011 error  line 21  spBv1.0/DemoGroup/NBIRTH/NoRebirth  NBIRTH has no Node Control/Rebirth Boolean metric
SPB012 error  line 23  spBv1.0/DemoGroup/NDATA/FitNode  metric alias 3: Double value in int_value
SPB013 error  line 24  spBv1.0/DemoGroup/NDATA/TruncNode  offset 2: truncated
SPB020 info   line 25  spBv1.0/DemoGroup/NBIRTH/ExtraNode  1 unknown fields
SPB022 warning line 27  spBv1.0/DemoGroup/NDEATH/StaleNode  NDEATH bdSeq 4 differs from NBIRTH bdSeq 5; node stays online
findings: 14 error, 1 warning, 1 info
```

`decode samples/nbirth.bin` prints one line of JSON with this key order; absent fields are left out:

```
{"timestamp":1767225600000,"seq":0,"metrics":[{"name":"bdSeq","alias":1,"datatype":"UInt64","value":0},...],"unknown_fields":0}
```

## How the wire decoder works

`sparkplug_decoder/wire.py` reads a message as a list of fields. Each field starts with a tag varint: `field << 3 | wire type`.

- W1: A varint holds 7 bits per byte, low group first. A byte below 0x80 ends it. An 11th byte, or a 10th byte above 0x01, is "varint overflow".
- W2: A field that runs past the end of the input is "truncated".
- W3: A LEN length above the remaining bytes is "truncated".
- W4: Unknown field numbers are skipped by wire type and counted in `unknown_fields`.
- W5: A known field with the wrong wire type is an error.
- W6: A non-repeated field that occurs two times keeps the last value. `metrics` (field 2) is the only repeated field.

Wire types: 0 varint, 1 i64, 2 LEN, 5 i32. Wire types 3, 4, 6 and 7 are errors. Field number 0 is an error. Every error gives the byte offset in the input. Limits: payload 1 MiB, nesting depth 8, varint 10 bytes. The field and data type tables are the same as in the original.

## Codes

`python -m sparkplug_decoder codes` prints the code table. SPB001 to SPB013, SPB030, and SPB090 are errors. SPB014, SPB020, and SPB021 are info. SPB022 is a warning. Session state is kept per edge node (`group/edge`) and per device. A good NDEATH ends the node session and all its device sessions. NCMD and DCMD get the decode checks only.

## Capture file format

JSON Lines, UTF-8, one message on each line, checked in file order. Each line has `ts` (shown only, not checked), `topic`, and one of `payload_hex`, `payload_b64`, or (STATE topics) `payload_json`. Blank lines are skipped.

## Design notes

- The port uses the idiom of Python: `None` marks an absent field (the Go code uses a `Has` flag for each field), `NamedTuple` and `dataclass` types, and exceptions for errors.
- Names and strings stay `bytes` until output, so invalid UTF-8 prints like the original: each bad byte becomes U+FFFD in JSON and `\xNN` in `%q`-style text.
- `sparkplug_decoder/gotext.py` holds the helpers that match Go output: shortest float text (`strconv.FormatFloat` with `g`), `%q` quoting, JSON string escaping, and `json.Indent`.
- `sparkplug_decoder/synth.py` encodes the samples for the tests and the demo only. The wire tests use fixed byte vectors written by hand.
- Standard library only.

## Differences from the original

- The original has two programs (`cmd/spdecode`, `cmd/demo`). The port has one: `python -m sparkplug_decoder`, with `demo` as a command.
- The demo output is the same as the original demo (decode of `nbirth.bin` with `--pretty`, then `check` of `good.jsonl` and `bad.jsonl`).
- Text of operating system errors (file not found) and of JSON, hex, and base64 parse errors comes from Python and from small helpers, not from Go. The hex error text is the same. The JSON parse reason in SPB090 differs from Go for broken JSON. Rule IDs, severities, line numbers, and the rest of each message are the same.
- No Go-specific code: no `go.mod`, no race test, no `gofmt` check.
- No HTML or SVG output exists in the original, so none was left out.
- The golden files come from the committed output of the original, not from a run (see `golden/README.md`).

## Limits

- No MQTT broker, socket, or live subscription.
- `DataSet`, `Template`, `PropertySet`, and `MetaData` detail is not decoded; the output shows `{"skipped":"<type>","bytes":n}`.
- Array types 22 to 34 are shown as hex.
- No compressed payloads, no Sparkplug A, no `.proto` parsing or code generation, no pcap files.
- No encoding of JSON back to binary as a user command.
- `decode` has no BIRTH context, so a DATA metric without a `datatype` shows `int_value` as an unsigned number.
- The tool runs the listed checks on a capture. It does not certify a device as Sparkplug compliant.
- A lone UTF-16 surrogate in a JSON escape (`\ud800`) is not replaced as Go does.

## References

- Sparkplug Specification version 3.0.0 (Eclipse Foundation, 2022) and ISO/IEC 20237:2023: topic namespace, message types, bdSeq, seq, and STATE rules.
- `sparkplug_b.proto` in the Eclipse Tahu project: field numbers and data type values only.
- Protocol Buffers Encoding guide (protobuf.dev): wire types and varint rules.
- MQTT Version 3.1.1 (OASIS Standard): topic character rules.

All data is synthetic. Sparkplug is an Eclipse Foundation specification; this project is not affiliated with it.

## License

MIT. See `LICENSE`.
