-- AeroTrace Postgres bootstrap (runs once on a fresh volume).
-- One cluster; one logical database per service (ADR-0002). The default
-- database (identity_db) is created by the image; the rest are created here.

CREATE DATABASE vehicle_db OWNER aerotrace;
CREATE DATABASE inventory_db OWNER aerotrace;
CREATE DATABASE audit_db OWNER aerotrace;

-- Enable pgvector in each logical database (used from Phase 9).
\connect identity_db
CREATE EXTENSION IF NOT EXISTS vector;

\connect vehicle_db
CREATE EXTENSION IF NOT EXISTS vector;

\connect inventory_db
CREATE EXTENSION IF NOT EXISTS vector;

\connect audit_db
CREATE EXTENSION IF NOT EXISTS vector;
