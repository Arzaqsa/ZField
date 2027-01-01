# ZField - Field Opportunity Ranking | v2.0
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import date

st.set_page_config(page_title="ZField", layout="wide", page_icon="🛢️")
rng = np.random.default_rng(42)

REQUIRED = ["Well", "Field", "Date", "Oil_Rate_bpd", "WaterCut_pct", "Status"]
OPTIONAL = ["GOR_scf_stb", "THP_psi", "Lift", "ESP_Amps",
            "Reservoir_Pressure_psi", "BHP_psi"]
STATUSES = ["Producing", "Shut-in", "Dead"]
NUMERIC = ["Oil_Rate_bpd", "WaterCut_pct", "GOR_scf_stb", "THP_psi", "ESP_Amps",
           "Reservoir_Pressure_psi", "BHP_psi"]

st.markdown("""
<style>
    .block-container {padding-top: 1.2rem; max-width: 1400px;}
    h3 {color:#0F172A; border-bottom:2px solid #1E3A8A; padding-bottom:6px; margin-top:28px;}
    [data-testid="stMetric"] {
        background:#F1F5F9; border:1px solid #CBD5E1; border-left:4px solid #1E3A8A;
        border-radius:8px; padding:12px 14px;}
    [data-testid="stMetricLabel"] {color:#475569; font-size:13px;}
    [data-testid="stMetricValue"] {color:#0F172A; font-size:24px; font-weight:700;}
    [data-testid="stSidebar"] {background:#0F172A;}
    [data-testid="stSidebar"] * {color:#E2E8F0 !important;}
    [data-testid="stSidebar"] input {background:#1E293B !important; color:#F8FAFC !important;}
    .stDownloadButton button {background:#1E3A8A; color:white; border:none; font-weight:600;}
    .stDownloadButton button:hover {background:#2563EB; color:white;}
</style>
<div style="background:linear-gradient(135deg,#0F172A,#1E3A8A);padding:26px 28px;border-radius:14px;color:white;box-shadow:0 4px 14px rgba(15,23,42,0.25);">
  <div style="font-size:13px;letter-spacing:2px;opacity:0.75;">PETROLEUM ENGINEERING &nbsp;|&nbsp; PRODUCTION OPTIMIZATION</div>
  <h1 style="margin:6px 0 0 0;font-size:32px;">ZField</h1>
  <p style="margin:4px 0 0 0;font-size:16px;opacity:0.9;">Field Opportunity Ranking</p>
  <p style="margin:8px 0 0 0;opacity:0.75;font-size:14px;">Arps decline per well, water-source diagnosis, PI where pressure exists, uncertainty ranges, and a facility-constrained portfolio.</p>
</div>
""", unsafe_allow_html=True)

uploaded = st.file_uploader("Upload field production (.csv)", type="csv")
if uploaded is None:
    st.caption("Required columns: " + ", ".join(REQUIRED))
    st.caption("Optional columns: " + ", ".join(OPTIONAL))
    st.stop()

try:
    df = pd.read_csv(uploaded)
except Exception as e:
    st.error(f"Could not read file: {e}")
    st.stop()
if df.empty:
    st.error("File is empty.")
    st.stop()

df.columns = [str(c).strip() for c in df.columns]
missing = [c for c in REQUIRED if c not in df.columns]
if missing:
    st.error(f"Missing required columns: {missing}")
    st.stop()
for c in OPTIONAL:
    if c not in df.columns:
        df[c] = np.nan
        st.warning(f"Optional column missing: {c} - shown as missing, not invented.")

issues = []
df["Well"] = df["Well"].astype(str).str.strip()
df["Status"] = df["Status"].astype(str).str.strip().str.title().replace(
    {"Shut In": "Shut-in", "Shutin": "Shut-in", "Shut-In": "Shut-in",
     "Nan": np.nan, "None": np.nan})
for c in NUMERIC:
    before = df[c].notna().sum()
    df[c] = pd.to_numeric(df[c], errors="coerce")
    lost = before - df[c].notna().sum()
    if lost:
        issues.append(f"{lost} non-numeric values in {c} - set to NaN")
df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
bad_dates = int(df["Date"].isna().sum())
if bad_dates:
    issues.append(f"{bad_dates} rows with unreadable Date - dropped")
    df = df.dropna(subset=["Date"])
if df.empty:
    st.error("No valid rows after cleaning dates.")
    st.stop()
