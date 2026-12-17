import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from tomllib import loads
from typing import Any

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SourceFile:
    name: str  # file name as received, e.g. "BR_Municipios_2025.zip"
    url: str
    content_type: str  # expected Content-Type, e.g. "application/zip"


@dataclass(frozen=True)
class Retrieval:
    retrieved_on: date
    file: str
    sha256: str  # 64 lowercase hex characters
    size_bytes: int


@dataclass(frozen=True)
class SourceManifest:
    source: str  # "ibge_localities" | "ibge_municipal_mesh"; equals the file stem
    publisher: str
    vintage: str  # "current" for the list, "2025" for the mesh
    files: tuple[SourceFile, ...]
    terms_url: str
    terms_summary: str
    terms_checked_on: date
    retrievals: tuple[Retrieval, ...]
    extra: Mapping[str, Any]  # source-specific keys: crs, encoding, operational_areas


class ManifestError(Exception):
    pass


def load_manifest(source: str) -> SourceManifest:
    path = files("mercury.sources.manifests").joinpath(f"{source}.toml")
    return parse_manifest(path.read_text(encoding="utf-8"), source)


def _parse_date(value: object, label: str) -> date:
    """Accept a TOML date or an ISO 8601 string."""
    if type(value) is date:  # a TOML datetime is a subclass of date: reject it
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ManifestError(f"Invalid {label} date")


def validate_manifest(text: str, source: str) -> dict[str, Any]:
    data = loads(text)
    missing_keys: list[str] = []
    for key in SourceManifest.__dataclass_fields__.keys():
        if key not in data and key != "retrievals":
            missing_keys.append(key)

    retrieval_keys = Retrieval.__dataclass_fields__.keys()
    if not data.get("retrievals"):
        data["retrievals"] = []
    for r in data["retrievals"]:
        for key in retrieval_keys:
            if key not in r:
                missing_keys.append(f"retrievals.{key}")
        if r.get("sha256") and not SHA256_RE.fullmatch(r["sha256"]):
            raise ManifestError("Invalid retrieval checksum")
        if "retrieved_on" in r:
            r["retrieved_on"] = _parse_date(r["retrieved_on"], "retrieval")

    file_keys = SourceFile.__dataclass_fields__.keys()
    for file in data.get("files", []):
        for key in file_keys:
            if key not in file:
                missing_keys.append(f"files.{key}")

    if missing_keys:
        raise ManifestError(f"Missing required keys: {', '.join(sorted(missing_keys))}")

    if source != data["source"]:
        raise ManifestError(f"Source name mismatch: {source} != {data['source']}")

    data["terms_checked_on"] = _parse_date(data["terms_checked_on"], "terms_checked_on")

    return data


def parse_manifest(text: str, source: str) -> SourceManifest:
    data = validate_manifest(text, source)

    return SourceManifest(
        source=source,
        publisher=data["publisher"],
        vintage=data["vintage"],
        files=tuple(
            SourceFile(
                name=file["name"],
                url=file["url"],
                content_type=file["content_type"],
            )
            for file in data["files"]
        ),
        terms_url=data["terms_url"],
        terms_summary=data["terms_summary"],
        terms_checked_on=data["terms_checked_on"],
        retrievals=tuple(
            Retrieval(
                retrieved_on=retrieval["retrieved_on"],
                file=retrieval["file"],
                sha256=retrieval["sha256"],
                size_bytes=retrieval["size_bytes"],
            )
            for retrieval in data["retrievals"]
        ),
        extra=data["extra"],
    )
