# HEXVEIL field guide

Run your first local review, choose an optional advisor, and decide which findings should stop a release. These examples use Kali Linux, Python 3.11 or newer and Bash. Start in the extracted HEXVEIL folder unless a step says otherwise.

## Install and verify

Download the ZIP and its matching checksum from the release. In the download folder, compare the checksum with a trusted copy before extraction. A checksum detects a changed download. It does not authenticate the publisher.

```bash
sha256sum -c NETRINIX-HEXVEIL-1.1.0.zip.sha256
unzip NETRINIX-HEXVEIL-1.1.0.zip
cd NETRINIX-HEXVEIL-1.1.0
python3 -I hexveil --version
```

Expect OK and version 1.1.0. Use a regular account and a trusted installation folder. You can keep the previous release for rollback. The new version uses a separate folder. The launcher works without root, a virtual environment or an API key.

Run `python3 -I hexveil` to open the animated menu. Select 1 for a demo, 2 for a local project, 3 for SARIF import, 4 to inspect tools, 5 to set up Ruff, 6 for ChatGPT sign-in or 7 for a device code. The menu exits after one operation. Press Enter at the advisor prompt to keep AI off.

## Without AI

For a first run with no downloads, external tools or model requests, use the built-in checks. They parse Python, JSON and TOML and detect duplicate JSON properties. HEXVEIL never imports the reviewed project or runs its test suite.

```bash
python3 -I hexveil demo --offline
```

Expect 8 files, 2 high and 1 medium. The demo creates temporary files and writes a report. The planted errors are intentional. Open the printed HTML path with your browser. Expand a finding to see the suggested repair.

For deeper Python checks without AI, install Ruff once while connected. Setup checks for a working installation first. If missing, it tries a private virtual environment and then pipx. It prints the official manual installation link if both attempts fail.

```bash
python3 -I hexveil setup
python3 -I hexveil demo --ai off
python3 -I hexveil review "$HOME/projects/my-project" --ai off --out "$HOME/hexveil-reports"
```

Replace the example project path with a local folder you own or maintain. With Ruff the demo should report 3 high, 3 medium and 1 low. After setup, `--ai off` can use the installed Ruff locally. It never requests model advice. Use `--offline` when you want only built-in checks. Use `--install-missing` instead of setup to permit installation during a review.

## Codex with ChatGPT

Choose this path for browser sign-in without an API key. Your ChatGPT account must have Codex access. Use the following commands in order. The first starts the official Codex login flow. Complete sign-in in the browser and return to the terminal.

```bash
python3 -I hexveil login
python3 -I hexveil doctor
python3 -I hexveil demo --ai codex --require-ai
```

Confirm that the doctor shows Signed in and the report lists Codex as advisor. If the browser cannot open on Kali, run `python3 -I hexveil login --device` and follow the URL and code from your own terminal. Keep sign-in codes private. Device login may depend on account settings.

```bash
python3 -I hexveil review "$HOME/projects/my-project" --ai codex
```

Omit `--model` to use the Codex default. To select an available GPT model, append `--model` followed by its supported ID. HEXVEIL uses a separate Codex profile and does not reuse desktop sign-in. Requests run in an empty temporary directory with read-only mode, an ephemeral session and shell and web search disabled.