dup = int(df.duplicated(subset=["Well", "Date"]).sum())
if dup:
    issues.append(f"{dup} duplicate Well+Date rows - kept first")
    df = df.drop_duplicates(subset=["Well", "Date"], keep="first")
bad_status = sorted(set(df["Status"].dropna()) - set(STATUSES))
if bad_status:
    issues.append(f"Unknown Status values: {bad_status} - treated as not producing")
neg = int((df["Oil_Rate_bpd"] < 0).sum())
if neg:
    issues.append(f"{neg} rows with negative Oil_Rate - set to NaN")
    df.loc[df["Oil_Rate_bpd"] < 0, "Oil_Rate_bpd"] = np.nan
wc_bad = int(((df["WaterCut_pct"] < 0) | (df["WaterCut_pct"] > 100)).sum())
if wc_bad:
    issues.append(f"{wc_bad} rows with WaterCut outside 0-100 - set to NaN")
    df.loc[(df["WaterCut_pct"] < 0) | (df["WaterCut_pct"] > 100), "WaterCut_pct"] = np.nan
zero_prod = int(((df["Status"] == "Producing") & (df["Oil_Rate_bpd"] == 0)).sum())
if zero_prod:
    issues.append(f"{zero_prod} rows Producing but Oil_Rate = 0 - check Status")
nan_rate = int(df["Oil_Rate_bpd"].isna().sum())
if nan_rate:
    issues.append(f"{nan_rate} rows with missing Oil_Rate")
has_pressure = df["Reservoir_Pressure_psi"].notna().any() and df["BHP_psi"].notna().any()
if not has_pressure:
    issues.append("No pressure data: PI and true skin cannot be calculated - diagnosis stays screening level")
df = df.sort_values(["Well", "Date"]).reset_index(drop=True)
st.session_state["field_df"] = df
field_name = str(df["Field"].dropna().iloc[0]) if df["Field"].notna().any() else "Field"

st.markdown("### Data Quality")
if issues:
    for i in issues:
        st.warning(i)
else:
    st.success("No data quality issues found.")

last_rows = df.groupby("Well").tail(1)
field_rate = float(last_rows["Oil_Rate_bpd"].sum(skipna=True))
producing_wells = int((last_rows["Status"] == "Producing").sum())
c1, c2, c3, c4 = st.columns(4)
c1.metric("Wells", df["Well"].nunique())
c2.metric("Months of History", df["Date"].nunique())
c3.metric("Field Oil (last month)", f"{field_rate:,.0f} bpd")
c4.metric("Producing Wells", producing_wells)
st.dataframe(last_rows[["Well", "Date", "Oil_Rate_bpd", "WaterCut_pct", "Status", "Lift", "ESP_Amps"]],
             use_container_width=True, hide_index=True)

# --- Economics & Constraints ---
with st.sidebar:
    st.header("Economics")
    oil_price = st.number_input("Oil Price ($/bbl)", min_value=0.0, value=70.0, step=5.0)
    opex = st.number_input("Opex + Transport ($/bbl)", min_value=0.0, value=15.0, step=1.0)
    netback = max(oil_price - opex, 0.0)
    st.caption(f"Netback: ${netback:.0f}/bbl")
    st.divider()
    cost_esp = st.number_input("ESP Pull Cost ($)", min_value=0.0, value=250000.0, step=10000.0)
    cost_restart = st.number_input("Restart Cost ($)", min_value=0.0, value=50000.0, step=10000.0)
    cost_shutoff = st.number_input("Shut-off Cost ($)", min_value=0.0, value=150000.0, step=10000.0)
    cost_stim = st.number_input("Stimulation Cost ($)", min_value=0.0, value=120000.0, step=10000.0)
    st.divider()
    st.header("Constraints")
    facility_cap = st.number_input("Facility Gain Cap (bpd, 0 = none)", min_value=0.0, value=0.0, step=100.0)
    interference = st.number_input("Interference Haircut (%)", min_value=0.0, max_value=50.0, value=10.0, step=5.0)

ECON = {
    "Dead - ESP Failure": (cost_esp, 0.80, 0.70),
    "Shut-in": (cost_restart, 0.70, 0.60),
    "Water - Channeling": (cost_shutoff, 0.40, 0.50),
    "Water - Coning": (cost_restart, 0.30, 0.55),
    "ESP at Risk": (cost_esp, 0.50, 0.60),
    "Sudden Drop - Skin?": (cost_stim, 0.60, 0.65),
    "Monitor": (0.0, 0.0, 0.0),
}

