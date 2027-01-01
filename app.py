# ZField - Field Opportunity Ranking | v0.2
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

# --- Opportunity Ranking ---
st.markdown("### Opportunity Ranking")

def well_features(g):
    g = g.sort_values("Date")
    last = g.iloc[-1]
    prod = g[g["Status"] == "Producing"].reset_index(drop=True)
    recent = prod.tail(3)["Oil_Rate_bpd"].mean() if len(prod) else 0
    baseline = prod.iloc[-12:-6]["Oil_Rate_bpd"].mean() if len(prod) >= 12 else recent
    drop_pct = max(0.0, (baseline - recent) / baseline * 100) if baseline > 0 else 0
    # Biggest abrupt step down anywhere in history (skin signature)
    step_drop, step_at = 0.0, -1
    if len(prod) >= 18:
        roll = prod["Oil_Rate_bpd"].rolling(6).mean()
        for i in range(6, len(prod) - 6):
            before, after = roll.iloc[i], roll.iloc[i + 6]
            if before > 0 and (before - after) / before * 100 > step_drop:
                step_drop, step_at = (before - after) / before * 100, i
    wc_now = float(last["WaterCut_pct"]) if pd.notna(last["WaterCut_pct"]) else 0
    wc_old = float(g.iloc[-13]["WaterCut_pct"]) if len(g) >= 13 else wc_now
    wc_rise = wc_now - wc_old
    amps = prod.tail(6)["ESP_Amps"].dropna()
    amps_slope = float(np.polyfit(range(len(amps)), amps, 1)[0]) if len(amps) >= 3 else 0
    if last["Status"] != "Producing":
        deferred = float(prod.tail(3)["Oil_Rate_bpd"].mean()) if len(prod) else 0
    else:
        deferred = max(0.0, baseline - recent)
        if step_drop > 35:
            deferred = max(deferred, recent * step_drop / max(100 - step_drop, 1))
    return last, recent, drop_pct, step_drop, wc_now, wc_rise, amps_slope, deferred

rows = []
for well, g in df.groupby("Well"):
    last, recent, drop_pct, step_drop, wc_now, wc_rise, amps_slope, deferred = well_features(g)
    s_deferred = 40 * min(deferred / 1000, 1)
    s_water = 25 * max(min(max(wc_rise, 0) / 30, 1), min(max(wc_now - 50, 0) / 40, 1))
    s_esp = 20 * min(max(amps_slope, 0) / 3, 1)
    s_drop = 15 * min(max(drop_pct, step_drop) / 50, 1)
    score = s_deferred + s_water + s_esp + s_drop
    reasons = []
    if last["Status"] == "Dead":
        cat, action = "Dead - ESP Failure", "Pull ESP / restart screening"
        reasons.append(f"Dead, was making {deferred:.0f} bpd")
    elif last["Status"] == "Shut-in":
        cat, action = "Shut-in", "Restart screening"
        reasons.append(f"Shut-in, was making {deferred:.0f} bpd")
    elif wc_now > 60 or (wc_now > 50 and wc_rise > 15):
        cat, action = "Water Breakthrough", "PLT + shut-off screening"
        reasons.append(f"WC {wc_now:.0f}%, up {wc_rise:.0f} pts in 12m")
    elif amps_slope > 2 and drop_pct > 15:
        cat, action = "ESP at Risk", "ESP surveillance, plan pull"
        reasons.append(f"Amps rising {amps_slope:.1f} A/month, rate down {drop_pct:.0f}%")
    elif step_drop > 35:
        cat, action = "Sudden Drop - Skin?", "Check skin / stimulation"
        reasons.append(f"Abrupt drop {step_drop:.0f}% in history, sustained")
    else:
        cat, action = "Monitor", "No action"
        reasons.append("Stable decline")
    if deferred > 0 and last["Status"] == "Producing":
        reasons.append(f"Deferred ~{deferred:.0f} bpd")
    rows.append({"Well": well, "Score": round(score, 1), "Category": cat,
                 "Deferred_bpd": round(deferred, 0), "WC_now": round(wc_now, 0),
                 "Drop_pct": round(max(drop_pct, step_drop), 0), "Action": action,
                 "Reason": "; ".join(reasons)})

rank = pd.DataFrame(rows).sort_values("Score", ascending=False).reset_index(drop=True)
rank.index += 1
st.dataframe(rank, use_container_width=True)
st.download_button("Download Ranking (.csv)", rank.to_csv().encode("utf-8"),
                   "zfield_ranking.csv", "text/csv", use_container_width=True)
st.caption("© 2026 Eng. Arzaq Al-Tairy | ZField v0.2")
