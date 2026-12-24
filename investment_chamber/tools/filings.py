"""Official filing adapters. Only extracted quarterly values cross into the meeting."""

import hashlib
import io
import json
import re
import time
from datetime import date, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CACHE = Path("runs/filings")
KNOWN = {
    "AAPL": ("Apple", 320193),
    "NVDA": ("NVIDIA", 1045810),
    "MSFT": ("Microsoft", 789019),
    "IBM": ("IBM", 51143),
    "AMD": ("Advanced Micro Devices", 2488),
    "TSLA": ("Tesla", 1318605),
    "GOOGL": ("Alphabet", 1652044),
    "GOOG": ("Alphabet", 1652044),
    "AMZN": ("Amazon", 1018724),
    "META": ("Meta Platforms", 1326801),
}
REV = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)


def download(url, contact=""):
    agent = "The Investment Chamber/1.0"
    if "sec.gov/" in url:
        if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", contact, re.ASCII):
            raise ValueError("กรอกอีเมลติดต่อสำหรับ SEC ในช่องด้านบน หรือใช้ไฟล์ Company Facts จาก SEC")
        agent += " " + contact
        time.sleep(0.25)
    try:
        with urlopen(Request(url, headers={"User-Agent": agent}), timeout=25) as response:
            body = response.read(65000001)
            if len(body) > 65000000:
                raise ValueError("ไฟล์งบใหญ่เกินกำหนด")
            return body
    except HTTPError as exc:
        raise ValueError(f"แหล่งทางการตอบ HTTP {exc.code} ลองใช้ไฟล์จาก SEC หรือเปิดงวดที่เก็บไว้") from exc
    except (TimeoutError, URLError) as exc:
        raise ValueError("ติดต่อแหล่งข้อมูลไม่ได้ โปรดลองใหม่") from exc


def split(key):
    match = re.fullmatch(r"([A-Z][A-Z.\-]{0,11})-FY(20\d\d)-Q([1-4])", key)
    if not match:
        raise ValueError("รหัสงวดไม่ถูกต้อง")
    symbol, year, q = match.groups()
    return symbol, int(year), int(q)


def issuer(symbol, contact):
    if symbol in KNOWN:
        return KNOWN[symbol]
    raw = json.loads(download("https://www.sec.gov/files/company_tickers.json", contact))
    matches = [
        (r["title"], int(r["cik_str"]))
        for r in raw.values()
        if r["ticker"] == symbol.replace(".", "-")
    ]
    if len(matches) != 1:
        raise ValueError("ค้นไม่พบสัญลักษณ์นี้ใน SEC")
    return matches[0]


def package(key, company, release, end, url, vals, method, extra=None):
    if (
        date.fromisoformat(end) > date.fromisoformat(release)
        or date.fromisoformat(release) > date.today()
    ):
        raise ValueError("งดยืนยันงบที่ยังไม่ประกาศหรือวันที่ไม่สอดคล้อง")
    if vals.get("revenue", 0) <= 0:
        raise ValueError("ขาดรายได้รายไตรมาสที่ตรวจสอบได้")
    facts = {k: {"value": v, "ref": url} for k, v in vals.items() if v is not None}
    return {
        "key": key,
        "company": company,
        "released": release,
        "end": end,
        "ref": url,
        "method": method,
        "additional": extra or [],
        "facts": facts,
    }