# --- Engineering helpers ---
def safe_mean(s):
    v = pd.to_numeric(s, errors="coerce").dropna()
    return float(v.mean()) if len(v) else 0.0

def fit_arps(prod):
    """Grid-search Arps b in [0, 1.5]; return qi, Di (/month), b, R2 on last 36 producing months."""
    s = prod.tail(36)["Oil_Rate_bpd"].dropna().values
    s = s[s > 0]
    if len(s) < 8:
        return (float(s[-1]) if len(s) else 0.0), 0.01, 0.0, 0.0
    t = np.arange(len(s), dtype=float)
    best = None
    for b in np.arange(0.0, 1.51, 0.1):
        if b < 0.05:
            y = np.log(s)
        else:
            y = s ** (-b)
        try:
            slope, intercept = np.polyfit(t, y, 1)
        except Exception:
            continue
        if b < 0.05:
            qi, Di = np.exp(intercept), max(-slope, 0.0)
            pred = qi * np.exp(-Di * t)
        else:
            if intercept <= 0 or slope <= 0:
                continue
            qi = intercept ** (-1.0 / b)
            Di = slope / (b * intercept)
            pred = qi / (1 + b * Di * t) ** (1.0 / b)
        ss_res = float(np.sum((s - pred) ** 2))
        ss_tot = float(np.sum((s - s.mean()) ** 2))
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
        if best is None or ss_res < best[0]:
            best = (ss_res, float(qi), float(min(Di, 0.5)), float(b), float(r2), len(s))
    if best is None:
        return float(s[-1]), 0.01, 0.0, 0.0
    _, qi, Di, b, r2, n = best
    return qi, Di, b, r2

def arps_forecast(q_now, Di, b, months):
    if b < 0.05:
        return q_now * np.exp(-Di * months)
    return q_now / (1 + b * Di * months) ** (1.0 / b)

def well_features(g):
    g = g.sort_values("Date")
    last_row = g.iloc[-1]
    prod = g[g["Status"] == "Producing"].reset_index(drop=True)
    recent = safe_mean(prod.tail(3)["Oil_Rate_bpd"])
    baseline = safe_mean(prod.iloc[-12:-6]["Oil_Rate_bpd"]) if len(prod) >= 12 else recent
    drop_pct = max(0.0, (baseline - recent) / baseline * 100) if baseline > 0 else 0.0
    step_drop = 0.0
    if len(prod) >= 18:
        roll = prod["Oil_Rate_bpd"].rolling(6, min_periods=3).mean()
        for i in range(6, len(prod) - 6):
            before, after = roll.iloc[i], roll.iloc[i + 6]
            if pd.notna(before) and pd.notna(after) and before > 0:
                step_drop = max(step_drop, (before - after) / before * 100)
        step_drop = max(0.0, step_drop)
    prod_wc = prod["WaterCut_pct"].dropna()
    wc_now = float(prod_wc.iloc[-1]) if len(prod_wc) else 0.0
    wc_series = g["WaterCut_pct"].dropna()
    wc_old = float(wc_series.iloc[-13]) if len(wc_series) >= 13 else wc_now
    wc_rise = wc_now - wc_old
    # Water source: coning WC tracks rate (positive corr), channeling WC rises as rate falls
    wc_corr = 0.0
    pair = prod.tail(24)[["Oil_Rate_bpd", "WaterCut_pct"]].dropna()
    if len(pair) >= 8 and pair["Oil_Rate_bpd"].std() > 0 and pair["WaterCut_pct"].std() > 0:
        wc_corr = float(pair["Oil_Rate_bpd"].corr(pair["WaterCut_pct"]))
    amps = prod.tail(6)["ESP_Amps"].dropna()
    amps_slope = 0.0
    if len(amps) >= 3 and amps.std() > 0:
        try:
            amps_slope = float(np.polyfit(range(len(amps)), amps, 1)[0])
        except Exception:
            amps_slope = 0.0
    amps_hist = prod["ESP_Amps"].dropna()
    amps_base = float(amps_hist.iloc[:12].median()) if len(amps_hist) >= 12 else np.nan
    amps_dev = float((amps.iloc[-1] - amps_base) / amps_base * 100) if len(amps) and pd.notna(amps_base) and amps_base > 0 else 0.0
    # PI where pressure exists
    pi = np.nan
    if has_pressure and len(prod):
        pr = prod["Reservoir_Pressure_psi"].dropna()
        bhp = prod["BHP_psi"].dropna()
        if len(pr) and len(bhp) and pr.iloc[-1] > bhp.iloc[-1]:
            pi = recent / (pr.iloc[-1] - bhp.iloc[-1])
    qi, Di, b, r2 = fit_arps(prod)
    if last_row["Status"] != "Producing":
        deferred = safe_mean(prod.tail(3)["Oil_Rate_bpd"])
    else:
        deferred = max(0.0, baseline - recent)
        if step_drop > 35 and recent > 0:
            deferred = max(deferred, recent * step_drop / max(100 - step_drop, 1))
    months_down = 0
    for s in reversed(g["Status"].tolist()):
        if s != "Producing":
            months_down += 1
        else:
            break
    if months_down:
        deferred *= 0.97 ** months_down
    return (last_row, recent, drop_pct, step_drop, wc_now, wc_rise, wc_corr,
            amps_slope, amps_dev, pi, qi, Di, b, r2, deferred, months_down)

