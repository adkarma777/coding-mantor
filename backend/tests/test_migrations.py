"""Schema owned by Alembic: models and migrations must not drift."""
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND = Path(__file__).resolve().parent.parent


def test_no_model_migration_drift():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.check(cfg)  # raises if autogenerate would emit operations
