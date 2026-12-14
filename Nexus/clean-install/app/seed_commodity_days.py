"""Backfill one comparable quote per item/day from archived commodity snapshots."""
import gzip
import json
import os

import psycopg


def day_quotes(raw):
    quotes = {}
    ambiguous = set()
    for auction in json.loads(gzip.decompress(raw))['auctions']:
        price = auction.get('unit_price')
        if type(price) is not int or price <= 0:
            continue
        variant = auction['item']
        item = variant['id']
        if item in ambiguous:
            continue
        if item not in quotes:
            quotes[item] = (variant, price)
        elif quotes[item][0] != variant:
            quotes.pop(item)
            ambiguous.add(item)
        elif price < quotes[item][1]:
            quotes[item] = (variant, price)
    return quotes


def main():
    with psycopg.connect(os.environ['DATABASE_URL'], autocommit=True) as conn:
        selected = conn.execute("""
            SELECT DISTINCT ON(day) id,day,at
            FROM (
                SELECT id,coalesce(source_modified_at,fetched_at) AS at,
                    (coalesce(source_modified_at,fetched_at) AT TIME ZONE 'America/Chicago')::date AS day
                FROM nexus.api_snapshots
                WHERE region='us' AND scope='commodities'
                  AND fetched_at>=now()-interval '56 days' AND octet_length(raw_gzip)>0
            ) snapshots
            ORDER BY day, abs(extract(epoch FROM ((at AT TIME ZONE 'America/Chicago')-(day+time '12:00')))),at
        """).fetchall()
        for snapshot, day, sampled_at in selected:
            raw, = conn.execute("SELECT raw_gzip FROM nexus.api_snapshots WHERE id=%s", (snapshot,)).fetchone()
            if not raw:
                continue
            quotes = day_quotes(raw)
            with conn.transaction(), conn.cursor() as cur:
                cur.execute("CREATE TEMP TABLE day_seed (LIKE nexus.commodity_daily_prices) ON COMMIT DROP")
                with cur.copy('COPY day_seed FROM STDIN') as copy:
                    for item, (_, price) in quotes.items():
                        copy.write_row(('us', day, item, sampled_at, price))
                cur.execute("INSERT INTO nexus.commodity_daily_prices SELECT * FROM day_seed ON CONFLICT DO NOTHING")
            print(f'{day}: {len(quotes)} item quotes', flush=True)


if __name__ == '__main__':
    main()