# --- Opportunity Ranking ---
st.markdown("### Opportunity Ranking")
rows, decline_params = [], {}
for well, g in df.groupby("Well"):
    (last_row, recent, drop_pct, step_drop, wc_now, wc_rise, wc_corr,
     amps_slope, amps_dev, pi, qi, Di, b, r2, deferred, months_down) = well_features(g)
    decline_params[well] = (recent if last_row["Status"] == "Producing" else 0.0, Di, b)
    s_deferred = 40 * min(deferred / 1000, 1)
    s_water = 25 * max(min(max(wc_rise, 0) / 30, 1), min(max(wc_now - 50, 0) / 40, 1))
    s_esp = 20 * min(max(amps_slope, 0) / 3, 1)
    s_drop = 15 * min(max(drop_pct, step_drop) / 50, 1)
    score = s_deferred + s_water + s_esp + s_drop
    reasons = []
    if last_row["Status"] == "Dead":
        cat, action = "Dead - ESP Failure", "Pull ESP / restart screening"
        reasons.append(f"Dead {months_down} months, was making {deferred:.0f} bpd after decay")
    elif last_row["Status"] == "Shut-in":
        cat, action = "Shut-in", "Restart screening"
        reasons.append(f"Shut-in {months_down} months, was making {deferred:.0f} bpd after decay")
    elif wc_now > 60 or (wc_now > 50 and wc_rise > 15):
        if wc_corr > 0.3:
            cat, action = "Water - Coning", "Rate reduction / choke test, then re-evaluate"
            reasons.append(f"WC {wc_now:.0f}% tracks rate (corr {wc_corr:.2f}) - coning signature")
        else:
            cat, action = "Water - Channeling", "PLT + shut-off screening"
            reasons.append(f"WC {wc_now:.0f}%, up {wc_rise:.0f} pts in 12m, corr {wc_corr:.2f} - channeling signature")
    elif (amps_slope > 2 or amps_dev > 15) and drop_pct > 15:
        cat, action = "ESP at Risk", "ESP surveillance, check pump curve operating point"
        reasons.append(f"Amps {amps_dev:+.0f}% vs baseline, slope {amps_slope:.1f} A/month, rate down {drop_pct:.0f}%")
    elif step_drop > 35:
        cat, action = "Sudden Drop - Skin?", "Pressure transient test, then stimulation screening"
        reasons.append(f"Abrupt drop {step_drop:.0f}% in history, sustained")
        if pd.notna(pi):
            reasons.append(f"PI {pi:.2f} bpd/psi")
    else:
        cat, action = "Monitor", "No action"
        reasons.append("Stable decline")
    if deferred > 0 and last_row["Status"] == "Producing":
        reasons.append(f"Deferred ~{deferred:.0f} bpd")
    cost, rec_factor, p_success = ECON[cat]
    p_eff = p_success * (0.98 ** months_down)
    gain_bpd = deferred * rec_factor
    # First-year average from Arps instead of flat 85%
    avg_factor = float(np.mean(arps_forecast(1.0, Di, b, np.arange(1, 13)))) if Di > 0 else 0.85
    annual_value = gain_bpd * 365 * netback * avg_factor
    expected_value = annual_value * p_eff - cost
    payout_days = cost / (gain_bpd * netback) if gain_bpd > 0 and cost > 0 and netback > 0 else 0.0
    rows.append({"Well": well, "Score": round(score, 1), "Category": cat,
                 "Deferred_bpd": round(deferred, 0), "Gain_bpd": round(gain_bpd, 0),
                 "WC_now": round(wc_now, 0), "WC_corr": round(wc_corr, 2),
                 "Decline_pct_m": round(Di * 100, 2), "Arps_b": round(b, 1),
                 "Arps_R2": round(r2, 2),
                 "PI_bpd_psi": round(pi, 2) if pd.notna(pi) else np.nan,
                 "Drop_pct": round(max(drop_pct, step_drop), 0), "Action": action,
                 "Cost_USD": int(cost), "Success_pct": round(p_eff * 100, 0),
                 "Payout_days": round(payout_days, 0),
                 "Expected_Value_USD": round(expected_value, 0),
                 "Reason": "; ".join(reasons)})

