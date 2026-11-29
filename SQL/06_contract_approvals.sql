BEGIN;

CREATE TYPE "NorthStar".approval_status AS ENUM (
    'PENDING',
    'IN_REVIEW',
    'DONE',
    'RETURNED'
);

CREATE TABLE "NorthStar".contract_approvals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_id UUID NOT NULL REFERENCES "NorthStar".contracts(id),
    approver_user_id UUID NOT NULL REFERENCES "NorthStar".users(id),
    approver_role VARCHAR(30) NOT NULL,
    sequence INTEGER NOT NULL,
    status "NorthStar".approval_status NOT NULL DEFAULT 'PENDING',
    due_date DATE,
    CONSTRAINT uq_contract_approvals_contract_user
        UNIQUE (contract_id, approver_user_id),
    CONSTRAINT ck_contract_approvals_sequence CHECK (sequence > 0)
);

CREATE INDEX ix_contract_approvals_user_status
    ON "NorthStar".contract_approvals (approver_user_id, status);

COMMIT;
