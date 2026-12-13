"""Storage facade. The rest of the app only imports `db`; which backend answers
is chosen in config.py: "sqlite" (default), "postgres" (when DATABASE_URL is set)
or "bigquery" (BODYSYNC_DB=bigquery)."""
from bodysync import config

if config.DB_BACKEND == "drive":
    from bodysync.storage.db_drive import *  # noqa: F401,F403
elif config.DB_BACKEND == "postgres":
    from bodysync.storage.db_postgres import *  # noqa: F401,F403
elif config.DB_BACKEND == "bigquery":
    from bodysync.storage.db_bigquery import *  # noqa: F401,F403
else:
    from bodysync.storage.db_sqlite import *  # noqa: F401,F403