rank = pd.DataFrame(rows).sort_values("Expected_Value_USD", ascending=False).reset_index(drop=True)
rank.index += 1
st.dataframe(rank, use_container_width=True)
st.caption("Arps fit on last 36 producing months. Low R2 = decline fit unreliable, treat forecast with caution. "
           "PI shown only where pressure data exists.")
st.download_button("Download Ranking (.csv)", rank.to_csv().encode("utf-8"),
                   "zfield_ranking.csv", "text/csv", use_container_width=True)

# --- Intervention Portfolio ---
st.markdown("### Intervention Portfolio")
budget = st.number_input("Budget ($)", min_value=0.0, value=1000000.0, step=50000.0, format="%.0f")
candidates = rank[(rank["Expected_Value_USD"] > 0) & (rank["Cost_USD"] > 0)].copy()
if len(candidates):
    candidates["EV_per_Dollar"] = candidates["Expected_Value_USD"] / candidates["Cost_USD"]
    candidates = candidates.sort_values("EV_per_Dollar", ascending=False)
selected_rows, spent, gain_used = [], 0.0, 0.0
for _, r in candidates.iterrows():
    if spent + r["Cost_USD"] > budget:
        continue
    if facility_cap > 0 and gain_used + r["Gain_bpd"] > facility_cap:
        continue
    selected_rows.append(r)
    spent += r["Cost_USD"]
    gain_used += r["Gain_bpd"]
portfolio = pd.DataFrame(selected_rows)
haircut = 1 - interference / 100.0
if len(portfolio):
    gain_adj = float(portfolio["Gain_bpd"].sum()) * haircut
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Interventions", len(portfolio))
    c2.metric("Total Cost", f"${spent:,.0f}")
    c3.metric("Expected Gain (adj.)", f"{gain_adj:,.0f} bpd")
    c4.metric("Expected Value", f"${portfolio['Expected_Value_USD'].sum():,.0f}")
    st.dataframe(portfolio[["Well", "Category", "Gain_bpd", "Cost_USD", "Success_pct",
                            "Payout_days", "Expected_Value_USD"]],
                 use_container_width=True, hide_index=True)
    st.caption(f"Gain adjusted for {interference:.0f}% interference haircut"
               + (f"; facility cap {facility_cap:,.0f} bpd applied." if facility_cap > 0 else "."))
    if (portfolio["Payout_days"] < 7).any():
        st.warning("Payout under 7 days: check restart cost and deferred rate assumptions.")
    # Monte Carlo uncertainty
    n_sim = 2000
    sim_ev = np.zeros(n_sim)
    for _, r in portfolio.iterrows():
        gain_sim = rng.lognormal(mean=np.log(max(r["Gain_bpd"], 1)), sigma=0.35, size=n_sim) * haircut
        success = rng.random(n_sim) < (r["Success_pct"] / 100.0)
        price_sim = rng.normal(netback, max(netback * 0.15, 1), n_sim).clip(min=0)
        sim_ev += np.where(success, gain_sim * 365 * price_sim * 0.85, 0) - r["Cost_USD"]
    p10, p50, p90 = np.percentile(sim_ev, [10, 50, 90])
    prob_loss = float((sim_ev < 0).mean() * 100)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("EV P10", f"${p10:,.0f}")
    c2.metric("EV P50", f"${p50:,.0f}")
    c3.metric("EV P90", f"${p90:,.0f}")
    c4.metric("Prob. of Loss", f"{prob_loss:.0f}%")
    st.caption("Monte Carlo: gain lognormal (sigma 0.35), success Bernoulli per well, netback +/-15%. "
               "P10 is the downside case, not the worst case.")
else:
    gain_adj, p10, p50, p90, prob_loss = 0.0, 0.0, 0.0, 0.0, 0.0
    st.info("No interventions fit this budget / facility cap.")

