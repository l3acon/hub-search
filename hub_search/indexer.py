"""Collection indexer - fetches and stores collection metadata."""

import logging
import time
from datetime import datetime, timezone
from typing import Optional

from .client import HubClient
from .config import Config, GalaxyServer
from .db import SearchDB

logger = logging.getLogger(__name__)


def index_server(db: SearchDB, server: GalaxyServer, *, full_refresh: bool = True):
    """Index all collections from a single Galaxy server."""
    client = HubClient(server)

    total = client.get_collection_count()
    logger.info("Server %s (%s): %d collections to index", server.name, client._repo_name, total)

    if full_refresh:
        db.clear(server_name=server.name)

    indexed = 0
    errors = 0
    for collection in client.iter_collections():
        fqcn = f"{collection['namespace']}.{collection['name']}"
        try:
            info = client.fetch_full_collection_info(collection)
            db.upsert(info)
            indexed += 1
            if indexed % 25 == 0:
                logger.info("  Progress: %d/%d indexed", indexed, total)
        except Exception as e:
            errors += 1
            logger.warning("  Failed to index %s: %s", fqcn, e)

    db.commit()
    logger.info(
        "Server %s complete: %d indexed, %d errors", server.name, indexed, errors
    )
    return indexed, errors


def run_index(config: Config, servers: Optional[list[str]] = None, full_refresh: bool = True):
    """Run a full indexing pass across configured servers.

    Args:
        config: Loaded Config object.
        servers: Optional list of server names to index. If None, indexes all Red Hat servers.
        full_refresh: If True, clears existing data before re-indexing.
    """
    db = SearchDB(config.db_path)

    target_servers = config.redhat_servers
    if servers:
        target_servers = [s for s in config.servers if s.name in servers]

    if not target_servers:
        logger.error("No servers to index. Check ansible.cfg configuration.")
        return

    start = time.time()
    total_indexed = 0
    total_errors = 0

    for server in target_servers:
        try:
            indexed, errors = index_server(db, server, full_refresh=full_refresh)
            total_indexed += indexed
            total_errors += errors
        except Exception as e:
            logger.error("Failed to index server %s: %s", server.name, e)

    elapsed = time.time() - start
    db.set_meta("last_index_time", datetime.now(timezone.utc).isoformat())
    db.set_meta("last_index_duration_s", f"{elapsed:.1f}")
    db.set_meta("last_index_total", str(total_indexed))

    logger.info(
        "Indexing complete: %d collections in %.1fs (%d errors)",
        total_indexed,
        elapsed,
        total_errors,
    )
    db.close()
