"""Quarterly US GAAP evidence. Never expose the Company Facts history to agents."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, FiniteFloat, HttpUrl

NY = ZoneInfo("America/New_York")


def cutoff(as_of=None):
    """Date-only disclosures are usable from the following midnight in New York."""
    now = datetime.now(UTC)
    if as_of is None:
        return now
    instant = datetime.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    if instant.utcoffset() is None or instant > now:
        raise ValueError("ระบุเวลาไม่เกินปัจจุบัน พร้อมเขตเวลา")
    return instant


def available(day):
    return datetime.combine(date.fromisoformat(day) + timedelta(days=1), time.min, NY)


class Input(BaseModel):
    ref: HttpUrl
    filed: date
    accession: str = Field(pattern=r"^\d{10}-\d{2}-\d{6}$")
    form: Literal["10-Q", "10-K", "8-K"]
    start: date
    end: date
    tag: str
    value: FiniteFloat
    unit: Literal["USD", "USD/shares"]


class Metric(BaseModel):
    value: FiniteFloat
    unit: Literal["USD millions", "USD/shares", "%"]
    ref: HttpUrl
    filed: date | None
    published: date
    period: str
    end: date | None
    start: date | None = None
    accession: str | None = None
    method: str
    inputs: list[Input] = Field(default_factory=list)


def enrich(data):
    """Also normalize pre-existing IR snapshots without inventing SEC filing dates."""
    key = data["key"]
    symbol, year, q = key.rsplit("-", 2)
    for field, fact in data["facts"].items():
        if "unit" in fact and "published" in fact:
            continue
        prior = field == "revenue_prior_year"
        period = f"{symbol}-FY{int(year[2:]) - 1}-{q}" if prior else key
        unit = (
            "%"
            if field.endswith("_pct") or field == "growth"
            else ("USD/shares" if field.startswith("eps") else "USD millions")
        )
        method = data["method"]
        if field == "gross_margin_gaap_pct" and method.startswith("Apple"):
            method = "gross profit / revenue × 100"
        if field == "growth":
            method = "(revenue / revenue_prior_year − 1) × 100"
        data["facts"][field] = Metric(
            value=fact["value"],
            ref=fact["ref"],
            unit=unit,
            period=period,
            end=None if prior else data.get("end"),
            published=data["released"],
            filed=None,
            method=method,
        ).model_dump(mode="json")
    return data


def validate(data, as_of=None):
    instant = cutoff(as_of or data.get("as_of"))
    release = data["released"]
    if available(release) > instant or data.get("end", release) > release:
        raise ValueError("ยังไม่มีงบ ณ เวลาประชุม")
    symbol, year, q = data["key"].rsplit("-", 2)
    if data["facts"]["revenue"]["value"] <= 0:
        raise ValueError("รายได้ไม่ถูกต้อง")
    estimates = data.get("estimates", {})
    if estimates.keys() & data["facts"].keys():
        raise ValueError("ค่าประมาณซ้ำกับรายการจริง")
    for field, fact in {**data["facts"], **estimates}.items():
        m = Metric.model_validate(fact)
        if any(i.form == "8-K" for i in m.inputs) and not (
            field == "eps_gaap"
            and q == "Q4"
            and len(m.inputs) == 1
            and m.inputs[0].value == m.value
            and m.inputs[0].start == m.start
            and m.inputs[0].end == m.end
            and m.unit == m.inputs[0].unit == "USD/shares"
            and m.start
            and m.start.isoformat() == data["facts"]["revenue"]["start"]
        ):
            raise ValueError("8-K ผิดงวดหรือผิดรายการ")
        period = (
            f"{symbol}-FY{int(year[2:]) - 1}-{q}" if field == "revenue_prior_year" else data["key"]
        )
        if (
            m.period != period
            or m.published.isoformat() > release
            or (
                field != "revenue_prior_year"
                and data.get("end")
                and (not m.end or m.end.isoformat() != data["end"])
            )
            or (m.start and m.end and m.start > m.end)
            or (
                m.filed
                and (
                    not m.inputs
                    or m.accession != m.inputs[0].accession
                    or m.ref != m.inputs[0].ref
                    or m.filed != m.inputs[0].filed
                )
            )
            or (m.filed and m.filed > m.published)
            or (m.end and m.end > m.published)
            or any(i.filed > m.published or i.end > i.filed or i.start > i.end for i in m.inputs)
        ):
            raise ValueError("หลักฐานผิดงวดหรือยังไม่เผยแพร่")
    return data


REVENUE = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
TAGS = {
    "revenue": REVENUE,
    "gross_profit": ("GrossProfit",),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income_gaap": ("NetIncomeLoss", "ProfitLoss"),
    "eps_gaap": ("EarningsPerShareDiluted",),
    "cash_from_operations": ("NetCashProvidedByUsedInOperatingActivities",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
}
DAYS = {1: (75, 105), 2: (165, 200), 3: (255, 290), 4: (350, 380)}


def quarter(tags, cik, symbol, year, q, instant):
    def candidates(tag, n):
        unit = "USD/shares" if tag == "EarningsPerShareDiluted" else "USD"
        for row in tags.get(tag, {}).get("units", {}).get(unit, []):
            if (
                str(row.get("fy")) != str(year)
                or row.get("fp") != ("FY" if n == 4 else f"Q{n}")
                or row.get("form") != ("10-K" if n == 4 else "10-Q")
                or not row.get("start")
                or available(row["filed"]) > instant
            ):
                continue
            end = date.fromisoformat(row["end"])
            if not 0 <= (date.fromisoformat(row["filed"]) - end).days <= 180:
                continue
            a = row["accn"]
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace('-', '')}/{a}-index.html"
            )
            yield Input(
                ref=url,
                accession=a,
                filed=row["filed"],
                start=row["start"],
                end=end,
                form=row["form"],
                tag=tag,
                value=row["val"],
                unit=unit,
            )

    def duration(row, n):
        lo, hi = DAYS[n]
        return lo <= (row.end - row.start).days + 1 <= hi

    def select(rows, n):
        matches = [r for r in rows if duration(r, n)]
        if not matches:
            return None
        if len({(r.start, r.end, r.value) for r in matches}) != 1:
            raise ValueError("พบหลายค่าของรายการเดียวกันในงบ")
        return matches[0]

    def original(n):
        rows = [
            r
            for tag in REVENUE
            for r in candidates(tag, n)
            if duration(r, n) or (n < 4 and duration(r, 1))
        ]
        if not rows:
            return None
        first = min(rows, key=lambda r: r.filed)
        if any(
            r.filed == first.filed and (r.end, r.accession) != (first.end, first.accession)
            for r in rows
        ):
            raise ValueError("พบหลายงบในวันเดียวกัน")
        return first

    filing = original(q)
    if not filing:
        return {}
    previous = original(q - 1) if q > 1 else None
    facts = {}
    for field, names in TAGS.items():
        if field == "capex" and cik == 1045810:
            names = (*names, "PaymentsToAcquireProductiveAssets")
        for tag in names:
            rows = [
                r
                for r in candidates(tag, q)
                if r.accession == filing.accession
                and r.end == filing.end
                and r.filed == filing.filed
            ]
            direct = select(rows, 1)
            if direct:
                start, value, inputs, method = direct.start, direct.value, [direct], tag
            elif q > 1 and previous and field != "eps_gaap":
                total = select(rows, q)
                prior = select(
                    [
                        r
                        for r in candidates(tag, q - 1)
                        if r.accession == previous.accession
                        and r.end == previous.end
                        and r.filed == previous.filed
                    ],
                    q - 1,
                )
                if not (
                    total
                    and prior
                    and total.start == prior.start
                    and prior.filed < total.filed
                    and 75 <= (total.end - prior.end).days <= 105
                ):
                    continue
                start = prior.end + timedelta(days=1)
                value = total.value - prior.value
                inputs = [total, prior]
                method = f"{tag} · YTD Q{q} − YTD Q{q - 1}"
            else:
                continue
            if tag == "PaymentsToAcquireProductiveAssets":
                method += " · รวมสินทรัพย์ไม่มีตัวตน"
            eps = field == "eps_gaap"
            facts[field] = Metric(
                value=value if eps else value / 1e6,
                unit="USD/shares" if eps else "USD millions",
                ref=filing.ref,
                filed=filing.filed,
                published=filing.filed,
                accession=filing.accession,
                period=f"{symbol}-FY{year}-Q{q}",
                start=start,
                end=filing.end,
                inputs=inputs,
                method=method,
            )
            break
    if "revenue" not in facts or facts["revenue"].value <= 0:
        return {}
    revenue = facts["revenue"]
    facts = {k: v for k, v in facts.items() if v.start == revenue.start}
    if "gross_profit" in facts:
        gp = facts["gross_profit"]
        facts["gross_margin_gaap_pct"] = gp.model_copy(
            update={
                "value": round(gp.value / revenue.value * 100, 2),
                "unit": "%",
                "inputs": gp.inputs + revenue.inputs,
                "method": "gross_profit / revenue × 100",
            }
        )
    if "cash_from_operations" in facts and "capex" in facts:
        ocf, cap = facts["cash_from_operations"], facts["capex"]
        facts["free_cash_flow"] = ocf.model_copy(
            update={
                "value": round(ocf.value - cap.value, 6),
                "inputs": ocf.inputs + cap.inputs,
                "method": "cash_from_operations − capex",
            }
        )
    return facts