# --- Field Forecast (per-well Arps) ---
st.markdown("### Field Forecast: Do Nothing vs Portfolio")
field_hist = df.groupby("Date")["Oil_Rate_bpd"].sum().reset_index()
future_dates = pd.date_range(field_hist["Date"].max() + pd.offsets.MonthBegin(1), periods=12, freq="MS")
months = np.arange(1, 13)
do_nothing = np.zeros(12)
for well, (q_now, Di, b) in decline_params.items():
    if q_now > 0:
        do_nothing += arps_forecast(q_now, Di, b, months)
med_Di = float(np.median([v[1] for v in decline_params.values()])) if decline_params else 0.01
with_portfolio = do_nothing + gain_adj * np.exp(-med_Di * months)
fig2 = go.Figure()
fig2.add_trace(go.Scatter(x=field_hist["Date"], y=field_hist["Oil_Rate_bpd"],
                          name="History", line=dict(color="#64748B", width=2)))
fig2.add_trace(go.Scatter(x=future_dates, y=do_nothing, name="Do Nothing (Arps sum)",
                          line=dict(color="#DC2626", width=2.5, dash="dash")))
fig2.add_trace(go.Scatter(x=future_dates, y=with_portfolio, name="With Portfolio",
                          line=dict(color="#16A34A", width=2.5)))
fig2.update_layout(title="Field Oil Rate Forecast (12 months)", height=420,
                   template="plotly_white", hovermode="x unified",
                   legend=dict(orientation="h", y=1.12), yaxis_title="Oil Rate (bpd)")
st.plotly_chart(fig2, use_container_width=True)
extra_bbl = float((with_portfolio - do_nothing).sum() * 30.4)
st.info(f"Portfolio adds ~{extra_bbl:,.0f} bbl in year 1 "
        f"(~${extra_bbl * netback:,.0f} at netback, before success probability). "
        f"Do-nothing declines from {field_rate:,.0f} to {do_nothing[-1]:,.0f} bpd in 12 months.")

# --- Executive Report ---
st.markdown("### Executive Report")
cat_counts = rank[rank["Category"] != "Monitor"]["Category"].value_counts()
report = f"""# ZField Executive Report - {field_name}
Date: {date.today().isoformat()} | Prepared by: Eng. Arzaq Al-Tairy

## Field Status
- Wells: {df['Well'].nunique()} ({producing_wells} producing)
- History: {df['Date'].nunique()} months, latest {df['Date'].max().date()}
- Field oil rate (last month): {field_rate:,.0f} bpd
- Data quality issues: {len(issues)}
- Pressure data available: {'yes' if has_pressure else 'no - PI/skin not calculated'}

## Opportunities Found
"""
for cat, n in cat_counts.items():
    report += f"- {cat}: {n} wells\n"
report += f"""
## Recommended Portfolio (Budget ${budget:,.0f})
"""
if len(portfolio):
    report += (f"- Interventions: {len(portfolio)} | Cost: ${spent:,.0f} | "
               f"Expected gain (adj.): {gain_adj:,.0f} bpd | "
               f"Expected value: ${portfolio['Expected_Value_USD'].sum():,.0f}\n"
               f"- Uncertainty (Monte Carlo): P10 ${p10:,.0f} | P50 ${p50:,.0f} | P90 ${p90:,.0f} | "
               f"Probability of loss {prob_loss:.0f}%\n\n")
    report += "| Well | Category | Gain (bpd) | Cost ($) | Success (%) | Payout (days) | Expected Value ($) |\n"
    report += "|---|---|---|---|---|---|---|\n"
    for _, r in portfolio.iterrows():
        report += (f"| {r['Well']} | {r['Category']} | {r['Gain_bpd']:,.0f} | "
                   f"{r['Cost_USD']:,.0f} | {r['Success_pct']:.0f} | {r['Payout_days']:.0f} | {r['Expected_Value_USD']:,.0f} |\n")
else:
    report += "- No interventions fit this budget.\n"
