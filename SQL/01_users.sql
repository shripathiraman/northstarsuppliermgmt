BEGIN;

CREATE TYPE "NorthStar".user_role AS ENUM (
    'PROCUREMENT',
    'LEGAL',
    'FINANCE',
    'SECURITY',
    'BUSINESS_OWNER',
    'ADMIN'
);

CREATE TABLE "NorthStar".users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(254) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    role "NorthStar".user_role NOT NULL,
    department VARCHAR(80),
    password_hash VARCHAR NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

COMMIT;
