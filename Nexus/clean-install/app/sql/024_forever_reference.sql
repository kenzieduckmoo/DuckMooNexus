-- Forever IDs and icons must never be resolved through the Retail cache.
CREATE TABLE IF NOT EXISTS nexus.forever_api_items (
 region text NOT NULL CHECK(region IN ('us','eu','kr','tw')),
 item_id bigint NOT NULL CHECK(item_id>0),
 api_namespace text NOT NULL CHECK(api_namespace ~ '^static-[0-9._]+-forever-(us|eu|kr|tw)$'),
 payload jsonb NOT NULL DEFAULT '{}'::jsonb,
 media jsonb NOT NULL DEFAULT '{}'::jsonb,
 icon text,
 details_status integer,
 media_status integer,
 details_at timestamptz,
 media_at timestamptz,
 checked_at timestamptz NOT NULL DEFAULT now(),
 next_check timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(region,item_id,api_namespace)
);
CREATE INDEX IF NOT EXISTS forever_api_items_pending ON nexus.forever_api_items(next_check);
CREATE TABLE IF NOT EXISTS nexus.forever_api_checks (
 region text NOT NULL,
 resource text NOT NULL,
 api_namespace text NOT NULL,
 endpoint text NOT NULL,
 status integer NOT NULL,
 payload jsonb,
 observed_at timestamptz,
 checked_at timestamptz NOT NULL DEFAULT now(),
 next_check timestamptz NOT NULL,
 PRIMARY KEY(region,resource,api_namespace)
);
DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='nexus_web') THEN
 GRANT SELECT ON nexus.forever_api_items,nexus.forever_api_checks TO nexus_web;
END IF; END $$;
INSERT INTO nexus.schema_migrations(version) VALUES(24) ON CONFLICT DO NOTHING;
