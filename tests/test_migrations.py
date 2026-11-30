from alembic import command
from alembic.config import Config


def test_migrations_match_the_models(migrated_db):
    # Fails if someone changed models.py without writing a migration.
    command.check(Config("alembic.ini"))
