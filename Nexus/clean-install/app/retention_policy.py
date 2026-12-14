"""Shared policy for query-ready market data retention."""

import os


ACTIVE_MARKET_DAYS = int(os.environ.get("NEXUS_ACTIVE_MARKET_DAYS", "14"))
if not 1 <= ACTIVE_MARKET_DAYS <= 3650:
    raise ValueError("NEXUS_ACTIVE_MARKET_DAYS must be between 1 and 3650")
