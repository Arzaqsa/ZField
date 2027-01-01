# ZField - Field Opportunity Ranking | v0.5
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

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

# --- Economics ---
with st.sidebar:
    st.header("Economics")
    oil_price = st.number_input("Oil Price ($/bbl)", value=70.0, step=5.0)
    cost_esp = st.number_input("ESP Pull Cost ($)", value=250000.0, step=10000.0)
    cost_restart = st.number_input("Restart Cost ($)", value=50000.0, step=10000.0)
    cost_shutoff = st.number_input("Shut-off Cost ($)", value=150000.0, step=10000.0)
    cost_stim = st.number_input("Stimulation Cost ($)", value=120000.0, step=10000.0)

ECON = {
    "Dead - ESP Failure": (cost_esp, 0.80, 0.70),
    "Shut-in": (cost_restart, 0.70, 0.60),
    "Water Breakthrough": (cost_shutoff, 0.40, 0.50),
    "ESP at Risk": (cost_esp, 0.50, 0.60),
    "Sudden Drop - Skin?": (cost_stim, 0.60, 0.65),
    "Monitor": (0.0, 0.0, 0.0),
}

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
    months_down = 0
    for s in reversed(g["Status"].tolist()):
        if s != "Producing":
            months_down += 1
        else:
            break
    if months_down:
        deferred *= 0.97 ** months_down  # 3%/month decay while down
    return last, recent, drop_pct, step_drop, wc_now, wc_rise, amps_slope, deferred, months_down

rows = []
for well, g in df.groupby("Well"):
    last, recent, drop_pct, step_drop, wc_now, wc_rise, amps_slope, deferred, months_down = well_features(g)
    s_deferred = 40 * min(deferred / 1000, 1)
    s_water = 25 * max(min(max(wc_rise, 0) / 30, 1), min(max(wc_now - 50, 0) / 40, 1))
    s_esp = 20 * min(max(amps_slope, 0) / 3, 1)
    s_drop = 15 * min(max(drop_pct, step_drop) / 50, 1)
    score = s_deferred + s_water + s_esp + s_drop
    reasons = []
    if last["Status"] == "Dead":
        cat, action = "Dead - ESP Failure", "Pull ESP / restart screening"
        reasons.append(f"Dead {months_down} months, was making {deferred:.0f} bpd after decay")
    elif last["Status"] == "Shut-in":
        cat, action = "Shut-in", "Restart screening"
        reasons.append(f"Shut-in {months_down} months, was making {deferred:.0f} bpd after decay")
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
    cost, rec_factor, p_success = ECON[cat]
    gain_bpd = deferred * rec_factor
    annual_value = gain_bpd * 365 * oil_price * 0.85  # decline-adjusted average
    expected_value = annual_value * p_success - cost
    payout_days = cost / (gain_bpd * oil_price) if gain_bpd > 0 and cost > 0 else 0
    rows.append({"Well": well, "Score": round(score, 1), "Category": cat,
                 "Deferred_bpd": round(deferred, 0), "Gain_bpd": round(gain_bpd, 0),
                 "WC_now": round(wc_now, 0),
                 "Drop_pct": round(max(drop_pct, step_drop), 0), "Action": action,
                 "Cost_USD": int(cost), "Payout_days": round(payout_days, 0),
                 "Expected_Value_USD": round(expected_value, 0),
                 "Reason": "; ".join(reasons)})

rank = pd.DataFrame(rows).sort_values("Expected_Value_USD", ascending=False).reset_index(drop=True)
rank.index += 1
st.dataframe(rank, use_container_width=True)
st.download_button("Download Ranking (.csv)", rank.to_csv().encode("utf-8"),
                   "zfield_ranking.csv", "text/csv", use_container_width=True)

# --- Intervention Portfolio ---
st.markdown("### Intervention Portfolio")
budget = st.number_input("Budget ($)", min_value=0.0, value=1000000.0, step=50000.0, format="%.0f")
candidates = rank[rank["Expected_Value_USD"] > 0].copy()
candidates["EV_per_Dollar"] = candidates["Expected_Value_USD"] / candidates["Cost_USD"]
candidates = candidates.sort_values("EV_per_Dollar", ascending=False)
selected_rows, spent = [], 0
for _, r in candidates.iterrows():
    if spent + r["Cost_USD"] <= budget:
        selected_rows.append(r)
        spent += r["Cost_USD"]
portfolio = pd.DataFrame(selected_rows)
if len(portfolio):
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Interventions", len(portfolio))
    c2.metric("Total Cost", f"${spent:,.0f}")
    c3.metric("Expected Gain", f"{portfolio['Gain_bpd'].sum():,.0f} bpd")
    c4.metric("Expected Value", f"${portfolio['Expected_Value_USD'].sum():,.0f}")
    st.dataframe(portfolio[["Well", "Category", "Gain_bpd", "Cost_USD",
                            "Payout_days", "Expected_Value_USD"]],
                 use_container_width=True, hide_index=True)
    if (portfolio["Payout_days"] < 7).any():
        st.warning("Payout under 7 days: check restart cost and deferred rate assumptions.")
else:
    st.info("No interventions fit this budget.")

# --- Well Card ---
st.markdown("### Well Card")
selected = st.selectbox("Select Well", rank["Well"].tolist())
info = rank[rank["Well"] == selected].iloc[0]
w = df[df["Well"] == selected].sort_values("Date")
w_last = w.iloc[-1]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Category", info["Category"])
c2.metric("Status", w_last["Status"])
c3.metric("Oil Rate", f"{w_last['Oil_Rate_bpd']:,.0f} bpd")
c4.metric("Water Cut", f"{w_last['WaterCut_pct']:.0f}%")
st.info(f"**Action:** {info['Action']}  |  **Reason:** {info['Reason']}  |  "
        f"**Deferred:** {info['Deferred_bpd']:.0f} bpd  |  "
        f"**Expected Value:** ${info['Expected_Value_USD']:,.0f}  |  "
        f"**Payout:** {info['Payout_days']:.0f} days")

show_amps = st.checkbox("Show ESP Amps", value=True)
fig = make_subplots(specs=[[{"secondary_y": True}]])
fig.add_trace(go.Scatter(x=w["Date"], y=w["Oil_Rate_bpd"], name="Oil (bpd)",
                         line=dict(color="#1E3A8A", width=2.5)), secondary_y=False)
fig.add_trace(go.Scatter(x=w["Date"], y=w["WaterCut_pct"], name="Water Cut (%)",
                         line=dict(color="#0EA5E9", width=2)), secondary_y=True)
if show_amps and w["ESP_Amps"].notna().any():
    fig.add_trace(go.Scatter(x=w["Date"], y=w["ESP_Amps"], name="ESP Amps",
                             line=dict(color="#F97316", width=1.5, dash="dot")), secondary_y=True)
changes = w[w["Status"] != w["Status"].shift()]
for _, r in changes.iloc[1:].iterrows():
    fig.add_vline(x=r["Date"], line_dash="dash", line_color="red", opacity=0.6)
    fig.add_annotation(x=r["Date"], y=1.02, yref="paper", text=r["Status"],
                       showarrow=False, font=dict(color="red", size=11))
fig.update_layout(title=f"{selected} - Production History", height=450,
                  hovermode="x unified", legend=dict(orientation="h", y=1.12))
fig.update_yaxes(title_text="Oil Rate (bpd)", secondary_y=False)
fig.update_yaxes(title_text="Water Cut (%) / ESP Amps", secondary_y=True)
st.plotly_chart(fig, use_container_width=True)

st.caption("© 2026 Eng. Arzaq Al-Tairy | ZField v0.5")