def sec(key, raw, cik):
    _, year, q = split(key)
    if int(raw["cik"]) != cik:
        raise ValueError("CIK ไม่ตรงกับหุ้นที่เลือก")
    tags = raw["facts"].get("us-gaap", {})

    def rows(tag, y, n):
        unit = "USD/shares" if tag == "EarningsPerShareDiluted" else "USD"
        for row in tags.get(tag, {}).get("units", {}).get(unit, []):
            if (
                str(row.get("fy")) != str(y)
                or row.get("fp") != ("FY" if n == 4 else f"Q{n}")
                or row.get("form") != ("10-K" if n == 4 else "10-Q")
                or not row.get("start")
            ):
                continue
            if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", row["accn"]):
                continue
            days = (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days + 1
            yield row, days

    def link(row):
        a = row["accn"]
        return f"https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace('-', '')}/{a}-index.html"

    def select(tag, y, n, low, high, acc=None):
        items = [
            r for r, d in rows(tag, y, n) if low <= d <= high and (not acc or r["accn"] == acc)
        ]
        if not items:
            return None
        first = min(r["filed"] for r in items)
        items = [r for r in items if r["filed"] == first]
        last = max(r["end"] for r in items)
        items = [r for r in items if r["end"] == last]
        if len({r["val"] for r in items}) != 1:
            raise ValueError("พบหลายค่าของรายการเดียวกันในงบ")
        return items[0]

    def get(tag, y, acc=None):
        row = select(tag, y, q, 75, 105, acc)
        if q == 4 and row:
            annual = select(tag, y, 4, 350, 380, acc)
            if not annual or annual["end"] != row["end"]:
                row = None
        if row and (
            date.fromisoformat(row["filed"]) - date.fromisoformat(row["end"])
        ).days in range(181):
            return row["val"], row, None
        if q == 4 and tag != "EarningsPerShareDiluted":
            annual = select(tag, y, 4, 350, 380, acc)
            nine = select(tag, y, 3, 255, 290)
            if (
                annual
                and nine
                and annual["start"] == nine["start"]
                and nine["filed"] < annual["filed"]
                and 75
                <= (date.fromisoformat(annual["end"]) - date.fromisoformat(nine["end"])).days
                <= 105
                and 0
                <= (date.fromisoformat(annual["filed"]) - date.fromisoformat(annual["end"])).days
                <= 180
            ):
                return annual["val"] - nine["val"], annual, nine
        return None

    for tag in REV:
        res = get(tag, year)
        if res:
            break
    else:
        raise ValueError("ไม่พบรายได้งวดนี้ใน 10-Q หรือ 10-K แบบ US GAAP ที่รองรับ")
    revenue, filing, nine = res
    extra = [link(nine)] if nine else []
    vals = {"revenue": revenue / 1e6}
    prior = get(tag, year - 1)
    if prior and prior[1]["filed"] < filing["filed"] and prior[0] > 0:
        vals["revenue_prior_year"] = prior[0] / 1e6
        extra.extend(link(r) for r in prior[1:] if r)
    for field, t in [
        ("net_income_gaap", "NetIncomeLoss"),
        ("eps_gaap", "EarningsPerShareDiluted"),
        ("gross_margin_gaap_pct", "GrossProfit"),
    ]:
        result = get(t, year, filing["accn"])
        if result and result[1]["end"] == filing["end"]:
            if result[2]:
                extra.append(link(result[2]))
            vals[field] = (
                round(result[0] / revenue * 100, 2)
                if field.endswith("_pct") and revenue
                else result[0]
                if field == "eps_gaap"
                else result[0] / 1e6
            )
    return package(
        key,
        raw["entityName"],
        filing["filed"],
        filing["end"],
        link(filing),
        vals,
        "SEC · " + tag + (" · ปีเต็มลบเก้าเดือน" if nine else " · งวดสามเดือน"),
        list(dict.fromkeys(extra)),
    )


def apple(key):
    from pypdf import PdfReader

    symbol, y, q = split(key)
    if symbol != "AAPL":
        raise ValueError("Invalid issuer")
    word = ["first", "second", "third", "fourth"][q - 1]
    for month in [(1, 2), (5, 4), (8, 7), (10, 11)][q - 1]:
        url = f"https://www.apple.com/newsroom/{y}/{month:02}/apple-reports-{word}-quarter-results/"
        try:
            html = download(url).decode()
        except ValueError as e:
            if "404" in str(e):
                continue
            raise
        pdf = re.search(r'href="(/newsroom/pdfs/[^"]+\.pdf)"', html, re.IGNORECASE)
        pub = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)', html)
        if not pdf or not pub or f"fy{y}-q{q}/" not in pdf[1].lower():
            continue
        link = "https://www.apple.com" + pdf[1]
        text = " ".join(PdfReader(io.BytesIO(download(link))).pages[0].extract_text().split())
        dt = re.search(r"([A-Za-z]+ \d+, 20\d\d)", text)
        if not dt or "Three Months Ended" not in text or "In millions" not in text:
            raise ValueError("ตรวจหัวตาราง Apple ไม่ผ่าน")
        end = datetime.strptime(dt[1], "%B %d, %Y").date()
        if end.year != y - (q == 1) or end.month not in [(12, 1), (3, 4), (6, 7), (9, 10)][q - 1]:
            raise ValueError("งวด Apple ไม่ตรง")

        def numbers(label, text=text):
            m = re.search(
                label + r"\s*(?:\(1\))?\s*\$?\s*([\d,.]+)\s+\$?\s*([\d,.]+)", text, re.IGNORECASE
            )
            if not m:
                raise ValueError("ข้อมูลใน PDF ไม่ครบ")
            return [float(x.replace(",", "")) for x in m.groups()]

        rev, prior = numbers(r"Total net sal\s*es")
        if rev - numbers(r"Total cost of sal\s*es")[0] != numbers("Gross margin")[0]:
            raise ValueError("ยอดรายได้ใน PDF ไม่สอดคล้อง")
        return package(
            key,
            "Apple Inc.",
            pub[1],
            end.isoformat(),
            link + "#page=1",
            {
                "revenue": rev,
                "revenue_prior_year": prior,
                "gross_margin_gaap_pct": round(numbers("Gross margin")[0] * 100 / rev, 2),
                "net_income_gaap": numbers("Net income")[0],
                "eps_gaap": numbers("Diluted")[0],
            },
            "Apple · Consolidated Statements of Operations",
            [url],
        )
    raise ValueError("ไม่พบ PDF Apple งวดที่ขอ")


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def company_facts(cik, contact):
    from requests import RequestException
    from sec_edgar_api import EdgarAPIError, EdgarClient

    if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", contact, re.ASCII):
        raise ValueError("กรอกอีเมลสำหรับ SEC หรือแนบ Company Facts JSON")
    client = EdgarClient(user_agent=f"The Investment Chamber {contact}")
    try:
        return client.get_company_facts(cik=f"{cik:010d}")
    except (EdgarAPIError, RequestException) as exc:
        raise ValueError(
            "SEC ปฏิเสธคำขอ (403) ลองนำเข้าไฟล์ Company Facts"
            if "403" in str(exc)
            else "ยังดึงข้อมูล SEC ไม่สำเร็จ"
        ) from exc