report += f"""
## Forecast
- Per-well Arps decline summed; do-nothing {field_rate:,.0f} to {do_nothing[-1]:,.0f} bpd in 12 months
- Portfolio adds ~{extra_bbl:,.0f} bbl in year 1 before success probability

## Assumptions
- Oil price ${oil_price:.0f}/bbl, opex + transport ${opex:.0f}/bbl, netback ${netback:.0f}/bbl
- Costs: ESP pull ${cost_esp:,.0f}, restart ${cost_restart:,.0f}, shut-off ${cost_shutoff:,.0f}, stimulation ${cost_stim:,.0f}
- Recovery factor and success probability by category; success decays 2%/month while down
- Deferred rate decays 3%/month while a well is down
- First-year average from each well's Arps decline
- Interference haircut {interference:.0f}% on portfolio gain; facility cap {'none' if facility_cap == 0 else f'{facility_cap:,.0f} bpd'}
- Water source from WC-rate correlation: coning vs channeling (screening heuristic)
- Screening level only: confirm with well tests, PLT, and pressure data before execution

Generated by ZField v2.0
"""
with st.expander("Preview Report"):
    st.markdown(report)

html_rows = ""
if len(portfolio):
    for _, r in portfolio.iterrows():
        html_rows += (f"<tr><td>{r['Well']}</td><td>{r['Category']}</td>"
                      f"<td>{r['Gain_bpd']:,.0f}</td><td>${r['Cost_USD']:,.0f}</td>"
                      f"<td>{r['Success_pct']:.0f}%</td><td>{r['Payout_days']:.0f}</td>"
                      f"<td>${r['Expected_Value_USD']:,.0f}</td></tr>")
