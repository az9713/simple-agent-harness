# Prerequisites

## Python

Python 3.10 or later is required.

```bash
python --version
# Python 3.10.x or higher
```

If you need to install Python, download it from [python.org](https://python.org) or use your system package manager.

## Anthropic API key

The harness calls the Claude API directly. You need an Anthropic API key with access to Claude Sonnet 4.6 (the default model).

Get a key at [console.anthropic.com](https://console.anthropic.com).

Export it before running the harness:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

To make this permanent, add it to your shell profile (`~/.bashrc`, `~/.zshrc`, etc.).

## Dependencies

The harness has two runtime dependencies:

| Package | Version | Purpose |
|---------|---------|---------|
| `anthropic` | >=0.40.0 | Claude API client |
| `pydantic` | >=2.0 | Artifact schema validation |

Install them:

```bash
pip install anthropic pydantic
```

Or install the harness package directly from the repo root:

```bash
pip install -e .
```

## ripgrep (optional but recommended)

The `search` tool uses ripgrep (`rg`) when available, falling back to a Python stdlib implementation. ripgrep is substantially faster for large codebases.

Install:

```bash
# macOS
brew install ripgrep

# Ubuntu/Debian
apt install ripgrep

# Windows (Scoop)
scoop install ripgrep
```

Verify:

```bash
rg --version
# ripgrep 14.x.x
```

## Verify everything works

```bash
python -c "import anthropic, pydantic; print('dependencies OK')"
python -m harness --help
```

Expected output from the second command:

```
usage: harness [-h] {run,resume,inspect,list} ...

Three-role coding agent harness (Planner -> Generator <-> Evaluator)
...
```
