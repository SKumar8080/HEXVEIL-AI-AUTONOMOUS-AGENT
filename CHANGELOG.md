# HEXVEIL 1.1.0

## Changes from 1.0.0

- Use `--offline` for built-in checks without external tools or model requests.
- Publish private report directories in one rename after writing HTML, JSON and an aggregate summary. Each HTML report has a fresh script nonce.
- Use `--json` for automation and `--new-only` with a baseline and threshold for new and raised findings.
- Coverage warnings fail a gated run with exit code 2. Optional AI outages preserve the local result. Use `--require-ai` to make fallback fail the run when findings exist.
- Reject malformed baseline IDs and unsupported SARIF versions. Flag failed tool invocations and malformed results.
- Use `logout` to sign out of the separate Codex profile. Fresh Codex installations target CLI 0.180.0. Ruff setup targets 0.11.8. Working existing installations can differ.
- The default Ollama socket timeout is now 90 seconds. Set HEXVEIL_OLLAMA_TIMEOUT for slower environments. Ctrl+C during advice skips the model request.
- Both a printable browser guide and Markdown instructions ship with the archive.

## Rollout

Extract into a new directory. Keep the previous release and its reports until acceptance testing is complete. Run the offline demo and provider-specific smoke tests before enabling AI for a team. Existing 1.x baselines can be used when their fields are valid. Keep the same tools and interpreter for comparisons. For rollback, launch the previous folder. The optional tools and Codex profile in the user's home directory are shared across versions.

## Limitations

This is a local, single-user CLI. It does not isolate hostile files, provide identity management for multiple users or enforce retention. Maintain a trusted PATH, use a private output location and limit access to reports. Use only provider endpoints and models approved for your environment. ZIP checksums detect transfer errors. No release signature or independent security audit is included.