opp_items = "".join(f"<li>{cat}: {n} wells</li>" for cat, n in cat_counts.items())
html_report = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>ZField Report - {field_name}</title>
<style>
body{{font-family:Arial,sans-serif;margin:40px;color:#0F172A;}}
h1{{color:#1E3A8A;border-bottom:3px solid #1E3A8A;padding-bottom:8px;}}
h2{{color:#1E3A8A;margin-top:28px;}}
table{{border-collapse:collapse;width:100%;}}
th{{background:#0F172A;color:white;padding:10px;text-align:left;}}
td{{border-bottom:1px solid #E2E8F0;padding:9px;}}
tr:nth-child(even) td{{background:#F1F5F9;}}
.meta{{color:#64748B;}} .foot{{margin-top:36px;color:#64748B;font-size:13px;border-top:1px solid #E2E8F0;padding-top:12px;}}
</style></head><body>
<h1>ZField Executive Report - {field_name}</h1>
<p class="meta">Date: {date.today().isoformat()} | Prepared by: Eng. Arzaq Al-Tairy</p>
<h2>Field Status</h2>
<ul><li>Wells: {df['Well'].nunique()} ({producing_wells} producing)</li>
<li>History: {df['Date'].nunique()} months, latest {df['Date'].max().date()}</li>
<li>Field oil rate (last month): {field_rate:,.0f} bpd</li>
<li>Data quality issues: {len(issues)}</li>
<li>Pressure data available: {'yes' if has_pressure else 'no - PI/skin not calculated'}</li></ul>
<h2>Opportunities Found</h2><ul>{opp_items}</ul>
<h2>Recommended Portfolio (Budget ${budget:,.0f})</h2>
<p>Interventions: {len(portfolio)} | Cost: ${spent:,.0f} |
Expected gain (adj.): {gain_adj:,.0f} bpd |
Expected value: ${portfolio['Expected_Value_USD'].sum() if len(portfolio) else 0:,.0f}</p>
<p>Uncertainty: P10 ${p10:,.0f} | P50 ${p50:,.0f} | P90 ${p90:,.0f} | Probability of loss {prob_loss:.0f}%</p>
<table><tr><th>Well</th><th>Category</th><th>Gain (bpd)</th><th>Cost</th><th>Success</th><th>Payout (days)</th><th>Expected Value</th></tr>
{html_rows}</table>
<h2>Forecast</h2>
<ul><li>Per-well Arps decline summed; do-nothing {field_rate:,.0f} to {do_nothing[-1]:,.0f} bpd in 12 months</li>
<li>Portfolio adds ~{extra_bbl:,.0f} bbl in year 1 before success probability</li></ul>
<h2>Assumptions</h2>
<ul><li>Oil price ${oil_price:.0f}/bbl, opex + transport ${opex:.0f}/bbl, netback ${netback:.0f}/bbl</li>
<li>Costs: ESP pull ${cost_esp:,.0f}, restart ${cost_restart:,.0f}, shut-off ${cost_shutoff:,.0f}, stimulation ${cost_stim:,.0f}</li>
<li>Recovery factor and success probability by category; success decays 2%/month while down</li>
<li>Deferred rate decays 3%/month while a well is down</li>
<li>First-year average from each well's Arps decline</li>
<li>Interference haircut {interference:.0f}% on portfolio gain</li>
<li>Water source from WC-rate correlation: coning vs channeling (screening heuristic)</li>
<li>Screening level only: confirm with well tests, PLT, and pressure data before execution</li></ul>
<p class="foot">Generated by ZField v2.0 | Eng. Arzaq Al-Tairy</p>
</body></html>"""
st.download_button("Download Executive Report (.html)", html_report.encode("utf-8"),
                   "zfield_report.html", "text/html", use_container_width=True)

# --- Well Card ---
st.markdown("### Well Card")
selected = st.selectbox("Select Well", rank["Well"].tolist())
info = rank[rank["Well"] == selected].iloc[0]
w = df[df["Well"] == selected].sort_values("Date")
w_last = w.iloc[-1]
prod_w = w[w["Status"] == "Producing"]
prod_wc = prod_w["WaterCut_pct"].dropna()
last_wc = float(prod_wc.iloc[-1]) if len(prod_wc) else np.nan
wc_label = "Water Cut" if w_last["Status"] == "Producing" else "Last WC (before stop)"
rate_now = w_last["Oil_Rate_bpd"]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Category", info["Category"])
c2.metric("Status", str(w_last["Status"]))
c3.metric("Oil Rate", f"{rate_now:,.0f} bpd" if pd.notna(rate_now) else "N/A")
c4.metric(wc_label, f"{last_wc:.0f}%" if pd.notna(last_wc) else "N/A")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Decline", f"{info['Decline_pct_m']:.1f}%/month")
c2.metric("Arps b", f"{info['Arps_b']:.1f}")
c3.metric("Arps R2", f"{info['Arps_R2']:.2f}")
c4.metric("PI (bpd/psi)", f"{info['PI_bpd_psi']:.2f}" if pd.notna(info["PI_bpd_psi"]) else "No pressure data")
st.info(f"**Action:** {info['Action']}  |  **Reason:** {info['Reason']}  |  "
        f"**Deferred:** {info['Deferred_bpd']:.0f} bpd  |  "
        f"**Success:** {info['Success_pct']:.0f}%  |  "
        f"**Expected Value:** ${info['Expected_Value_USD']:,.0f}  |  "
        f"**Payout:** {info['Payout_days']:.0f} days")

show_amps = st.checkbox("Show ESP Amps", value=True)
w_plot = w.copy()
w_plot.loc[w_plot["Status"] != "Producing", ["WaterCut_pct", "ESP_Amps"]] = np.nan
fig = make_subplots(specs=[[{"secondary_y": True}]])
fig.add_trace(go.Scatter(x=w["Date"], y=w["Oil_Rate_bpd"], name="Oil (bpd)",
                         line=dict(color="#1E3A8A", width=2.5)), secondary_y=False)
fig.add_trace(go.Scatter(x=w_plot["Date"], y=w_plot["WaterCut_pct"], name="Water Cut (%)",
                         line=dict(color="#0EA5E9", width=2)), secondary_y=True)
if show_amps and w_plot["ESP_Amps"].notna().any():
    fig.add_trace(go.Scatter(x=w_plot["Date"], y=w_plot["ESP_Amps"], name="ESP Amps",
                             line=dict(color="#F97316", width=1.5, dash="dot")), secondary_y=True)
changes = w[w["Status"] != w["Status"].shift()]
for _, r in changes.iloc[1:].iterrows():
    fig.add_vline(x=r["Date"].timestamp() * 1000, line_dash="dash", line_color="red", opacity=0.6)
    fig.add_annotation(x=r["Date"], y=1.02, yref="paper", text=str(r["Status"]),
                       showarrow=False, font=dict(color="red", size=11))
fig.update_layout(title=f"{selected} - Production History", height=450, template="plotly_white",
                  hovermode="x unified", legend=dict(orientation="h", y=1.12))
fig.update_yaxes(title_text="Oil Rate (bpd)", secondary_y=False)
fig.update_yaxes(title_text="Water Cut (%) / ESP Amps", secondary_y=True)
st.plotly_chart(fig, use_container_width=True)

st.markdown("""
<div style="text-align:center;color:#64748B;font-size:13px;margin-top:30px;border-top:1px solid #E2E8F0;padding-top:14px;">
© 2026 Eng. Arzaq Al-Tairy &nbsp;|&nbsp; ZField v2.0 &nbsp;|&nbsp; Screening tool - confirm with well tests before execution
</div>
""", unsafe_allow_html=True)
