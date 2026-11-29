from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from backend.app.config import require_database_url, settings
from backend.app.models.contract import Contract
from backend.app.models.approval import ContractApproval
from backend.app.models.audit_event import AuditEvent
from backend.app.models.supplier import Supplier
from backend.app.models.user import User
from backend.app.models.version import ContractVersion

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = User.metadata


def include_name(
    name: str | None,
    type_: str,
    _parent_names: dict[str, str],
) -> bool:
    if type_ == "schema":
        return name == settings.database_schema
    return True


def include_object(
    obj: object,
    _name: str,
    type_: str,
    reflected: bool,
    compare_to: object | None,
) -> bool:
    if (
        type_ == "table"
        and reflected
        and compare_to is None
        and getattr(obj, "schema", None) == settings.database_schema
    ):
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=require_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        version_table_schema=settings.database_schema,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        require_database_url(),
        connect_args=settings.database_connect_args,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            include_object=include_object,
            version_table_schema=settings.database_schema,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
