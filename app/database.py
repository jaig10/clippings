import sqlite3
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import sessionmaker


class Database:
    def __init__(self, path: Path):
        self.path = path
        url = URL.create("sqlite", database=str(path))
        self.read_engine = self._engine(url, "BEGIN")
        self.write_engine = self._engine(url, "BEGIN IMMEDIATE")
        self.read = sessionmaker(self.read_engine)
        self.write = sessionmaker(self.write_engine)

    @staticmethod
    def _engine(url: URL, begin: str):
        engine = create_engine(url, connect_args={"timeout": 5, "check_same_thread": False})

        @event.listens_for(engine, "connect")
        def configure(connection, _record):
            connection.isolation_level = None
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")

        @event.listens_for(engine, "begin")
        def begin_transaction(connection):
            connection.exec_driver_sql(begin)

        return engine

    def migrate(self):
        connection = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        try:
            mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if mode != "wal":
                raise RuntimeError("SQLite could not enable WAL.")
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA foreign_keys=OFF")
            migrations = sorted(Path(__file__).with_name("migrations").glob("[0-9]*.sql"))
            versions = [int(path.name.split("_", 1)[0]) for path in migrations]
            if not migrations or versions != list(range(1, len(migrations) + 1)):
                raise RuntimeError("SQLite migrations must be consecutively numbered.")
            current = connection.execute("PRAGMA user_version").fetchone()[0]
            if current > versions[-1]:
                raise RuntimeError("SQLite database schema is newer than this application.")
            for version, path in zip(versions, migrations):
                if version <= current:
                    continue
                connection.execute("BEGIN IMMEDIATE")
                try:
                    statement = ""
                    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
                        statement += line
                        if sqlite3.complete_statement(statement):
                            if statement.strip().upper() != "PRAGMA FOREIGN_KEYS=OFF;":
                                connection.execute(statement)
                            statement = ""
                    if statement.strip():
                        raise RuntimeError(f"Incomplete SQL migration {path.name}.")
                    fk_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
                    if fk_errors:
                        raise RuntimeError(f"Foreign key check failed after migration {path.name}.")
                    connection.execute(f"PRAGMA user_version={version:d}")
                    connection.execute("COMMIT")
                except Exception:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        finally:
            connection.close()

    def close(self):
        self.read_engine.dispose()
        self.write_engine.dispose()
