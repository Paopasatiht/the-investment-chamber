"""Build one agent's input. Do not grant agents filesystem or web access."""

import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(q):
    if q not in ("Q2", "Q3"):
        raise ValueError(q)
    return json.loads((ROOT / "data" / f"{q}.json").read_text())


def packet(q, role, lesson=""):
    if q == "Q2" and lesson:
        raise ValueError("Start Q2 without prior feedback")
    data = read(q)
    fields = {
        "manager": ["adjusted_eps_estimate", "eps_non_gaap", "revenue"],
        "macro": [
            "industry_context",
            "data_center_revenue_rounded",
            "data_center_growth_yoy_pct",
            "revenue",
            "revenue_prior_year",
        ],
        "equity": [
            "adjusted_eps_estimate",
            "eps_non_gaap",
            "eps_gaap",
            "operating_income_gaap",
            "net_income_gaap",
            "net_income_non_gaap",
            "revenue",
            "revenue_prior_year",
            "gross_margin_non_gaap_pct",
            "data_center_revenue_rounded",
            "cash_from_operations",
            "free_cash_flow",
        ],
        "quant": [
            "adjusted_eps_estimate",
            "eps_non_gaap",
            "eps_gaap",
            "revenue",
            "revenue_prior_year",
            "net_income_gaap",
            "cash_from_operations",
            "gross_margin_non_gaap_pct",
        ],
        "risk": list(data["facts"]),
    }
    data["facts"] = {k: data["facts"][k] for k in fields[role]}
    data.update(role=role, previous_review_question=lesson)
    return data


def calculate(q):
    raw = read(q)["facts"]

    def val(k):
        return Decimal(str(raw[k]["value"]))

    e = val("adjusted_eps_estimate")
    delta = val("eps_non_gaap") - e
    return {
        "eps_beat_usd": float(delta),
        "eps_surprise_pct": float(round(100 * delta / e, 2)),
        "revenue_yoy_pct": float(round(100 * (val("revenue") / val("revenue_prior_year") - 1), 2)),
    }


if __name__ == "__main__":
    import sys

    q, role = sys.argv[1:]
    payload = packet(q, role)
    if role == "quant":
        payload["computed"] = calculate(q)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
