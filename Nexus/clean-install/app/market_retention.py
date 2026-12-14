"""Keep recent normalized market data while preserving compressed source captures.

Blizzard API captures remain in api_snapshots.raw_gzip. Addon captures remain in
source_snapshots/snapshot_chunks. This job only trims their query-ready rows.
"""

import logging
import os

import psycopg

from retention_policy import ACTIVE_MARKET_DAYS


LOG = logging.getLogger("duckmoo.market_retention")
SNAPSHOT_BATCH = 10
OBSERVATION_BATCH = 1000


def ensure_index(conn, name, ddl):
    row = conn.execute(
        """SELECT i.indisvalid
           FROM pg_class idx
           JOIN pg_namespace ns ON ns.oid = idx.relnamespace
           JOIN pg_index i ON i.indexrelid = idx.oid
           WHERE ns.nspname = 'nexus' AND idx.relname = %s""",
        (name,),
    ).fetchone()
    if row and not row[0]:
        conn.execute(f"DROP INDEX CONCURRENTLY nexus.{name}")
        row = None
    if not row:
        conn.execute(ddl)


def old_source_links(conn, cutoff):
    last_id = 0
    total = 0
    while True:
        ids = [row[0] for row in conn.execute(
            """SELECT s.id
               FROM nexus.source_snapshots s
               WHERE s.id > %s AND s.captured_at < %s
                 AND EXISTS (SELECT 1 FROM nexus.snapshot_chunks c WHERE c.snapshot_id=s.id)
                 AND EXISTS (SELECT 1 FROM nexus.snapshot_market m WHERE m.snapshot_id=s.id)
               ORDER BY s.id LIMIT %s""",
            (last_id, cutoff, SNAPSHOT_BATCH),
        ).fetchall()]
        if not ids:
            break
        with conn.transaction():
            deleted = conn.execute(
                "DELETE FROM nexus.snapshot_market WHERE snapshot_id = ANY(%s)",
                (ids,),
            ).rowcount
        total += deleted
        last_id = ids[-1]
    return total


def old_api_listings(conn, cutoff):
    last_id = 0
    total = 0
    while True:
        ids = [row[0] for row in conn.execute(
            """SELECT id FROM nexus.api_snapshots
               WHERE id > %s AND fetched_at < %s
               ORDER BY id LIMIT %s""",
            (last_id, cutoff, SNAPSHOT_BATCH),
        ).fetchall()]
        if not ids:
            break
        with conn.transaction():
            deleted = conn.execute(
                "DELETE FROM nexus.auction_listings WHERE snapshot_id = ANY(%s)",
                (ids,),
            ).rowcount
        total += deleted
        last_id = ids[-1]
    return total


def old_observations(conn, cutoff):
    total_observations = 0
    total_links = 0
    while True:
        ids = [row[0] for row in conn.execute(
            """SELECT id FROM nexus.market_observations
               WHERE observed_at < %s
               ORDER BY observed_at LIMIT %s""",
            (cutoff, OBSERVATION_BATCH),
        ).fetchall()]
        if not ids:
            break
        with conn.transaction():
            total_links += conn.execute(
                "DELETE FROM nexus.snapshot_market WHERE observation_id = ANY(%s)",
                (ids,),
            ).rowcount
            total_observations += conn.execute(
                "DELETE FROM nexus.market_observations WHERE id = ANY(%s)",
                (ids,),
            ).rowcount
    return total_observations, total_links


def unlinked_unknown_observations(conn):
    """Drop observations without a timestamp once no retained capture links them.

    Unknown-time rows cannot be classified as recent, so keep them only while
    a retained source snapshot still references them. Their compressed source
    captures remain available if a later replay can assign a timestamp.
    """
    total = 0
    while True:
        ids = [row[0] for row in conn.execute(
            """SELECT o.id FROM nexus.market_observations o
               WHERE o.observed_at IS NULL
                 AND NOT EXISTS (
                   SELECT 1 FROM nexus.snapshot_market sm
                   WHERE sm.observation_id = o.id
                 )
               ORDER BY o.id LIMIT %s""",
            (OBSERVATION_BATCH,),
        ).fetchall()]
        if not ids:
            break
        with conn.transaction():
            total += conn.execute(
                "DELETE FROM nexus.market_observations WHERE id = ANY(%s)",
                (ids,),
            ).rowcount
    return total


def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    database_url = os.environ["DATABASE_URL"]
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(hashtextextended('duckmoo-market-retention',0))")
        cutoff = conn.execute(
            "SELECT now() - (%s * interval '1 day')", (ACTIVE_MARKET_DAYS,)
        ).fetchone()[0]
        LOG.info("Starting %s-day market retention; cutoff=%s", ACTIVE_MARKET_DAYS, cutoff.isoformat())

        # First remove archived snapshots' large relationship rows. Their exact
        # compressed source chunks are deliberately retained for later replay.
        source_links = old_source_links(conn, cutoff)
        LOG.info("Removed %s expired snapshot-to-market links", source_links)

        # These indexes make observation expiration efficient without adding a
        # large B-tree over the high-cardinality snapshot relationship table.
        ensure_index(
            conn,
            "market_observed_at_retention_idx",
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS market_observed_at_retention_idx "
            "ON nexus.market_observations (observed_at)",
        )
        ensure_index(
            conn,
            "snapshot_market_observation_retention_hash",
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS snapshot_market_observation_retention_hash "
            "ON nexus.snapshot_market USING hash (observation_id)",
        )

        observations, links = old_observations(conn, cutoff)
        unknown = unlinked_unknown_observations(conn)
        api_listings = old_api_listings(conn, cutoff)
        conn.execute("DELETE FROM nexus.commodity_daily_prices WHERE day < (now() AT TIME ZONE 'America/Chicago')::date - 180")
        LOG.info(
            "Removed %s expired market observations, %s related links, %s "
            "unlinked unknown-time observations, and %s "
            "expired API listings; compressed "
            "source archives and API snapshot archives were kept",
            observations,
            links,
            unknown,
            api_listings,
        )


if __name__ == "__main__":
    main()
