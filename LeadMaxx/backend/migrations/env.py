from alembic import context

from app.db import SCHEMA, engine
from app.tables import metadata

with engine().connect() as connection:
    context.configure(
        connection=connection,
        include_schemas=True,
        target_metadata=metadata,
        version_table_schema=SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()
