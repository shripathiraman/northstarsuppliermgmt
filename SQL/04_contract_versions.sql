BEGIN;

CREATE TYPE "NorthStar".version_status AS ENUM (
    'DRAFT',
    'APPROVED',
    'SUPERSEDED'
);

CREATE TABLE "NorthStar".contract_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_id UUID NOT NULL REFERENCES "NorthStar".contracts(id),
    version_no INTEGER NOT NULL,
    version_status "NorthStar".version_status NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    mime_type VARCHAR(127) NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    storage_key VARCHAR NOT NULL UNIQUE,
    uploaded_by UUID NOT NULL REFERENCES "NorthStar".users(id),
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_contract_versions_contract_version
        UNIQUE (contract_id, version_no),
    CONSTRAINT ck_contract_versions_version_no CHECK (version_no > 0),
    CONSTRAINT ck_contract_versions_size_bytes
        CHECK (size_bytes BETWEEN 1 AND 20971520),
    CONSTRAINT ck_contract_versions_sha256
        CHECK (sha256 ~ '^[0-9a-f]{64}$')
);

CREATE UNIQUE INDEX uq_contract_versions_approved_per_contract
    ON "NorthStar".contract_versions (contract_id)
    WHERE version_status = 'APPROVED';

COMMIT;
