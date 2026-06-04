"""CLI interface for hub-search."""

import argparse
import json
import logging
import sys

from .config import load_config
from .db import SearchDB
from .indexer import run_index


def cmd_index(args):
    config = load_config(ansible_cfg=args.ansible_cfg, db_path=args.db)
    servers = args.servers.split(",") if args.servers else None
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    run_index(config, servers=servers, full_refresh=not args.incremental)


def cmd_search(args):
    config = load_config(ansible_cfg=args.ansible_cfg, db_path=args.db)
    db = SearchDB(config.db_path)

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


def cmd_stats(args):
    config = load_config(ansible_cfg=args.ansible_cfg, db_path=args.db)
    db = SearchDB(config.db_path)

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
    config = load_config(ansible_cfg=args.ansible_cfg, db_path=args.db)
    db = SearchDB(config.db_path)
    results = db.list_all(server_name=args.server)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            desc = (r.get("description") or "")[:60]
            print(f"{r['fqcn']:<45} {r.get('version',''):<10} {desc}")

    db.close()


def main():
    parser = argparse.ArgumentParser(
        prog="hub-search",
        description="Search Red Hat Automation Hub collections locally.",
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
    p_index = sub.add_parser("index", help="Build or refresh the search index")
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
    p_search = sub.add_parser("search", help="Search indexed collections")
    p_search.add_argument("query", nargs="+", help="Search terms")
    p_search.add_argument("-n", "--limit", type=int, default=20, help="Max results")
    p_search.add_argument("-v", "--verbose", action="store_true", help="Show tags and content names")
    p_search.add_argument("--json", action="store_true", help="Output as JSON")
    p_search.set_defaults(func=cmd_search)

    # stats
    p_stats = sub.add_parser("stats", help="Show index statistics")
    p_stats.set_defaults(func=cmd_stats)

    # list
    p_list = sub.add_parser("list", help="List all indexed collections")
    p_list.add_argument("--server", help="Filter by server name")
    p_list.add_argument("--json", action="store_true", help="Output as JSON")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
