BEGIN;

CREATE TYPE "NorthStar".supplier_status AS ENUM (
    'ACTIVE',
    'INACTIVE'
);

CREATE TABLE "NorthStar".suppliers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    supplier_code VARCHAR(12) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    country CHAR(2) NOT NULL,
    category VARCHAR(80) NOT NULL,
    erp_reference VARCHAR(40) UNIQUE,
    contact_name VARCHAR(120),
    contact_email VARCHAR(254),
    status "NorthStar".supplier_status NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_suppliers_country_code CHECK (country ~ '^[A-Z]{2}$')
);

CREATE UNIQUE INDEX uq_suppliers_name_country_ci
    ON "NorthStar".suppliers (LOWER(name), country);

COMMIT;
