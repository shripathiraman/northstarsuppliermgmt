"""CC-10 - Row-Level Security (RLS) on northstar.document_chunks (K9).

Revision ID: 0017_document_chunks_rls
Revises: 0016_document_chunks_and_rag
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017_document_chunks_rls"
down_revision: str | Sequence[str] | None = "0016_document_chunks_and_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.can_read_contract(
        p_contract_id uuid,
        p_user_id uuid,
        p_user_role {SCHEMA}.user_role,
        p_visibility_mode text
    ) RETURNS boolean
    LANGUAGE sql
    STABLE
    SECURITY DEFINER
    SET search_path = {SCHEMA}, pg_catalog
    AS $$
        SELECT EXISTS (
            SELECT 1
            FROM {SCHEMA}.contracts c
            WHERE c.id = p_contract_id
              AND (
                  p_user_role = 'ADMIN'::{SCHEMA}.user_role
                  OR c.owner_user_id = p_user_id
                  OR c.next_action_owner_id = p_user_id
                  OR c.created_by_user_id = p_user_id
                  OR EXISTS (
                      SELECT 1
                      FROM {SCHEMA}.review_cycles rc
                      JOIN {SCHEMA}.review_steps rs ON rs.cycle_id = rc.id
                      WHERE rc.contract_id = c.id
                        AND rs.reviewer_user_id = p_user_id
                  )
                  OR (
                      NOT c.confidential
                      AND (
                          p_visibility_mode = 'ALL'
                          OR p_user_role = 'PROCUREMENT'::{SCHEMA}.user_role
                      )
                  )
              )
        );
    $$;
    """)

    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.can_read_document_chunk(
        p_source_kind {SCHEMA}.document_source_kind,
        p_contract_version_id uuid,
        p_document_version_id uuid
    ) RETURNS boolean
    LANGUAGE plpgsql
    STABLE
    SECURITY DEFINER
    SET search_path = {SCHEMA}, pg_catalog
    AS $$
    DECLARE
        v_raw_uid text := NULLIF(current_setting('app.user_id', true), '');
        v_user_id uuid;
        v_role {SCHEMA}.user_role;
        v_mode text := COALESCE(NULLIF(current_setting('app.visibility_mode', true), ''), 'SCOPED');
    BEGIN
        IF v_raw_uid IS NULL THEN
            RETURN false;
        END IF;

        BEGIN
            v_user_id := v_raw_uid::uuid;
        EXCEPTION WHEN invalid_text_representation THEN
            RETURN false;
        END;

        SELECT u.role INTO v_role
        FROM {SCHEMA}.users u
        WHERE u.id = v_user_id;

        IF v_role IS NULL THEN
            RETURN false;
        END IF;

        IF p_source_kind = 'CONTRACT_VERSION'::{SCHEMA}.document_source_kind THEN
            RETURN EXISTS (
                SELECT 1
                FROM {SCHEMA}.contract_versions cv
                WHERE cv.id = p_contract_version_id
                  AND {SCHEMA}.can_read_contract(cv.contract_id, v_user_id, v_role, v_mode)
            );
        ELSIF p_source_kind = 'DOCUMENT_VERSION'::{SCHEMA}.document_source_kind THEN
            RETURN EXISTS (
                SELECT 1
                FROM {SCHEMA}.document_versions dv
                JOIN {SCHEMA}.documents d ON d.id = dv.document_id
                WHERE dv.id = p_document_version_id
                  AND (
                      d.owner_type = 'LIBRARY'::{SCHEMA}.document_owner_type
                      OR (
                          d.owner_type = 'SUPPLIER'::{SCHEMA}.document_owner_type
                          AND (
                              v_role IN (
                                  'PROCUREMENT'::{SCHEMA}.user_role,
                                  'FINANCE'::{SCHEMA}.user_role,
                                  'ADMIN'::{SCHEMA}.user_role
                              )
                              OR d.doc_type <> 'FINANCIAL_STATEMENT'::{SCHEMA}.document_type
                          )
                      )
                      OR (
                          d.owner_type = 'CONTRACT'::{SCHEMA}.document_owner_type
                          AND {SCHEMA}.can_read_contract(d.contract_id, v_user_id, v_role, v_mode)
                      )
                  )
            );
        END IF;

        RETURN false;
    END;
    $$;
    """)

    op.execute(f"REVOKE ALL ON FUNCTION {SCHEMA}.can_read_contract(uuid, uuid, {SCHEMA}.user_role, text) FROM PUBLIC")
    op.execute(
        f"REVOKE ALL ON FUNCTION {SCHEMA}.can_read_document_chunk({SCHEMA}.document_source_kind, uuid, uuid) FROM PUBLIC"
    )
    op.execute(
        f"GRANT EXECUTE ON FUNCTION {SCHEMA}.can_read_document_chunk({SCHEMA}.document_source_kind, uuid, uuid) TO northstar_app"
    )

    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.delete_version_chunks(
        p_source_kind {SCHEMA}.document_source_kind,
        p_version_id uuid,
        p_strategy text
    ) RETURNS void
    LANGUAGE plpgsql
    SECURITY DEFINER
    SET search_path = {SCHEMA}, pg_catalog
    AS $$
    BEGIN
        IF p_source_kind = 'CONTRACT_VERSION'::{SCHEMA}.document_source_kind THEN
            DELETE FROM {SCHEMA}.document_chunks
            WHERE source_kind = p_source_kind
              AND contract_version_id = p_version_id
              AND chunk_strategy = p_strategy;
        ELSE
            DELETE FROM {SCHEMA}.document_chunks
            WHERE source_kind = p_source_kind
              AND document_version_id = p_version_id
              AND chunk_strategy = p_strategy;
        END IF;
    END;
    $$;
    """)
    op.execute(
        f"REVOKE ALL ON FUNCTION {SCHEMA}.delete_version_chunks({SCHEMA}.document_source_kind, uuid, text) FROM PUBLIC"
    )
    op.execute(
        f"GRANT EXECUTE ON FUNCTION {SCHEMA}.delete_version_chunks({SCHEMA}.document_source_kind, uuid, text) TO northstar_app"
    )

    op.execute(f"ALTER TABLE {SCHEMA}.document_chunks ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {SCHEMA}.document_chunks FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY document_chunks_select_policy ON {SCHEMA}.document_chunks "
        f"FOR SELECT USING ({SCHEMA}.can_read_document_chunk(source_kind, contract_version_id, document_version_id))"
    )
    op.execute(
        f"CREATE POLICY document_chunks_insert_policy ON {SCHEMA}.document_chunks "
        "FOR INSERT WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY document_chunks_delete_policy ON {SCHEMA}.document_chunks "
        "FOR DELETE USING (true)"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS document_chunks_delete_policy ON {SCHEMA}.document_chunks")
    op.execute(f"DROP POLICY IF EXISTS document_chunks_insert_policy ON {SCHEMA}.document_chunks")
    op.execute(f"DROP POLICY IF EXISTS document_chunks_select_policy ON {SCHEMA}.document_chunks")
    op.execute(f"ALTER TABLE {SCHEMA}.document_chunks NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {SCHEMA}.document_chunks DISABLE ROW LEVEL SECURITY")
    op.execute(
        f"DROP FUNCTION IF EXISTS {SCHEMA}.delete_version_chunks({SCHEMA}.document_source_kind, uuid, text)"
    )
    op.execute(
        f"DROP FUNCTION IF EXISTS {SCHEMA}.can_read_document_chunk({SCHEMA}.document_source_kind, uuid, uuid)"
    )
    op.execute(
        f"DROP FUNCTION IF EXISTS {SCHEMA}.can_read_contract(uuid, uuid, {SCHEMA}.user_role, text)"
    )
