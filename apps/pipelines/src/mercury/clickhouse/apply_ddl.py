import os
from pathlib import Path

from mercury.settings import load_settings
from sqlalchemy import Engine, create_engine
from sqlalchemy.sql import text


def apply_ddl(engine: Engine, directory: Path) -> list[str]:
    files = sorted(directory.glob("*.sql"))
    applied = []
    with engine.connect() as conn:
        for file in files:
            with open(file) as f:
                sql = f.read()
                conn.execute(text(sql))
                applied.append(file.name)
    return applied


if __name__ == "__main__":
    ch = load_settings(os.environ).clickhouse
    engine = create_engine(ch.sqlalchemy_url)
    applied = apply_ddl(engine, Path(__file__).parent / "ddl")
    for file in applied:
        print(file)
