"""Official filing adapters. Only extracted quarterly values cross into the meeting."""

import hashlib
import io
import json
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import dotenv_values

from investment_chamber.tools import statements as st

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

_gate = threading.Lock()
_blocked_until = 0.0


def pause_sec():
    global _blocked_until
    with _gate:
        _blocked_until = time.monotonic() + 600


def pace():
    with _gate:
        if time.monotonic() < _blocked_until:
            raise ValueError("พักคำขอ SEC หลัง HTTP 403/429 กรุณาตรวจเครือข่ายและอีเมล")
        time.sleep(0.25)


def email(contact=""):
    return (
        contact or os.getenv("TIC_SEC_EMAIL") or dotenv_values(".env").get("TIC_SEC_EMAIL") or ""
    ).strip()


def identity(contact):
    if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", contact, re.ASCII):
        raise ValueError("กำหนด TIC_SEC_EMAIL หรือกรอกอีเมลติดต่อ SEC")
    return "The Investment Chamber/1.0 " + contact


def directory(contact):
    return list(
        json.loads(download("https://www.sec.gov/files/company_tickers.json", contact)).values()
    )


def resolve_name(name, contact):
    def canonical(text):
        return re.sub(
            r"\s+(INC|CORP|CORPORATION|LTD|PLC)$",
            "",
            re.sub(r"[^A-Z0-9]+", " ", text.upper()).strip(),
        )

    query = canonical(name)
    try:
        entries = directory(contact)
    except ValueError as e:
        if "403" in str(e) or "429" in str(e):
            raise
        entries = [
            {"ticker": t, "title": c["name"]}
            for c in mcp_lookup(name, contact)
            for t in c["tickers"]
        ]
    exact = {
        r["ticker"]
        for r in entries
        if r["ticker"] == name.upper() or canonical(r["title"]) == query
    }
    if len(exact) != 1:
        raise ValueError("ชื่อไม่ตรงหรือมีหลายสัญลักษณ์ โปรดระบุ ticker")
    return exact.pop()


