# NETRINIX HEXVEIL 1.1.0

**Local software review and SARIF triage for Kali Linux**

[Open the field guide](Guide.html) · [Read the text version](GUIDE.md) · [Explore a sample report](Demo.html) · [Release notes](CHANGELOG.md)

![HEXVEIL demo report](report.png)

## First run

Use Python 3.11 or newer inside the extracted release. No root permissions or extra packages are needed for built-in checks.

```bash
python3 -I hexveil demo --offline
python3 -I hexveil
```

The offline demo finds three planted issues. Add Ruff with `python3 -I hexveil setup` and run `python3 -I hexveil demo` to see seven. Optional providers are Codex, Ollama and a chat completions API. Open the field guide for browser sign-in, provider tests and CI examples.

## Before sharing

Read the coverage warnings and verify repairs. The report includes source locations and may contain messages copied from SARIF. Use summary.json for aggregate counts. Keep your profile, raw reports, API keys and baselines private.

## Release checks

Run `python3 -m unittest discover -s tests -v` from a trusted extraction. Run `python3 release.py` to verify the guide, run tests against a clean extraction and build the versioned ZIP and SHA-256 file. Only the explicit file list in release.py is packaged. Authenticated provider checks are separate. See the guide for acceptance tests.

This software checks local Python, JSON and TOML, and reads existing SARIF 2.1.0 results. Use trusted inputs. It provides no remote target testing, exploit execution or automatic edits.
