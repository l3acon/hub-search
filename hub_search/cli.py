"""CLI interface for hub-search."""

import argparse
import json
import logging
import sys

from . import __version__
from .config import load_config

logger = logging.getLogger("hub_search.cli")


def _load_config(args):
    logger.debug("Ansible config: %s", args.ansible_cfg)
    config = load_config(ansible_cfg=args.ansible_cfg, db_path=args.db)
    logger.debug("Index database: %s", config.db_path.absolute())
    return config


def _open_db(args):
    from .db import SearchDB

    return SearchDB(_load_config(args).db_path)


def cmd_index(args):
    from .indexer import run_index

    config = _load_config(args)
    servers = args.servers.split(",") if args.servers else None
    logger.debug("Index mode: %s", "incremental" if args.incremental else "full refresh")
    run_index(config, servers=servers, full_refresh=not args.incremental)


def cmd_search(args):
    db = _open_db(args)
    query = " ".join(args.query)
    results = db.search(query, limit=args.limit)

    if not results:
        print(f"No results for: {query}")
        db.close()
        return

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(f"{'FQCN':<45} {'Ver':<10} {'Repo':<12} Description")
        print("-" * 100)
        for r in results:
            desc = (r["description"] or "")[:50]
            print(f"{r['fqcn']:<45} {r['version']:<10} {r['repository']:<12} {desc}")

            if args.verbose:
                tags = r.get("tags", "")
                contents = json.loads(r.get("contents", "[]"))
                content_names = [c["name"] for c in contents[:10]]
                if tags:
                    print(f"  tags: {tags}")
                if content_names:
                    more = f" (+{len(contents) - 10} more)" if len(contents) > 10 else ""
                    print(f"  modules/plugins: {', '.join(content_names)}{more}")
                print()

    db.close()


def cmd_overview(args):
    db = _open_db(args)

    stats = db.stats()
    last_time = db.get_meta("last_index_time")
    last_duration = db.get_meta("last_index_duration_s")

    print("Index Statistics:")
    print("-" * 40)
    for name, count in stats.items():
        print(f"  {name}: {count} collections")
    total = sum(stats.values())
    print(f"  Total: {total} collections")
    print()
    if last_time:
        print(f"  Last indexed: {last_time}")
    if last_duration:
        print(f"  Duration: {last_duration}s")

    db.close()


def cmd_list(args):
    db = _open_db(args)
    results = db.list_all(server_name=args.server)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            desc = (r.get("description") or "")[:60]
            print(f"{r['fqcn']:<45} {r.get('version',''):<10} {desc}")

    db.close()


def main():
    diagnostics = argparse.ArgumentParser(add_help=False)
    diagnostics.add_argument(
        "-d", "--debug",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Write diagnostic information to stderr",
    )
    parser = argparse.ArgumentParser(
        prog="hub-search",
        description="Search Red Hat Automation Hub collections locally.",
        parents=[diagnostics],
    )
    parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Show the hub-search version and exit",
    )
    parser.add_argument(
        "--ansible-cfg",
        default="/etc/ansible/ansible.cfg",
        help="Path to ansible.cfg (default: /etc/ansible/ansible.cfg)",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Path to index database (default: ~/.cache/hub-search/index.db)",
    )

    sub = parser.add_subparsers(dest="command")

    # index
    p_index = sub.add_parser(
        "index", aliases=["i"], parents=[diagnostics], help="Build or refresh the search index"
    )
    p_index.add_argument(
        "--servers",
        help="Comma-separated server names to index (default: all Red Hat servers)",
    )
    p_index.add_argument(
        "--incremental",
        action="store_true",
        help="Don't clear existing data before indexing",
    )
    p_index.set_defaults(func=cmd_index)

    # search
    p_search = sub.add_parser(
        "search", aliases=["s"], parents=[diagnostics], help="Search indexed collections"
    )
    p_search.add_argument("query", nargs="+", help="Search terms")
    p_search.add_argument("-n", "--limit", type=int, default=20, help="Max results")
    p_search.add_argument("-v", "--verbose", action="store_true", help="Show tags and content names")
    p_search.add_argument("--json", action="store_true", help="Output as JSON")
    p_search.set_defaults(func=cmd_search)

    # overview
    p_overview = sub.add_parser(
        "overview", aliases=["o", "stats"], parents=[diagnostics], help="Show index statistics"
    )
    p_overview.set_defaults(func=cmd_overview)

    # list
    p_list = sub.add_parser(
        "list", aliases=["l"], parents=[diagnostics], help="List all indexed collections"
    )
    p_list.add_argument("--server", help="Filter by server name")
    p_list.add_argument("--json", action="store_true", help="Output as JSON")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    logging.basicConfig(
        level=logging.INFO if args.func is cmd_index else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )
    if getattr(args, "debug", False):
        import sqlite3

        logging.getLogger(__package__).setLevel(logging.DEBUG)
        logger.debug("hub-search %s", __version__)
        logger.debug("Launcher: %s", sys.argv[0])
        logger.debug("Loaded CLI: %s", __file__)
        logger.debug("Python %s (%s)", sys.version.split()[0], sys.executable)
        logger.debug("SQLite %s", sqlite3.sqlite_version)

    args.func(args)


if __name__ == "__main__":
    main()
