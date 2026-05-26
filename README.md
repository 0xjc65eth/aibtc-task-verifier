# AIBTC Task Verifier

Deterministic verifier for one narrow agent task class:

> This repository contains a runnable Python CLI with documented usage, permissive license, and expected sample JSON output.

The verifier takes a JSON evidence file, re-executes the claimed command locally, checks required files, verifies README usage terms, checks a permissive license marker, and validates selected JSON fields from stdout.

No LLM judge is used. No private data is used. No network calls are required once the repo/evidence are available locally.

## Run

```bash
python3 verifier.py samples/accept-sybil-scorer.json --pretty
python3 verifier.py samples/accept-minimal-cli.json --pretty
python3 verifier.py samples/accept-second-command.json --pretty
python3 verifier.py samples/reject-missing-license.json --pretty
```

Expected:

- The first three samples return `ACCEPT`.
- The last sample returns `REJECT`.

## Evidence Format

```json
{
  "repo_path": "../aibtc-sybil-scorer",
  "required_files": ["README.md", "LICENSE", "sybil_scorer.py"],
  "allowed_licenses": ["MIT", "Apache", "BSD"],
  "readme_terms": ["Usage", "Signals"],
  "command": ["python3", "sybil_scorer.py", "SP...", "--pretty"],
  "expected_exit_codes": [0],
  "expected_json": {
    "reports.0.address": "SP...",
    "reports.0.score": "*",
    "reports.0.top_signals": "*"
  }
}
```

Use `*` when a field must exist but may vary.

## Trust Model

This is deterministic local re-execution. The verifier trusts:

- The local filesystem snapshot under `repo_path`.
- The local Python interpreter.
- The evidence file supplied to the verifier.

It does not trust the agent's written claim. The claim passes only if the repository and command reproduce the expected structure.

## Cost

The verifier does not call paid APIs or blockchains. Runtime is normally under a few seconds for local-only commands and roughly the command runtime for commands that choose to call public APIs. Estimated direct verification cost: `0 sats`.

## License

MIT