def fetch(key, contact="", upload=None):
    symbol, _, _ = split(key)
    path = CACHE / (key + ".json")
    if path.exists() and upload is None:
        saved = json.loads(path.read_text())
        if saved["data"]["key"] != key or saved["digest"] != fingerprint(saved["data"]):
            raise ValueError("ข้อมูลที่เก็บไว้เปลี่ยนไป")
        return saved["data"]
    data = None
    if symbol == "AAPL" and upload is None:
        try:
            data = apple(key)
        except ValueError:
            if not contact:
                raise
    if data is None:
        _, cik = issuer(symbol, contact)
        raw = json.loads(upload) if upload is not None else company_facts(cik, contact)
        data = sec(key, raw, cik)
        if upload is not None:
            data["method"] += " · นำเข้าโดยผู้ใช้ ยังไม่ตรวจออนไลน์"
    if upload is None:
        CACHE.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump({"data": data, "digest": fingerprint(data)}, f)
    return data


def mcp_lookup(query, contact, form=""):
    import os
    import shutil
    import subprocess

    if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", contact, re.ASCII):
        raise ValueError("กรอกอีเมลติดต่อ SEC ก่อนค้นผ่าน MCP")
    if not query.strip() or form not in ("", "10-K", "10-Q"):
        raise ValueError("กรอกชื่อบริษัทหรือสัญลักษณ์")
    program = os.getenv("TIC_MCP_PYTHON")
    if not program:
        cmd = shutil.which("sec-edgar-mcp")
        program = Path(cmd).with_name("python") if cmd else Path.cwd() / ".venv-edgar/bin/python"
    if not Path(program).is_file():
        raise ValueError("ยังไม่พบ SEC EDGAR MCP โปรดตั้ง TIC_MCP_PYTHON ตาม README")
    try:
        proc = subprocess.run(
            [str(program), str(Path(__file__).with_name("edgar_bridge.py")), query.strip(), form],
            check=True,
            capture_output=True,
            text=True,
            timeout=65,
            env={**os.environ, "SEC_EDGAR_USER_AGENT": "The Investment Chamber " + contact},
        )
        if "403" in proc.stderr:
            raise ValueError("SEC ตอบ 403 ผ่าน MCP จึงยังยืนยันเอกสารไม่ได้")
        result = json.loads(proc.stdout)
        if not result.get("success"):
            raise ValueError("MCP ไม่พบข้อมูลที่ตรวจสอบได้")
        return result["filings" if form else "companies"]
    except (subprocess.SubprocessError, json.JSONDecodeError, KeyError, OSError) as exc:
        raise ValueError("การเชื่อมต่อ SEC EDGAR MCP ไม่สำเร็จ") from exc
