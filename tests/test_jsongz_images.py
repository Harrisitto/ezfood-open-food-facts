"""Foto frontal de los deltas (.json.gz): images.selected.front.<idioma>, solo la del idioma del producto."""
import gzip
import importlib.util
import json
from pathlib import Path

import pytest

CREATE = Path(__file__).resolve().parents[1] / "scripts" / "01_jsongz_to_duckdb" / "db" / "create.py"


def photo(rev, size="400"):
    return {"imgid": 1, "rev": rev, "sizes": {size: {"h": 400, "w": 300}}}


@pytest.mark.parametrize("lang, images, expected", [
    ("fr", {"uploaded": {"1": {}}, "selected": {"front": {"en": photo("7"), "fr": photo("133")}}}, ("front_fr", 133)),
    ("es", {"selected": {"front": {"es": photo(4)}}}, ("front_es", 4)),
    ("es", {"selected": {"front": {"en": photo(7)}}}, None),              # sin foto en el idioma del producto
    ("es", {"selected": {"front": {"es": photo(7, size="100")}}}, None),  # sin miniatura de 400 px
    ("es", {"uploaded": {}, "selected": {}}, None),
    ("es", None, None),
    ("a[b'\"", {"selected": {"front": {}}}, None),                         # idioma raro: no rompe la carga
    ("pt-br", {"selected": {"front": {"pt-br": photo(3)}}}, None),        # la URL no pasaria el CHECK de la tabla
    (None, {"selected": {"front": {"es": photo(2)}}}, None),
])
def test_front(duck, tmp_path, lang, images, expected):
    spec = importlib.util.spec_from_file_location("jsongz_create", CREATE)
    create = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(create)
    delta = tmp_path / "delta.json.gz"
    with gzip.open(delta, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"code": "3596710259137", "product_name": "Zumo", "lang": lang, "images": images,
                            "countries_tags": ["en:spain"]}) + "\n")
    create.create_src(duck, [str(delta)], ["en:spain"])
    front = duck.execute("SELECT front FROM src").fetchone()[0]
    assert (front and (front["key"], front["rev"])) == expected
