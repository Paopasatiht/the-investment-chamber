import json

import pytest

from investment_chamber.room.audit_view import flags
from investment_chamber.tools import packet
from investment_chamber.workflows import review


@pytest.mark.parametrize("change", ["number", "future", "ref", "date", "unit", "missing"])
def test_packet_changes_blocked_before_use(tmp_path, monkeypatch, change):
    q = packet.read("Q2")
    if change == "number":
        q["facts"]["revenue"]["value"] += 1
    elif change == "ref":
        q["facts"]["revenue"]["ref"] = "https://example.invalid/fake"
    elif change == "future":
        q["facts"]["next_quarter_actual"] = {"value": 123456}
    elif change == "unit":
        q["units"] = "THB"
    elif change == "missing":
        del q["facts"]["revenue"]
    else:
        q["as_of_us_after_release"] = "2025-12-31"
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "Q2.json").write_text(json.dumps(q))
    monkeypatch.setattr(packet, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="Changed case packet"):
        packet.packet("Q2", "risk")


def test_q2_works_without_future_file(tmp_path, monkeypatch):
    data = packet.read("Q2")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "Q2.json").write_text(json.dumps(data))
    monkeypatch.setattr(packet, "ROOT", tmp_path)
    assert packet.packet("Q2", "risk")["facts"] == data["facts"]


def test_late_news_isolated():
    assert review.results("2025-11-19")["H20_china_sales"] == (None, {})
    assert review.results("2025-11-20")["H20_china_sales"][0] == 50
    assert "review_evidence" not in packet.packet("Q3", "risk")
    with pytest.raises(ValueError):
        review.results("2025-11-18")


def test_free_text_never_verified():
    assert "เหตุและผล" in flags({"lesson_th": "ยอดขายเพิ่มเพราะคู่แข่งหยุดขาย"})[0]
    assert "ตรวจถ้อยคำ" in flags({"decision": "hold_other_flat", "change_th": "ขยายช่วงรายได้"})[0]
    assert "ยังไม่ได้ยืนยัน" in flags({"lesson_th": "คู่แข่งหยุดขาย"})[0]