def download(url, contact=""):
    agent = "The Investment Chamber/1.0"
    if "sec.gov/" in url:
        agent = identity(contact)
        pace()
    try:
        with urlopen(Request(url, headers={"User-Agent": agent}), timeout=25) as response:
            body = response.read(65000001)
            if len(body) > 65000000:
                raise ValueError("ไฟล์งบใหญ่เกินกำหนด")
            return body
    except HTTPError as exc:
        if "sec.gov/" in url and exc.code in (403, 429):
            pause_sec()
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
    raw = directory(contact)
    matches = [
        (r["title"], int(r["cik_str"])) for r in raw if r["ticker"] == symbol.replace(".", "-")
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


def sec(key, raw, cik, *, as_of=None):
    symbol, year, q = split(key)
    if int(raw["cik"]) != cik:
        raise ValueError("CIK ไม่ตรงกับหุ้นที่เลือก")
    tags = raw["facts"].get("us-gaap", {})
    instant = st.cutoff(as_of)
    metrics = st.quarter(tags, cik, symbol, year, q, instant)
    if not metrics:
        raise ValueError("ไม่พบรายได้งวดนี้ใน 10-Q หรือ 10-K ณ เวลาประชุม")
    revenue = metrics["revenue"]
    prior = st.quarter(tags, cik, symbol, year - 1, q, instant).get("revenue")
    if prior and prior.filed < revenue.filed and prior.end < revenue.start:
        metrics["revenue_prior_year"] = prior
    refs = list(
        dict.fromkeys(
            str(i.ref) for m in metrics.values() for i in m.inputs if i.ref != revenue.ref
        )
    )
    data = package(
        key,
        raw["entityName"],
        revenue.filed.isoformat(),
        revenue.end.isoformat(),
        str(revenue.ref),
        {"revenue": revenue.value},
        "SEC · " + revenue.method,
        refs,
    )
    data["facts"] = {k: m.model_dump(mode="json") for k, m in metrics.items()}
    return st.validate(data, instant)


def apple(key):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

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
        try:
            text = " ".join(PdfReader(io.BytesIO(download(link))).pages[0].extract_text().split())
        except (PyPdfError, IndexError) as exc:
            raise ValueError("อ่าน PDF ไม่ได้") from exc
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
                "operating_income": numbers("Operating income")[0],
                "gross_profit": numbers("Gross margin")[0],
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
    from requests.adapters import HTTPAdapter
    from requests.exceptions import SSLError, Timeout
    from sec_edgar_api import EdgarAPIError, EdgarClient

    agent = identity(contact)
    pace()
    client = EdgarClient(user_agent=agent)
    # Version 1.1.0 retries 429 by default and does not set a timeout.
    client._session.mount("https://", HTTPAdapter(max_retries=0))
    client._session.get = partial(client._session.get, timeout=(8, 35))
    try:
        return client.get_company_facts(cik=f"{cik:010d}")
    except EdgarAPIError as exc:
        status = re.search(r"\b([45]\d\d)\b", str(exc))
        if status and status[1] in ("403", "429"):
            pause_sec()
        raise ValueError("data.sec.gov HTTP " + (status[1] if status else "error")) from None
    except SSLError:
        raise ValueError("data.sec.gov TLS certificate") from None
    except Timeout:
        raise ValueError("data.sec.gov timeout") from None
    except RequestException as exc:
        detail = "DNS" if "NameResolution" in str(exc) else "network/proxy"
        raise ValueError("data.sec.gov " + detail) from None
    finally:
        client._session.close()


@dataclass(frozen=True)
class Provider:
    name: str
    read: Callable[[], dict]


def cached(path, key):
    if not path.exists():
        raise ValueError("ไม่มีงบในเครื่อง")
    saved = json.loads(path.read_text())
    data = saved["data"]
    if data["key"] != key or saved["digest"] != fingerprint(data) or "นำเข้า" in data["method"]:
        raise ValueError("ตรวจ cache ไม่ผ่าน")
    if data["method"].startswith("SEC") and not data["facts"]["revenue"].get("inputs"):
        raise ValueError("cache SEC รุ่นเก่าขาด accession")
    return data


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump({"data": data, "digest": fingerprint(data)}, out)
    Path(out.name).replace(path)


IR = {"AAPL": apple}


def fetch(key, contact="", upload=None, *, as_of=None, local=None):
    symbol, _, _ = split(key)
    contact = email(contact)
    instant = st.cutoff(as_of)
    path = CACHE / (key + ".json")
    if upload is not None:
        _, cik = issuer(symbol, contact)
        data = sec(key, json.loads(upload), cik, as_of=instant)
        data["method"] += " · นำเข้าโดยผู้ใช้ ยังไม่ตรวจออนไลน์"
        return data

    def edgar():
        try:
            _, cik = issuer(symbol, contact)
        except ValueError as exc:
            if "403" in str(exc) or "429" in str(exc):
                raise
            # MCP can resolve identity, but its latest financials lack period contexts.
            ids = {int(c["cik"]) for c in mcp_lookup(symbol, contact) if symbol in c["tickers"]}
            if len(ids) != 1:
                raise ValueError("SEC/MCP ไม่ยืนยัน CIK") from exc
            cik = ids.pop()
        from investment_chamber.tools.supplements import attach

        data = sec(key, company_facts(cik, contact), cik, as_of=instant)
        attach(data, cik, lambda url: download(url, contact))
        return data

    providers = [Provider("SEC", edgar)]
    if symbol in IR:
        providers.append(Provider("IR", partial(IR[symbol], key)))
    providers.extend(
        [
            Provider("cache", partial(cached, file, key))
            for file in (CACHE / "sec" / path.name, path)
        ]
    )
    if local:
        providers.append(Provider("cache", local))
    errors = []
    for provider in providers:
        try:
            data = provider.read()
            if data["key"] != key:
                raise ValueError("ผิดงวด")
            st.validate(st.enrich(data), instant)
        except (ValueError, TypeError, KeyError, OSError, AttributeError, ArithmeticError) as exc:
            if str(exc) == "ไม่มีงบในเครื่อง":
                continue
            errors.append(
                provider.name
                + " · "
                + (str(exc) if type(exc) is ValueError else type(exc).__name__)
            )
            continue
        if provider.name != "cache":
            try:
                store(CACHE / "sec" / path.name if provider.name == "SEC" else path, data)
            except OSError:
                errors.append("เขียน cache ไม่ได้")
        data["provider"] = provider.name
        if errors:
            data["fallback"] = errors
        return data
    raise ValueError(" | ".join([*errors, "ไม่มีงบในเครื่องที่ยืนยันได้"]))


def mcp_lookup(query, contact, form=""):
    import shutil
    import subprocess

    agent = identity(email(contact))
    if not query.strip() or form not in ("", "10-K", "10-Q"):
        raise ValueError("กรอกชื่อบริษัทหรือสัญลักษณ์")
    program = os.getenv("TIC_MCP_PYTHON") or dotenv_values(".env").get("TIC_MCP_PYTHON")
    if not program:
        cmd = shutil.which("sec-edgar-mcp")
        program = Path(cmd).with_name("python") if cmd else Path.cwd() / ".venv-edgar/bin/python"
    if not Path(program).is_file():
        raise ValueError("ยังไม่พบ SEC EDGAR MCP โปรดตั้ง TIC_MCP_PYTHON ตาม README")
    try:
        pace()
        proc = subprocess.run(
            [str(program), str(Path(__file__).with_name("edgar_bridge.py")), query.strip(), form],
            check=True,
            capture_output=True,
            text=True,
            timeout=65,
            env={
                **{
                    k: v
                    for k, v in os.environ.items()
                    if k.upper()
                    in {
                        "PATH",
                        "HOME",
                        "HTTP_PROXY",
                        "HTTPS_PROXY",
                        "NO_PROXY",
                        "ALL_PROXY",
                        "SSL_CERT_FILE",
                        "REQUESTS_CA_BUNDLE",
                        "TMPDIR",
                    }
                },
                "SEC_EDGAR_USER_AGENT": agent,
            },
        )
        result = json.loads(proc.stdout)
        denied = re.search(r"\b(403|429)\b", proc.stderr + " " + str(result.get("error", "")))
        if denied:
            pause_sec()
            raise ValueError(f"SEC ตอบ {denied[1]} ผ่าน MCP จึงยังยืนยันเอกสารไม่ได้")
        if not result.get("success"):
            raise ValueError("MCP ไม่พบข้อมูลที่ตรวจสอบได้")
        return result["filings" if form else "companies"]
    except (subprocess.SubprocessError, json.JSONDecodeError, KeyError, OSError) as exc:
        raise ValueError("การเชื่อมต่อ SEC EDGAR MCP ไม่สำเร็จ") from exc
