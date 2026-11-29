BEGIN;

CREATE TYPE "NorthStar".audit_action AS ENUM (
    'SUPPLIER_CREATED',
    'SUPPLIER_UPDATED',
    'CONTRACT_CREATED',
    'CONTRACT_UPDATED',
    'VERSION_UPLOADED',
    'APPROVERS_ASSIGNED',
    'DOCUMENT_VIEWED',
    'LOGIN'
);

CREATE TABLE "NorthStar".audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR NOT NULL,
    entity_id UUID NOT NULL,
    contract_id UUID REFERENCES "NorthStar".contracts(id),
    action "NorthStar".audit_action NOT NULL,
    actor_user_id UUID NOT NULL REFERENCES "NorthStar".users(id),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX ix_audit_events_contract_occurred_at
    ON "NorthStar".audit_events (contract_id, occurred_at DESC);

COMMIT;
