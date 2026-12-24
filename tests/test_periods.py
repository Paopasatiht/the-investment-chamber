import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from investment_chamber.workflows import periods as p


@pytest.mark.parametrize(
    ("text", "key", "total"),
    [
        ("NVDA Q4 FY25 รายได้", "NVDA-FY2025-Q4", 39331),
        ("NVIDIA ไตรมาสที่ ๑ ปี ๒๐๒๖ EPS", "NVDA-FY2026-Q1", 44062),
        ("เอ็นวีเดีย Q2/2026 สรุปงบ", "NVDA-FY2026-Q2", 46743),
        ("NVDA FY2026 Q3 margin", "NVDA-FY2026-Q3", 57006),
    ],
)
def test_period(text, key, total):
    b = p.resolve(text)
    assert b.key == key
    assert p.load(key)["revenue"]["value"] == total


@pytest.mark.parametrize(
    "text",
    [
        "NVDA Q1 รายได้",
        "NVDA Q2 Q3 FY26 EPS",
        "AMD Q2 FY26 EPS",
        "NVDA Q4 FY2026 สรุปงบ",
        "NVDA Q5 FY26 EPS",
        "NVDA Q2 FY25 FY26 EPS",
    ],
)
def test_no_fallback(text):
    with pytest.raises(ValueError):
        p.resolve(text)


def test_next_year():
    assert p.next_key("NVDA-FY2025-Q4") == "NVDA-FY2026-Q1"
    assert p.resolve("คาดรายได้ NVDA Q1 FY26").key == "NVDA-FY2025-Q4"


def test_target_not_read(tmp_path, monkeypatch):
    index = p.catalog()
    (tmp_path / "periods.json").write_text(json.dumps(index))
    filename = index["NVDA-FY2026-Q2"]["file"]
    (tmp_path / filename).write_bytes((p.ROOT / filename).read_bytes())
    monkeypatch.setattr(p, "ROOT", tmp_path)
    b = p.resolve("forecast NVDA Q3 FY26")
    assert b.topics == ["forecast"]
    session = p.Session(b, "offline", None)
    assert session.facts["revenue"]["value"] == 46743
    assert "review_evidence" not in session.facts


def test_default_room(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.button(key="period_example_0").click().run()
    assert not app.exception and any("NVDA-FY2026-Q1" in x.value for x in app.markdown)
    app.text_input(key="period_query").set_value("NVDA Q1 EPS").run()
    assert not any("ยืนยันงวด" in x.label for x in app.button)


def test_explicit_pair():
    assert p.resolve("ใช้ NVDA Q4 FY2025 คาด Q1 FY2026").key == "NVDA-FY2025-Q4"
    assert p.resolve("NVDA Q2 คาด Q3 FY2026").key == "NVDA-FY2026-Q2"
    with pytest.raises(ValueError):
        p.resolve("NVDA Q1 คาด Q3 FY2026")