If Codex is absent, login tries the official npm package in a private directory, then retries with cached and platform-specific packages. Use a supported Node.js installation with npm or follow the [Codex CLI instructions](https://developers.openai.com/codex/cli/). See [OpenAI authentication](https://developers.openai.com/codex/auth/) for account issues.

Sign out of the HEXVEIL profile on a shared computer.

```bash
python3 -I hexveil logout
```

## Local AI with Ollama

Use a local model already present on your machine. Review the [Linux setup instructions](https://ollama.com/download/linux) if needed. Start the service before continuing. If it is not running, start `ollama serve` in a separate terminal. HEXVEIL talks to 127.0.0.1 on port 11434.

```bash
ollama list
```

If the example model is absent, download it once with `ollama pull qwen3:0.6b`. Substitute another installed local model if preferred. A completed model download does not guarantee the machine has enough resources to run inference.

```bash
python3 -I hexveil demo --ai ollama --model qwen3:0.6b --require-ai
python3 -I hexveil review "$HOME/projects/my-project" --ai ollama --model qwen3:0.6b
```

If startup is slow, try `HEXVEIL_OLLAMA_TIMEOUT=300 python3 -I hexveil demo --ai ollama --model qwen3:0.6b`. This socket timeout defaults to 90 seconds and accepts 5 to 900. Use `ollama ps` to check whether the model loaded. If repeated timeouts persist, use offline mode or a different advisor. See the [Ollama chat API](https://docs.ollama.com/api/chat).

## AI with an HTTPS API

Use a provider that accepts non-streaming Chat Completions and bearer authentication. Confirm the exact endpoint and model with the provider before entering the key. This example uses the [OpenAI Chat Completions endpoint](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/). API access and billing are separate from Codex sign-in.

Start Bash first if the current shell is Zsh. The following block prompts for a model ID and a key without putting the key in shell history. The subshell discards the variables on exit. Run the demo first and review the provider status before using it on a project.

```bash
(
  export HEXVEIL_API_URL='https://api.openai.com/v1/chat/completions'
  read -r -p 'Model ID available to your account > ' HEXVEIL_MODEL
  read -rs -p 'API key > ' HEXVEIL_API_KEY
  printf '\n'
  export HEXVEIL_MODEL HEXVEIL_API_KEY
  python3 -I hexveil demo --ai api --require-ai
)
```

For a project run, repeat the block and replace `demo` with `review "$HOME/projects/my-project"`. For automated use, inject the three variables from your CI secret store. Do not embed credentials in scripts, command arguments or shared reports. The client expects a response at `choices[0].message.content`. It rejects plain HTTP and does not follow redirects.

## Read and share results

Each run creates a new HV folder under `reports/` or the directory passed to `--out`. Store reports outside the reviewed project. The reviewer publishes all three files together after they are written. On Linux it requests mode 700 on each run directory and 600 on the files. Use a filesystem that enforces those permissions.

- **report.html** opens offline. Search by title, rule or path. Filter priorities and expand the next step. Printing includes every finding, even filtered rows.
- **report.json** contains the full findings, locations, guidance, warnings and comparison data. Keep it private and use it for a baseline.
- **summary.json** contains aggregate counts and status only. It omits project names, paths, SARIF messages and model text. Review the counts before sharing.
- **Coverage** describes whether selected checks completed. A complete review does not establish that a project is secure or free of bugs.
- **Advisor** shows the actual provider. Rules means local guidance. In JSON look for `ai_status` values off, used, fallback or no_findings.

AI receives a fixed instruction, priority totals, built-in rule category counts and two flags for import and incomplete coverage. No raw source, paths or imported messages are placed in the prompt. The selected provider handles its own authentication and service metadata. Model advice cannot modify the findings or execute fixes. Verify suggestions with your own tests. Press Ctrl+C during the AI request to skip it and retain local results.

## Compare reviews and automate CI

Import the included synthetic SARIF first. Expect three distinct findings and one merged duplicate. A real import reads existing SARIF 2.1.0 results. It does not rerun the original tool.

```bash
python3 -I hexveil import examples/sample.sarif --offline
```

For a repeatable baseline, use the same project name, review mode, interpreter and tools. This Bash example keeps the report path from a completed run. Use only a trusted baseline. If the first command reports incomplete coverage, fix the warnings and run it again.

```bash
project="$HOME/projects/my-project"
baseline=$(
  set -o pipefail
  python3 -I hexveil review "$project" --offline --json |
    python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit("Incomplete review") if d["coverage"]!="complete" else print(d["directory"]+"/report.json")'
)
echo "$baseline"
```

After changes, gate only new findings and increases in priority. Use `--fail-on high` without `--new-only` to include existing high findings as well.

```bash
python3 -I hexveil review "$project" --offline --baseline "$baseline" --new-only --fail-on high --json
```

The JSON on stdout includes the local output directory. Keep it internal. Progress goes to stderr. For failures before a report exists, check the exit status and stderr. The priority order is high, medium, low, info. A threshold includes all higher priorities.

- **0** means report generated without a failing gate. With no gate, check coverage before relying on results.
- **1** means at least one qualifying finding reached the threshold.
- **2** means an input, setup or output error, incomplete gated coverage, or required AI unavailable. With findings, `--require-ai` makes AI fallback fail the run. Without findings no model call is needed.
- **130** means cancellation outside the advisor step.

Identifiers depend on rule, display location and title. Line changes can produce new identifiers. A finding that disappears needs verification. A project folder name alone cannot distinguish two unrelated projects. Keep separate baselines per repository.

## Troubleshooting and limits

Run `python3 -I hexveil doctor` for installed tool paths and configuration presence. It does not send a paid model request. Verify providers separately with the synthetic demo and `--require-ai`. If Codex is signed out, use login. For a provider error check the endpoint, account access and quota. For Ruff setup errors see [Ruff installation](https://docs.astral.sh/ruff/installation/).

Only review trusted local files. Python checks use the current parser and selected Ruff rules. Standard JSON and TOML are supported. Common build, dependency and environment directories are excluded. Files over 1 MiB, symlinks and unreadable inputs can be skipped. Limits are 2,000 files, about 64 MiB of source, 24 MiB per imported document and 5,000 collected findings. Split larger inputs and inspect warnings.

SARIF uses the first physical location and inline messages. Error maps to high, warning or omitted level to medium, note to low, and none to info. External references are not resolved. Imported paths and messages may contain sensitive data. Reports are retained until you remove them.

Run `python3 -m unittest discover -s tests -v` inside the trusted extracted folder for regression checks. The Ruff test skips if unavailable. Authentication and provider tests use simulated replies. Run the real provider demo before enabling AI for your team. Set `HEXVEIL_NO_MOTION=1` or `NO_COLOR=1` for a quieter terminal.
