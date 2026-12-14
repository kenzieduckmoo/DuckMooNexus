CREATE TABLE IF NOT EXISTS nexus.forever_protected_profiles (
 character_guid text PRIMARY KEY CHECK(character_guid ~ '^Player-[0-9]+-[0-9A-F]{8}$'),
 observed_at timestamptz NOT NULL DEFAULT now(),
 surname text,
 copper bigint CHECK(copper>=0),
 zone text,
 bind_zone text,
 stats jsonb NOT NULL
);
REVOKE ALL ON nexus.forever_protected_profiles FROM PUBLIC;
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='nexus_oauth') THEN
  GRANT SELECT,INSERT,UPDATE ON nexus.forever_protected_profiles TO nexus_oauth;
 END IF;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='nexus_web') THEN
  GRANT SELECT ON nexus.forever_protected_profiles TO nexus_web;
 END IF;
END $$;
INSERT INTO nexus.schema_migrations(version) VALUES(26) ON CONFLICT DO NOTHING;
