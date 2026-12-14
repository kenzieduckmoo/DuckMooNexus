-- OAuth storage is isolated from the website's general read-only role.
CREATE TABLE IF NOT EXISTS nexus.bnet_oauth_pending (
 state_hash text PRIMARY KEY CHECK(state_hash ~ '^[a-f0-9]{64}$'),
 binding_hash text NOT NULL CHECK(binding_hash ~ '^[a-f0-9]{64}$'),
 expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS nexus.bnet_oauth_connections (
 session_hash text PRIMARY KEY CHECK(session_hash ~ '^[a-f0-9]{64}$'),
 token_cipher text NOT NULL,
 scope text NOT NULL CHECK(scope='wow.profile'),
 expires_at timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON nexus.bnet_oauth_pending,nexus.bnet_oauth_connections FROM PUBLIC;
DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='nexus_web') THEN
 REVOKE ALL ON nexus.bnet_oauth_pending,nexus.bnet_oauth_connections FROM nexus_web;
END IF; END $$;
INSERT INTO nexus.schema_migrations(version) VALUES(23) ON CONFLICT DO NOTHING;
