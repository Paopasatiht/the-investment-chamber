"""Show SEC notes separately from the figures used in the meeting."""

import streamlit as st


def show_notes(src):
    facts = src["facts"]
    if src.get("supplement_notice"):
        st.warning(src["supplement_notice"] + " · เว้นช่องนี้ไว้")
    if "PaymentsToAcquireProductiveAssets" in facts.get("capex", {}).get("method", ""):
        st.caption("CapEx รวมการซื้ออุปกรณ์และสินทรัพย์ไม่มีตัวตน · FCF ในระบบ = เงินสดจากการดำเนินงาน − CapEx")
    eps = facts.get("eps_gaap", {})
    if eps.get("method", "").startswith("8-K"):
        st.markdown(
            f"**Diluted EPS (GAAP) · {eps['value']:.2f} ดอลลาร์/หุ้น** · [8-K Exhibit 99.1]({eps['ref']})"
        )
    estimate = src.get("estimates", {}).get("operating_income")
    if estimate:
        st.warning(
            f"กำไรดำเนินงานโดยประมาณ {estimate['value']:,} ล้านดอลลาร์ · ใช้เพื่อเปรียบเทียบเท่านั้น บริษัทไม่ได้รายงานตัวเลขนี้โดยตรง"
        )
        st.caption(estimate["method"])
        st.markdown(f"[ดูงบที่ใช้คำนวณ]({estimate['ref']})")
