"""Visual reference for the Q2 classroom. Keep all interaction local to the tab."""

from decimal import Decimal
from pathlib import Path

import streamlit as st

from investment_chamber.tools.packet import read

HERE = Path(__file__).parent
guide = st.components.v2.component(
    "chamber_guide",
    html='<section class="guide" lang="th"></section>',
    css=(HERE / "guide.css").read_text(),
    js=(HERE / "guide.js").read_text(),
)


def guide_data():
    filing = read("Q2")
    f = {
        k: Decimal(str(v["value"]))
        for k, v in filing["facts"].items()
        if isinstance(v["value"], (float, int))
    }
    estimate = f["adjusted_eps_estimate"]

    def compare(key):
        value = f[key]
        diff = value - estimate
        return {
            "eps": f"{value:.2f}",
            "cents": int(diff * 100),
            "pct": f"{100 * diff / estimate:.2f}",
        }

    return {
        "base": f"{estimate:.2f}",
        "reported": compare("eps_non_gaap"),
        "adjusted": compare("eps_non_gaap_ex_H20_after_tax"),
        "gaap": f"{f['eps_gaap']:.2f}",
        "release": str(f["H20_reserve_release"]),
        "dc": f"{f['data_center_revenue_rounded']:,}",
        "growth": str(f["data_center_growth_yoy_pct"]),
        "share": f"{100 * f['data_center_revenue_rounded'] / f['revenue']:.1f}",
        "revenue": f"{f['revenue']:,}",
        "margin": str(f["gross_margin_non_gaap_pct"]),
        "margin_ex": str(f["gross_margin_non_gaap_ex_H20_pct"]),
        "profit": f"{f['net_income_gaap']:,}",
        "cash": f"{f['cash_from_operations']:,}",
        "ratio": f"{100 * f['cash_from_operations'] / f['net_income_gaap']:.2f}",
        "fcf": f"{f['free_cash_flow']:,}",
    }


def show_guide():
    guide(data=guide_data(), key="guide_q2", width="stretch", height="content")
    sources = read("Q2")["sources"]
    st.caption(
        f"ที่มา · [งบ NVIDIA หน้า 1, 6–8]({sources['NV']})  ·  [ประมาณการก่อนประกาศงบจาก StockStory]({sources['preview']})  ·  ตัวเงินเป็นดอลลาร์สหรัฐ"
    )
