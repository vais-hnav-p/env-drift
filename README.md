# env-drift

**Works on my machine.** Then it broke in staging.

Every environment gets its own `.env` file, and every environment drifts a
little: a key exists in dev but nobody added it to prod, someone quotes a
number in staging but not in dev, a `PUBLIC_URL` gets pointed at the wrong
host. The result is the classic class of bug that only shows up in the
environment you care about least until you care about it most.

`env-drift` diffs `.env` files across environments and fails CI on key drift.
It reports:

- **missing keys** (a key present in one env but not others) — `error`
- **value shape drift** (a key quoted/numeric/boolean/empty in one env and a
  different kind in another) — `warn`. Secret *values* are never compared for
  equality by default; only the shape is compared, because prod values are
  usually different on purpose.
- **duplicate keys** within one file — `error` (parse error)
- **malformed lines** (not `KEY=VALUE`, not a comment/blank) — `error` with
  line number (parse error)
- **explicitly compared keys** (`--compare-values KEY`) whose actual values
  must be identical across environments — `error`

Python 3.10+, standard library only. No dependencies.

## Install

Run straight from the repo root as a module (no install):

```console
python -m env_drift check .env.dev .env.staging .env.prod
```

Or install the console script:

```console
pip install .
env-drift check .env.dev .env.staging .env.prod
```

## Usage

```console
$ env-drift --help
usage: env-drift [-h] {check,diff} ...

positional arguments:
  {check,diff}
    check         check 2 or more .env files for drift
    diff          pairwise check of exactly 2 files
```

Labels are derived from file names (`.env.dev` → `dev`), or set them yourself
with a repeatable `--label name=path`.

### Check several environments

```console
$ env-drift check .env.dev .env.staging .env.prod --compare-values PUBLIC_URL
env-drift report
files: dev (.env.dev), staging (.env.staging), prod (.env.prod)
exact-value keys: PUBLIC_URL

API_TIMEOUT
  [warn] shape: value shape differs across environments (values themselves are not compared)
      dev: numeric
      staging: quoted
      prod: numeric

FEATURE_X
  [error] missing: present in dev; missing in staging, prod
      dev: present

PUBLIC_URL
  [error] value: value must be identical across environments (--compare-values)
      dev: https://dev.example.com
      staging: https://staging.example.com
      prod: https://prod.example.com

QUOTED_NUM
  [warn] shape: value shape differs across environments (values themselves are not compared)
      dev: quoted
      staging: numeric
      prod: numeric

4 finding(s): 2 error(s), 2 warning(s).
```

### Pairwise diff

```console
$ env-drift diff .env.dev .env.staging
```

### Clean run

```console
$ env-drift check .env.dev .env.staging .env.prod
env-drift report
files: dev (.env.dev), staging (.env.staging), prod (.env.prod)

clean: no drift across 3 files.
```

### Machine output

Add `--json` to any command:

```json
{
  "clean": false,
  "files": [
    {"label": "dev", "path": ".env.dev", "keys": 5},
    {"label": "staging", "path": ".env.staging", "keys": 4},
    {"label": "prod", "path": ".env.prod", "keys": 4}
  ],
  "compare_values": ["PUBLIC_URL"],
  "findings": [
    {
      "key": "FEATURE_X",
      "severity": "error",
      "kind": "missing",
      "message": "present in dev; missing in staging, prod",
      "details": {"dev": "present"}
    }
  ]
}
```

### Options

| Option | Effect |
|---|---|
| `--label NAME=PATH` | Override the label derived from a file name (repeatable) |
| `--compare-values KEY` | This key's value must be identical across all files (repeatable) |
| `--allow-missing KEY` | Suppress missing-key findings for this key (repeatable) |
| `--json` | Machine-readable output on stdout |

Parsing rules: whole-line `#` comments and blank lines are ignored; anything
else must be `KEY=VALUE`. Inline `#` comments are *not* stripped (the
`# ...` becomes part of the value). Duplicate keys in one file are an error.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Clean — no drift found |
| `1` | Drift found (missing key, shape drift, or `--compare-values` mismatch) |
| `2` | Usage or parse error (bad arguments, unreadable file, malformed line, duplicate key) |

## CI integration

`.github/workflows/env-drift.yml` ships in this repo:

```yaml
name: env-drift

on:
  push:
  pull_request:

jobs:
  env-drift:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      # Run straight from the repo root as a module - no pip install needed.
      - name: Check .env files for drift
        run: python -m env_drift check .env.*
```

Any other CI system just needs the same command from the repo root:

```console
python -m env_drift check .env.*
```

## Development

```console
python -m unittest discover -s tests -v
```

Fixtures live under `tests/fixtures/` (`clean/`, `drift/`, `duplicate/`,
`malformed/`).

## License

MIT — see [LICENSE](LICENSE).
