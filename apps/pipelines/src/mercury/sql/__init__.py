from functools import cache
from importlib.resources import files


@cache
def load_sql(filename: str) -> str:
    if not filename.endswith(".sql"):
        filename = f"{filename}.sql"
    return files(__package__).joinpath(filename).read_text(encoding="utf-8")
