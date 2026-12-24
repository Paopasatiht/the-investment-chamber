"""Optional, filing-bounded SEC supplements. Never impute missing GAAP facts."""

import html
import json
import re
from datetime import date
from urllib.parse import urlsplit

from investment_chamber.tools.statements import Input, Metric


def tables(body):
    for block in re.findall(
        r"<table\b.*?</table>", body.decode("utf-8", "replace"), re.IGNORECASE | re.DOTALL
    ):
        rows = []
        for row in re.findall(r"<tr\b.*?</tr>", block, re.IGNORECASE | re.DOTALL):
            text = " ".join(html.unescape(re.sub("<[^>]+>", " ", row)).split())
            if text:
                rows.append(text)
        if len(rows) > 1:
            yield rows


def first(rows, label):
    matches = [
        m
        for row in rows
        if (
            m := re.match(
                label + r"\s+\$?\s*(\(?\s*-?[\d,]+(?:\.\d+)?\s*\)?)(?=\s|$)", row, re.IGNORECASE
            )
        )
    ]
    if len(matches) != 1:
        raise ValueError("ไม่พบตัวเลขรายไตรมาสที่ชัดเจน")
    raw = matches[0][1].strip().replace(",", "")
    return -float(raw[1:-1]) if raw.startswith("(") and raw.endswith(")") else float(raw)


def eps_from_exhibit(body, end, revenue, net):
    # Only accept a current-quarter-first GAAP statement, never annual EPS subtraction.
    label = date.fromisoformat(end).strftime("%B %d, %Y").replace(" 0", " ")
    values = set()
    for rows in tables(body):
        if not rows[0].startswith("Three Months Ended") or not rows[1].startswith(label):
            continue
        if re.search(r"non[ -]?gaap|adjusted", " ".join(rows), re.IGNORECASE):
            continue
        if not any(r.lower().startswith("earnings per share") for r in rows):
            continue
        try:
            sales = first(
                rows[: next(i for i, row in enumerate(rows) if row.startswith("Net income"))],
                r"(?:Total net sales(?: \(1\))?|Net revenue|Total revenue|Revenue)",
            )
            if sales != revenue or first(rows, "Net income") != net:
                continue
            values.add(first([r for r in rows if r.startswith("Diluted $")], "Diluted"))
        except (ValueError, StopIteration):
            continue
    if len(values) != 1:
        raise ValueError("งวดหรือ EPS ไม่ชัดเจน")
    return values.pop()


def ibm_proxy(body, rev, gp):
    """A comparison estimate, outside the model's facts dictionary."""
    end = date.fromisoformat(rev["end"])
    header = end.strftime("Three Months Ended %B %d,").replace(" 0", " ")
    for rows in tables(body):
        if not rows[0].startswith(header) or not rows[1].startswith(
            f"(Dollars in millions except per share amounts) {end.year} "
        ):
            continue
        if first(rows, "Total revenue") != rev["value"] or first(rows, "Gross profit") != gp:
            continue
        vals = {
            "GrossProfit": gp,
            "SellingGeneralAndAdministrativeExpense": first(
                rows, "Selling, general and administrative"
            ),
            "ResearchAndDevelopmentExpense": first(rows, "Research and development"),
            "ibm:IntellectualPropertyAndCustomDevelopmentIncome": -first(
                rows, "Intellectual property and custom development income"
            ),
        }
        gross, sga, rd, ip = vals.values()
        proxy = gross - sga - rd + ip
        check = (
            proxy - first(rows, "Interest expense") - first(rows, r"Other \(income\) and expense")
        )
        if abs(check - first(rows, "Income from continuing operations before income taxes")) <= 1:
            return proxy, vals
    raise ValueError("คำนวณค่าประมาณไม่ได้")


def attach(data, cik, get):
    facts = data["facts"]
    rev = facts["revenue"]
    eps = data["key"].endswith("-Q4") and "eps_gaap" not in facts and "net_income_gaap" in facts
    proxy = (
        cik == 51143
        and "operating_income" not in facts
        and "gross_profit" in facts
        and rev["inputs"][0]["form"] == "10-Q"
    )
    if not (eps or proxy):
        return
    try:
        meta = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
        if int(meta["cik"]) != cik:
            raise ValueError("CIK")
        recent = meta["filings"]["recent"]
        for i, ac in enumerate(recent["accessionNumber"]):
            filed = recent["filingDate"][i]
            if not rev["end"] <= filed <= rev["filed"] or not re.fullmatch(
                r"\d{10}-\d{2}-\d{6}", ac
            ):
                continue
            prefix = f"https://www.sec.gov/Archives/edgar/data/{cik}/{ac.replace('-', '')}/"
            if eps:
                if recent["form"][i] != "8-K" or "2.02" not in recent["items"][i].split(","):
                    continue
                index = get(prefix + ac + "-index.html").decode("utf-8", "replace")
                paths = [
                    p
                    for row in re.findall(r"<tr\b.*?</tr>", index, re.IGNORECASE | re.DOTALL)
                    if re.search(r">\s*EX-99\.0?1\s*<", row, re.IGNORECASE)
                    for p in re.findall(r'href="([^"]+)"', row)
                    if re.fullmatch(
                        re.escape(urlsplit(prefix).path) + r"[\w.-]+\.html?", p, re.IGNORECASE
                    )
                ]
                if len(paths) != 1:
                    continue
                url = "https://www.sec.gov" + paths[0]
                value = eps_from_exhibit(
                    get(url), rev["end"], rev["value"], facts["net_income_gaap"]["value"]
                )
                method = "8-K Exhibit 99.1 · GAAP diluted EPS · three months ended"
                inputs = {"EarningsPerShareDiluted": value}
                unit = "USD/shares"
            else:
                doc = recent["primaryDocument"][i]
                if (
                    ac != rev["accession"]
                    or recent["form"][i] != "10-Q"
                    or not re.fullmatch(r"[\w.-]+\.html?", doc)
                ):
                    continue
                url = prefix + doc
                value, inputs = ibm_proxy(get(url), rev, facts["gross_profit"]["value"])
                method = "ค่าประมาณ · กำไรขั้นต้น − SG&A − R&D + รายได้ทรัพย์สินทางปัญญาและงานพัฒนาเฉพาะลูกค้า"
                unit = "USD millions"
            base = {
                "ref": url,
                "filed": filed,
                "accession": ac,
                "start": rev["start"],
                "end": rev["end"],
                "unit": unit,
            }
            evidence = [
                Input(
                    **{**base, "unit": "USD/shares" if eps else "USD"},
                    form=recent["form"][i],
                    tag=k,
                    value=n if eps else n * 1e6,
                )
                for k, n in inputs.items()
            ]
            metric = Metric(
                **base,
                period=data["key"],
                published=filed,
                method=method,
                value=value,
                inputs=evidence,
            ).model_dump(mode="json")
            if eps:
                facts["eps_gaap"] = metric
            else:
                data["estimates"] = {"operating_income": metric}
            data["additional"].append(url)
            return
    except (ValueError, KeyError, IndexError, OSError, TypeError):
        pass
    data["supplement_notice"] = (
        "ยังยืนยัน EPS ไตรมาส 4 จาก 8-K ไม่ได้" if eps else "ยังคำนวณกำไรดำเนินงานโดยประมาณไม่ได้"
    )
