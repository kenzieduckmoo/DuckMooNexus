CREATE TABLE IF NOT EXISTS nexus.commodity_daily_prices (
 region text NOT NULL,
 day date NOT NULL,
 item_id bigint NOT NULL,
 sampled_at timestamptz NOT NULL,
 price_copper bigint NOT NULL CHECK(price_copper>0),
 PRIMARY KEY(region,day,item_id)
);
CREATE INDEX IF NOT EXISTS commodity_daily_item ON nexus.commodity_daily_prices(region,item_id,day);

-- Use the valid quote closest to Chicago noon for each item and day. The
-- observation time stays attached, and the same snapshot can be replayed.
CREATE OR REPLACE FUNCTION nexus.record_commodity_day(snapshot bigint)
RETURNS void LANGUAGE sql AS $$
 INSERT INTO nexus.commodity_daily_prices AS daily(region,day,item_id,sampled_at,price_copper)
 SELECT s.region,(s.at AT TIME ZONE 'America/Chicago')::date,a.item_id,s.at,min(a.unit_price_copper)
 FROM (
  SELECT id,region,coalesce(source_modified_at,fetched_at) AS at
  FROM nexus.api_snapshots WHERE id=snapshot AND scope='commodities'
 ) s
 JOIN nexus.auction_listings a ON a.snapshot_id=s.id
 WHERE a.unit_price_copper>0 AND s.at>=now()-interval '180 days'
 GROUP BY s.region,s.at,a.item_id HAVING count(DISTINCT a.item_variant)=1
 ON CONFLICT(region,day,item_id) DO UPDATE SET
  sampled_at=EXCLUDED.sampled_at,price_copper=EXCLUDED.price_copper
 WHERE (abs(extract(epoch FROM ((EXCLUDED.sampled_at AT TIME ZONE 'America/Chicago')- (EXCLUDED.day+time '12:00')))),EXCLUDED.sampled_at)
    < (abs(extract(epoch FROM ((daily.sampled_at AT TIME ZONE 'America/Chicago')-(daily.day+time '12:00')))),daily.sampled_at);
$$;
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='nexus_web') THEN
  GRANT SELECT ON nexus.commodity_daily_prices TO nexus_web;
 END IF;
END $$;
INSERT INTO nexus.schema_migrations(version) VALUES(25) ON CONFLICT DO NOTHING;
