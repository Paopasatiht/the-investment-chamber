"""Discover quarterly filings before asking a question. Raw history never goes to an agent."""

import re
from copy import deepcopy

from investment_chamber.tools import filings, statements
from investment_chamber.workflows import periods, rolling


def ticker(name, contact=""):
    normalized = name.strip().upper()
    if not normalized:
        raise ValueError("กรอกชื่อบริษัทหรือ ticker เช่น NVDA")
    try:
        key = periods.symbol_for(normalized)
    except ValueError:
        if not contact:
            raise
        key = filings.resolve_name(normalized, contact)
    if not re.fullmatch(r"[A-Z][A-Z.\-]{0,11}", key):
        raise ValueError("ระบุชื่อบริษัทหรือ ticker เพียงหนึ่งตัว")
    return key


def extract(symbol, raw, cik, as_of=None):
    instant = statements.cutoff(as_of)
    if int(raw["cik"]) != cik:
        raise ValueError("CIK ไม่ตรงกับหุ้นที่เลือก")
    candidates = set()
    tags = raw["facts"].get("us-gaap", {})
    for tag in statements.REVENUE:
        for row in tags.get(tag, {}).get("units", {}).get("USD", []):
            fp = row.get("fp")
            if fp not in ("Q1", "Q2", "Q3", "FY") or row.get("form") != (
                "10-K" if fp == "FY" else "10-Q"
            ):
                continue
            if (
                not re.fullmatch(r"20\d\d", str(row.get("fy")))
                or not row.get("filed")
                or statements.available(row["filed"]) > instant
            ):
                continue
            candidates.add((int(row["fy"]), 4 if fp == "FY" else int(fp[1])))
    result = {}
    for year, q in sorted(candidates, reverse=True):
        key = f"{symbol}-FY{year}-Q{q}"
        try:
            packet = filings.sec(key, raw, cik, as_of=instant)
            packet["provider"] = "SEC"
            result[key] = rolling.prepare(packet, as_of=instant)
        except ValueError:
            continue
        if len(result) == 12:
            break
    if not result:
        raise ValueError("ยังไม่มีงบที่ตรวจรายได้รายไตรมาสได้ ณ วันที่เลือก")
    return result


def fetch(symbol, contact, as_of=None):
    _, cik = filings.issuer(symbol, contact)
    raw = filings.company_facts(cik, contact)
    return extract(symbol, raw, cik, as_of)


def store(packets):
    for key, packet in packets.items():
        filings.store(filings.CACHE / "shelf" / (key + ".json"), packet)


def cached(symbol, as_of=None):
    instant = statements.cutoff(as_of)
    rows = {}
    for path in sorted((filings.CACHE / "shelf").glob(f"{symbol}-FY*-Q*.json"), reverse=True):
        try:
            if filings.split(path.stem)[0] != symbol:
                continue
            packet = filings.cached(path, path.stem)
            statements.validate(packet, instant)
        except (ValueError, OSError, KeyError, TypeError):
            continue
        rows[path.stem] = packet
        if len(rows) == 12:
            break
    return rows


def selected(packet, contact):
    # Pull additional exhibits only for the selected quarter, when applicable.
    source = deepcopy(packet)
    symbol, _, q = filings.split(source["key"])
    if contact and (q == 4 or symbol == "IBM"):
        from investment_chamber.tools.supplements import attach

        _, cik = filings.issuer(symbol, contact)
        attach(source, cik, lambda url: filings.download(url, contact))
    return statements.validate(source)
