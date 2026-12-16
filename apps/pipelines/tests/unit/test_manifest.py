import hashlib
from datetime import date
from importlib.resources import files
from pathlib import Path

import mercury
import pytest
from mercury.sources.manifest import (
    ManifestError,
    load_manifest,
    parse_manifest,
)


def test_loads_both_ibge_manifests():
    localities = load_manifest("ibge_localities")
    mesh = load_manifest("ibge_municipal_mesh")
    assert localities.source == "ibge_localities"
    assert mesh.source == "ibge_municipal_mesh"


def test_missing_required_key_names_it():
    SHA256 = hashlib.sha256(b"test").hexdigest()
    text = f"""
source = "ibge_localities"
publisher = "IBGE"
vintage = "current"
files = [
    {{ name="file.json", content_type="application/json" }}
]
terms_summary = "Something about the localities API."
terms_checked_on = "2026-12-15"
retrievals = [
    {{ file="file.json", sha256="{SHA256}", size_bytes=1000 }}
]
extra = {{}}
    """
    with pytest.raises(ManifestError) as e:
        parse_manifest(text, "ibge_localities")
    error = str(e.value)
    assert "terms_url" in error
    assert "retrievals.retrieved_on" in error
    assert "files.url" in error


def test_dates_must_be_iso8601_or_date_object():
    SHA256 = hashlib.sha256(b"test").hexdigest()
    DATE = "2026-12-15x"
    text = f"""
source = "ibge_localities"
publisher = "IBGE"
vintage = "current"
files = [
    {{ name="file.json", url="https://data.com/", content_type="application/json" }}
]
terms_url = "https://data.com/"
terms_summary = "Something about the localities API."
terms_checked_on = 2026-12-15
retrievals = [
    {{ retrieved_on="{DATE}", file="file.json", sha256="{SHA256}", size_bytes=1000 }}
]
extra = {{}}
    """
    with pytest.raises(ManifestError) as e:
        parse_manifest(text, "ibge_localities")
    assert "Invalid retrieval date" in str(e.value)


@pytest.mark.parametrize("value", ['"2026-12-15"', "2026-12-15"])
def test_dates_load_from_a_string_or_a_toml_date(value):
    text = f"""
source = "ibge_localities"
publisher = "IBGE"
vintage = "current"
files = []
terms_url = "https://data.com/"
terms_summary = "Something about the localities API."
terms_checked_on = {value}
retrievals = [
    {{ retrieved_on={value}, file="file.json", sha256="{"a" * 64}", size_bytes=1 }}
]
extra = {{}}
    """
    manifest = parse_manifest(text, "ibge_localities")
    assert manifest.terms_checked_on == date(2026, 12, 15)
    assert manifest.retrievals[0].retrieved_on == date(2026, 12, 15)


def test_retrieval_checksum_must_be_hex64():
    text = """
source = "ibge_localities"
publisher = "IBGE"
vintage = "current"
files = [
    { name="file.json", url="https://data.com/", content_type="application/json" }
]
terms_url = "https://data.com/"
terms_summary = "Something about the localities API."
terms_checked_on = "2026-12-15"
retrievals = [
    { retrieved_on="2026-12-15", file="file.json", sha256="abc", size_bytes=1000 }
]
extra = {}
    """
    with pytest.raises(ManifestError) as e:
        parse_manifest(text, "ibge_localities")
    assert "Invalid retrieval checksum" in str(e.value)


def test_source_must_match_file_stem():
    text = """
source = "x"
publisher = "IBGE"
vintage = "current"
files = [
    { name="file.json", url="https://data.com/", content_type="application/json" }
]
terms_url = "https://data.com/"
terms_summary = "Something about the localities API."
terms_checked_on = "2026-12-15"
retrievals = []
extra = {}
    """
    with pytest.raises(ManifestError) as e:
        parse_manifest(text, "ibge_localities")
    assert "Source name mismatch" in str(e.value)


def test_mesh_manifest_declares_crs_encoding_and_operational_areas():
    mesh = load_manifest("ibge_municipal_mesh")
    assert mesh.extra["crs"] == "EPSG:4674"
    assert mesh.extra["encoding"] == "UTF-8"
    assert mesh.extra["operational_areas"] == [4300001, 4300002]


def test_no_url_literal_outside_manifests():
    package = Path(mercury.__file__).parent
    manifests = package / "sources" / "manifests"
    offenders = [
        str(path.relative_to(package))
        for path in package.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and not path.is_relative_to(manifests)
        and b"ibge.gov.br" in path.read_bytes()
    ]
    assert offenders == []


def test_retrieval_can_be_appended_to_a_manifest():
    manifest = files("mercury.sources.manifests") / "ibge_municipal_mesh.toml"
    block = f"""
[[retrievals]]
retrieved_on = "2026-12-15"
file = "BR_Municipios_2025.zip"
sha256 = "{"a" * 64}"
size_bytes = 1
"""
    text = manifest.read_text(encoding="utf-8") + block
    parsed = parse_manifest(text, "ibge_municipal_mesh")
    assert [r.retrieved_on for r in parsed.retrievals] == [date(2026, 12, 15)]
