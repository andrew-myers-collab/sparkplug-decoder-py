# Golden files

The original project is written in Go. Go programs cannot run on the build machine, so these files are
not output of a run. They come from what the original commits:

- `bad.expected.txt` and `good.expected.txt`: the `check` text output printed in the README of the
  original (`bad.jsonl` has 14 errors, 1 warning, 1 info; `good.jsonl` has none).
- `has_flags.*`, `key_order.*`, `truncated.*`, `topics.tsv`: byte vectors and expected strings written by
  hand in the Go tests of the original.

The input files `good.jsonl` and `bad.jsonl` are made by `gen-samples` of this port. The line numbers and
messages in the README output of the original match them, which confirms the sample generator.
`key_order.hex` is the encoding of the payload of the Go test `TestJSONKeyOrder`.

| Case | Input | Expected | Exit code |
|---|---|---|---|
| clean capture | `good.jsonl` | `good.expected.txt` | 0 |
| capture with planted defects | `bad.jsonl` | `bad.expected.txt` | 1 |
| edge: alias 0 and `is_null` false | `has_flags.hex` | `has_flags.expected.json` | 0 |
| key order of the JSON | `key_order.hex` | `key_order.expected.json` | 0 |
| edge: truncated LEN field | `truncated.hex` | `truncated.expected.txt` (stderr) | 2 |
| topics | `topics.tsv` | second column | 0 |
