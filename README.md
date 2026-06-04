# hub-search

Local full-text search index for Red Hat Automation Hub collections.

Connects to the Galaxy API endpoints configured in `/etc/ansible/ansible.cfg`, indexes all collection metadata (names, descriptions, tags, module/plugin names), and provides fast local text search.

## Demo

<p align="center">
  <img src="demo.svg" alt="hub-search demo" />
</p>

## Installation

```bash
pip install -e .
```

## Usage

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

### Stats

```bash
hub-search stats
```

### List all indexed collections

```bash
hub-search list
hub-search list --server validated_content
```

## Scheduled Re-indexing

Systemd unit files are provided in `systemd/`:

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
