# hub-search

Local full-text search index for Red Hat Automation Hub collections.

Connects to the Galaxy API endpoints configured in `/etc/ansible/ansible.cfg`, indexes all collection metadata (names, descriptions, tags, module/plugin names), and provides fast local text search.

## Demo

<p align="center">
  <img src="demo.svg" alt="hub-search shortcuts in action. Search for palo and cisco.ios, list validated AWS collections, check indexing options, and view the index overview." />
</p>

## Installation

Requires Python 3.9 or later with SQLite FTS5 support. Use uv to install `hub-search` from this checkout. It gives the command its own Python environment and manages the launcher on your `PATH`. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
uv tool install .
hub-search --version
```

If uv reports that its executable directory is missing from `PATH`, run `uv tool update-shell` and open a new shell. To install updated code from the checkout, run `uv tool install --reinstall .`.

If you use pip, install into a virtual environment and invoke its launcher directly.

```bash
python3 -m venv "$HOME/.venvs/hub-search"
"$HOME/.venvs/hub-search/bin/python" -m pip install .
"$HOME/.venvs/hub-search/bin/hub-search" --version
```

### Check for duplicate launchers

When switching installation methods or investigating an unexpected version, run `type -a hub-search` in Bash or Zsh. The first match is the one your shell uses. Look for distinct paths, since a directory listed twice on `PATH` can show the same launcher twice. `hub-search --debug search cisco.ios` also shows the launcher and the Python code it loaded.

Keep one `hub-search` launcher on `PATH`. If you are switching from pip to uv, use `python3 -m pip show hub-search` to verify the old installation and then `python3 -m pip uninstall hub-search` with the same interpreter. If you are moving away from uv, use `uv tool uninstall hub-search` to remove its copy. Open a new shell and check `type -a hub-search` and `hub-search --version` again.

## Usage

Each shortcut accepts the same options as the full command.

| Command | Shortcut |
| --- | --- |
| `hub-search search palo` | `hub-search s palo` |
| `hub-search index` | `hub-search i` |
| `hub-search overview` | `hub-search o` |
| `hub-search list` | `hub-search l` |

### Version and diagnostics

```bash
hub-search --version
hub-search --debug search cisco.ios
hub-search search cisco.ios --debug --json
```

Use `-d` or `--debug` before or after any subcommand to see the launcher, loaded code, Python and SQLite versions, and index path. Search diagnostics also show the FTS5 query. Diagnostics go to stderr so JSON output stays parseable.

### Build the index

```bash
hub-search index
```

This fetches all collections from the configured Red Hat Automation Hub servers (published + validated) and stores them in a local SQLite FTS5 database at `~/.cache/hub-search/index.db`.

Options:
- `--servers automation_hub,validated_content` — index only specific servers
- `--incremental` — don't clear existing data before indexing

### Search

```bash
hub-search search network
hub-search search firewall -v        # verbose: show tags + modules
hub-search search "cisco ios" -n 5   # limit results
hub-search search windows --json     # JSON output
```

Searches across: FQCN, namespace, name, description, tags, and all module/plugin names within each collection.

### Index overview

Show collection counts by server and repository, plus the time and duration of the last indexing run. The original `stats` command remains available as an alias.

```bash
hub-search overview
```

### List all indexed collections

```bash
hub-search list
hub-search list --server validated_content
```

## Scheduled Re-indexing

The systemd example below assumes a system-wide launcher at `/usr/bin/hub-search`. For a user installation, copy the units to `~/.config/systemd/user/`, set the copied service's `ExecStart` to the absolute launcher path from `command -v hub-search` followed by `index`, and use `systemctl --user`.

```bash
sudo cp systemd/hub-search-index.service /etc/systemd/system/
sudo cp systemd/hub-search-index.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hub-search-index.timer
```

Default schedule: weekly on Monday at 06:00 with a random delay up to 10 minutes. Edit the timer's `OnCalendar` to adjust.

Manual trigger:

```bash
sudo systemctl start hub-search-index.service
```

## Configuration

The tool reads Galaxy server configuration from `/etc/ansible/ansible.cfg` by default. Override with `--ansible-cfg /path/to/ansible.cfg`.

The index database defaults to `~/.cache/hub-search/index.db`. Override with `--db /path/to/index.db`.

## Architecture

```
hub_search/
├── auth.py      # SSO token exchange + caching
├── client.py    # Galaxy API client with pagination
├── config.py    # ansible.cfg parser
├── db.py        # SQLite FTS5 index
├── indexer.py   # Orchestrates full/incremental indexing
└── cli.py       # argparse CLI
```

The indexer performs a full refresh by default: clears existing entries for the target server, then paginates through all collections and fetches version metadata for each. Token refresh is handled automatically with caching (tokens are reused until 60s before expiry).

## API Endpoints Used

| Repo | Base URL | Collections |
|------|----------|-------------|
| Published | `console.redhat.com/api/automation-hub/content/published/` | 201 |
| Validated | `console.redhat.com/api/automation-hub/content/validated/` | 45 |

Per collection, the indexer fetches:
- Collection index entry (namespace, name, latest version, download count)
- Version detail (description, tags, dependencies, contents list with module/plugin names)
