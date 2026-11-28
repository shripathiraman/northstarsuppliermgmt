BEGIN;

CREATE TYPE "NorthStar".contract_type AS ENUM (
    'SERVICES',
    'LICENCE',
    'SLA',
    'SUPPLY',
    'OTHER'
);

CREATE TYPE "NorthStar".contract_status AS ENUM (
    'DRAFT',
    'IN_REVIEW',
    'APPROVED',
    'SIGNED',
    'ACTIVE',
    'TERMINATED'
);

CREATE TABLE "NorthStar".contracts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_ref VARCHAR(16) NOT NULL UNIQUE,
    title VARCHAR(200) NOT NULL,
    supplier_id UUID NOT NULL REFERENCES "NorthStar".suppliers(id),
    owner_user_id UUID NOT NULL REFERENCES "NorthStar".users(id),
    contract_type "NorthStar".contract_type NOT NULL,
    status "NorthStar".contract_status NOT NULL DEFAULT 'DRAFT',
    start_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    notice_period_days INTEGER NOT NULL,
    notice_deadline DATE GENERATED ALWAYS AS (expiry_date - notice_period_days) STORED,
    value NUMERIC(14, 2),
    currency CHAR(3),
    next_action_text VARCHAR(300),
    next_action_owner_id UUID REFERENCES "NorthStar".users(id),
    next_action_due DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_contracts_date_range CHECK (expiry_date > start_date),
    CONSTRAINT ck_contracts_notice_period CHECK (notice_period_days >= 0),
    CONSTRAINT ck_contracts_notice_deadline CHECK (notice_deadline >= start_date),
    CONSTRAINT ck_contracts_value CHECK (value IS NULL OR value >= 0),
    CONSTRAINT ck_contracts_currency CHECK (
        currency IS NULL OR currency ~ '^[A-Z]{3}$'
    )
);

CREATE INDEX ix_contracts_notice_deadline
    ON "NorthStar".contracts (notice_deadline);

CREATE INDEX ix_contracts_owner_user_id
    ON "NorthStar".contracts (owner_user_id);

COMMIT;
