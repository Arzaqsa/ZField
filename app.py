# ZField - Field Opportunity Ranking | v0.1
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="ZField", layout="wide", page_icon="🛢️")

REQUIRED = ["Well", "Field", "Date", "Oil_Rate_bpd", "WaterCut_pct", "Status"]
OPTIONAL = ["GOR_scf_stb", "THP_psi", "Lift", "ESP_Amps"]
STATUSES = ["Producing", "Shut-in", "Dead"]

st.markdown("""
<div style="background:linear-gradient(135deg,#0F172A,#1E3A8A);padding:22px;border-radius:12px;color:white;">
  <h1 style="margin:0;font-size:28px;">ZField - Field Opportunity Ranking</h1>
  <p style="margin:6px 0 0 0;opacity:0.85;">Upload field production. Get wells ranked by opportunity, with reasons.</p>
</div>
""", unsafe_allow_html=True)

uploaded = st.file_uploader("Upload field production (.csv)", type="csv")
if uploaded is None:
    st.caption("Required columns: " + ", ".join(REQUIRED))
    st.caption("Optional columns: " + ", ".join(OPTIONAL))
    st.stop()

df = pd.read_csv(uploaded)
df.columns = [c.strip() for c in df.columns]
missing = [c for c in REQUIRED if c not in df.columns]
if missing:
    st.error(f"Missing required columns: {missing}")
    st.stop()
for c in OPTIONAL:
    if c not in df.columns:
        df[c] = np.nan
        st.warning(f"Optional column missing: {c} - shown as missing, not invented.")

df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
issues = []
bad_dates = df["Date"].isna().sum()
if bad_dates:
    issues.append(f"{bad_dates} rows with unreadable Date - dropped")
    df = df.dropna(subset=["Date"])
dup = df.duplicated(subset=["Well", "Date"]).sum()
if dup:
    issues.append(f"{dup} duplicate Well+Date rows - kept first")
    df = df.drop_duplicates(subset=["Well", "Date"], keep="first")
bad_status = sorted(set(df["Status"].dropna()) - set(STATUSES))
if bad_status:
    issues.append(f"Unknown Status values: {bad_status}")
neg = (df["Oil_Rate_bpd"] < 0).sum()
if neg:
    issues.append(f"{neg} rows with negative Oil_Rate - set to NaN")
    df.loc[df["Oil_Rate_bpd"] < 0, "Oil_Rate_bpd"] = np.nan
wc_bad = ((df["WaterCut_pct"] < 0) | (df["WaterCut_pct"] > 100)).sum()
if wc_bad:
    issues.append(f"{wc_bad} rows with WaterCut outside 0-100 - set to NaN")
    df.loc[(df["WaterCut_pct"] < 0) | (df["WaterCut_pct"] > 100), "WaterCut_pct"] = np.nan
zero_prod = ((df["Status"] == "Producing") & (df["Oil_Rate_bpd"] == 0)).sum()
if zero_prod:
    issues.append(f"{zero_prod} rows Producing but Oil_Rate = 0 - check Status")
df = df.sort_values(["Well", "Date"]).reset_index(drop=True)
st.session_state["field_df"] = df

st.markdown("### Data Quality")
if issues:
    for i in issues:
        st.warning(i)
else:
    st.success("No data quality issues found.")

last = df.groupby("Well").tail(1)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Wells", df["Well"].nunique())
c2.metric("Months", df["Date"].nunique())
c3.metric("Field Oil (last month)", f"{last['Oil_Rate_bpd'].sum():,.0f} bpd")
c4.metric("Producing Wells", int((last["Status"] == "Producing").sum()))
st.dataframe(last[["Well", "Date", "Oil_Rate_bpd", "WaterCut_pct", "Status", "Lift", "ESP_Amps"]],
             use_container_width=True, hide_index=True)
st.caption("© 2026 Eng. Arzaq Al-Tairy | ZField v0.1")
