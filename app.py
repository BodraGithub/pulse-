"""PhonePe Pulse - Geo Visualization Dashboard (Streamlit)
Run:  streamlit run app.py
Put the 6 CSV files in the same folder as app.py, or in a folder called data/.
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="PhonePe Pulse", page_icon="📱", layout="wide")

# ---------------------------------------------------------------- data
DATA = next((p for p in (Path("data"), Path(__file__).parent / "data", Path("."), Path(__file__).parent)
             if (p / "aggregated_transaction.csv").exists()), None)

COORD = {
    "Andaman & Nicobar Islands": (11.7, 92.7), "Andhra Pradesh": (15.9, 79.7), "Arunachal Pradesh": (28.2, 94.7),
    "Assam": (26.2, 92.9), "Bihar": (25.6, 85.6), "Chandigarh": (30.73, 76.78), "Chhattisgarh": (21.3, 81.9),
    "Dadra & Nagar Haveli & Daman & Diu": (20.4, 72.9), "Delhi": (28.65, 77.2), "Goa": (15.3, 74.0),
    "Gujarat": (22.7, 71.6), "Haryana": (29.1, 76.1), "Himachal Pradesh": (31.9, 77.2),
    "Jammu & Kashmir": (33.6, 75.0), "Jharkhand": (23.6, 85.3), "Karnataka": (14.8, 75.7), "Kerala": (10.5, 76.3),
    "Ladakh": (34.4, 77.6), "Lakshadweep": (10.6, 72.6), "Madhya Pradesh": (23.5, 78.0),
    "Maharashtra": (19.5, 76.0), "Manipur": (24.7, 93.9), "Meghalaya": (25.5, 91.4), "Mizoram": (23.3, 92.8),
    "Nagaland": (26.1, 94.5), "Odisha": (20.5, 84.4), "Puducherry": (11.9, 79.8), "Punjab": (30.9, 75.4),
    "Rajasthan": (26.6, 74.2), "Sikkim": (27.5, 88.5), "Tamil Nadu": (11.0, 78.4), "Telangana": (17.9, 79.0),
    "Tripura": (23.8, 91.7), "Uttar Pradesh": (27.0, 80.9), "Uttarakhand": (30.1, 79.2), "West Bengal": (23.0, 87.9),
}


def pretty(s: pd.Series) -> pd.Series:
    return s.str.replace("-&-", " & ", regex=False).str.replace("-", " ", regex=False).str.title().str.replace(
        " & ", " & ", regex=False)


@st.cache_data
def load():
    at = pd.read_csv(DATA / "aggregated_transaction.csv")
    au = pd.read_csv(DATA / "aggregated_user.csv")
    mt = pd.read_csv(DATA / "map_transaction.csv")
    mu = pd.read_csv(DATA / "map_user.csv")
    for d in (at, au, mt, mu):
        d.drop(columns=[c for c in d.columns if c.startswith("Unnamed")], inplace=True)
        d["states"] = pretty(d["states"])
        d["period"] = d["year"] * 10 + d["quarter"]
    for d in (mt, mu):
        d["district"] = d["district"].str.replace(" district", "", regex=False).str.title()
    dist = mt.merge(mu, on=["states", "year", "quarter", "district", "period"], how="outer").fillna(0)
    us = mu.groupby(["states", "year", "quarter", "period"], as_index=False)["registered_user_counts"].sum()
    return at, au, dist, us


if DATA is None:
    st.error("CSV files not found. Put the 6 CSVs next to app.py or inside a folder named data/.")
    st.stop()

at, au, dist, us = load()
YEARS = sorted(at["year"].unique())
FIRST, LAST = YEARS[0], YEARS[-1]
STATES = sorted(at["states"].unique())
TYPES = sorted(at["trans_type"].unique())
BRANDS = sorted(au["brand"].unique())

METRICS = {
    "count": "Transactions (count)", "amount": "Transaction amount (₹)", "avg": "Avg. transaction value (₹)",
    "users": "Registered users", "tpu": "Transactions per user", "growth": "YoY growth in amount (%)",
}


def fc(v):
    v = float(v)
    return f"{v/1e9:.2f} B" if v >= 1e9 else f"{v/1e6:.2f} M" if v >= 1e6 else f"{v/1e3:.1f} K" if v >= 1e3 else f"{v:.0f}"


def fa(v):
    v = float(v)
    return f"₹{v/1e12:.2f} L Cr" if v >= 1e12 else f"₹{v/1e7:.1f} Cr" if v >= 1e7 else f"₹{v/1e5:.1f} L"


def fmt(metric, v):
    if pd.isna(v):
        return "n/a"
    return {"count": fc, "amount": fa, "users": fc, "avg": lambda x: f"₹{x:,.0f}",
            "tpu": lambda x: f"{x:.1f}", "growth": lambda x: f"{x:+.1f}%"}[metric](v)


# ---------------------------------------------------------------- sidebar: 12 dropdowns
sb = st.sidebar
sb.title("Filters")
metric = sb.selectbox("1. Metric", list(METRICS), format_func=METRICS.get)
year = sb.selectbox("2. Year", ["All"] + YEARS, index=len(YEARS))
quarter = sb.selectbox("3. Quarter", ["All", 1, 2, 3, 4])
state = sb.selectbox("4. State / UT", ["All India"] + STATES)
ttype = sb.selectbox("5. Transaction type", ["All"] + TYPES)
brand = sb.selectbox("6. Device brand (highlight)", ["All"] + BRANDS)
rank_states = sb.selectbox("7. Rank states by", ["count", "amount", "users"], format_func=METRICS.get)
rank_dist = sb.selectbox("8. Rank districts by", ["count", "amount", "users"], format_func=METRICS.get)
topn = sb.selectbox("9. Top N", [5, 8, 10, 15, 20], index=2)
trend_view = sb.selectbox("10. Trend granularity", ["Quarterly", "Yearly"])
growth_basis = sb.selectbox("11. Growth basis", ["Year-over-year", "Quarter-over-quarter"])
sort_order = sb.selectbox("12. Sort order", ["Highest first", "Lowest first"])
ascending = sort_order == "Lowest first"


# ---------------------------------------------------------------- helpers
def period_mask(df, y=None, q=None):
    y = year if y is None else y
    q = quarter if q is None else q
    m = pd.Series(True, index=df.index)
    if y != "All":
        m &= df["year"] == y
    if q != "All":
        m &= df["quarter"] == q
    return m


def latest_period(y=None, q=None):
    p = at.loc[period_mask(at, y, q), "period"]
    return int(p.max()) if len(p) else None


def state_table(y=None, q=None, t=None):
    """One row per state with all metrics for the chosen period / type."""
    t = ttype if t is None else t
    tf = at[period_mask(at, y, q)]
    if t != "All":
        tf = tf[tf["trans_type"] == t]
    g = tf.groupby("states").agg(count=("trans_counts", "sum"), amount=("amount", "sum"))
    k = latest_period(y, q)
    u = us[us["period"] == k].set_index("states")["registered_user_counts"].rename("users")
    g = g.join(u).reindex(STATES).fillna(0)
    g["avg"] = g["amount"] / g["count"].replace(0, float("nan"))
    g["tpu"] = g["count"] / g["users"].replace(0, float("nan"))
    return g


def with_growth(g):
    ey = LAST if year == "All" else int(year)
    if ey - 1 < FIRST:
        g["growth"] = float("nan")
    else:
        a1 = state_table(ey, quarter)["amount"]
        a0 = state_table(ey - 1, quarter)["amount"]
        g["growth"] = (a1 / a0.replace(0, float("nan")) - 1) * 100
    return g


def scope(g):
    return g if state == "All India" else g.loc[[state]]


def cagr(s=None):
    s = state if s is None else s
    out = []
    for y in (FIRST, LAST):
        d = at[period_mask(at, y, quarter)]
        if ttype != "All":
            d = d[d["trans_type"] == ttype]
        if s != "All India":
            d = d[d["states"] == s]
        out.append(d["amount"].sum())
    return ((out[1] / out[0]) ** (1 / (LAST - FIRST)) - 1) * 100 if out[0] > 0 else None


# ---------------------------------------------------------------- compute
st_tbl = with_growth(state_table())
sc = scope(st_tbl)
c, a, u = sc["count"].sum(), sc["amount"].sum(), sc["users"].sum()
yoy = None
if not sc["growth"].isna().all():
    ey = LAST if year == "All" else int(year)
    a1 = scope(state_table(ey, quarter))["amount"].sum()
    a0 = scope(state_table(ey - 1, quarter))["amount"].sum()
    yoy = (a1 / a0 - 1) * 100 if a0 else None
cg = cagr()

st.title("📱 PhonePe Pulse – Geo Visualization Dashboard")
st.caption(f"{year if year != 'All' else 'All years'} · {'Q'+str(quarter) if quarter != 'All' else 'all quarters'} · "
           f"{state} · {ttype if ttype != 'All' else 'all transaction types'}")

k = st.columns(7)
k[0].metric("Transactions", fc(c))
k[1].metric("Amount", fa(a))
k[2].metric("Avg. ticket", f"₹{a/c:,.0f}" if c else "n/a")
k[3].metric("Registered users", fc(u))
k[4].metric("Txns per user", f"{c/u:.1f}" if u else "n/a")
k[5].metric("YoY growth (amount)", f"{yoy:+.1f}%" if yoy is not None else "n/a")
k[6].metric(f"CAGR {FIRST}→{LAST}", f"{cg:+.1f}%" if cg is not None else "n/a")

# ---------------------------------------------------------------- map + trend
left, right = st.columns([5, 7])

with left:
    st.subheader(f"Geo map – {METRICS[metric]}")
    m = st_tbl[[metric]].copy()
    m[metric] = pd.to_numeric(m[metric], errors="coerce")
    m["state"] = m.index
    m["lat"] = m["state"].map(lambda s: COORD[s][0])
    m["lon"] = m["state"].map(lambda s: COORD[s][1])
    m["size"] = m[metric].abs().fillna(0) + 1e-9
    m["label"] = m[metric].map(lambda v: fmt(metric, v))
    fig = px.scatter_geo(m, lat="lat", lon="lon", size="size", color=metric, hover_name="state",
                         hover_data={"label": True, "lat": False, "lon": False, "size": False, metric: False},
                         size_max=45, color_continuous_scale="Purples" if metric != "growth" else "RdYlGn")
    fig.update_geos(lataxis_range=[6, 37], lonaxis_range=[67, 98], showcountries=True, countrycolor="#999",
                    showland=True, landcolor="#f5f0fa", showocean=False, projection_type="mercator")
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=0, b=0), coloraxis_colorbar=dict(title=""))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Bubble size and colour show the selected metric. Pick a state in the sidebar to drill down.")

with right:
    base = "amount" if metric == "growth" else metric
    st.subheader(f"Trend – {METRICS[base]}")
    tf = at.copy()
    if state != "All India":
        tf = tf[tf["states"] == state]
    if ttype != "All":
        tf = tf[tf["trans_type"] == ttype]
    uf = us if state == "All India" else us[us["states"] == state]
    if trend_view == "Quarterly":
        keys = ["year", "quarter"]
        fl = tf.groupby(keys, as_index=False).agg(count=("trans_counts", "sum"), amount=("amount", "sum"))
        uu = uf.groupby(keys, as_index=False)["registered_user_counts"].sum().rename(
            columns={"registered_user_counts": "users"})
        tr = fl.merge(uu, on=keys, how="left")
        tr["label"] = tr["year"].astype(str) + " Q" + tr["quarter"].astype(str)
        lag = 4 if growth_basis == "Year-over-year" else 1
    else:
        tf2 = tf if quarter == "All" else tf[tf["quarter"] == quarter]
        fl = tf2.groupby("year", as_index=False).agg(count=("trans_counts", "sum"), amount=("amount", "sum"))
        qq = 4 if quarter == "All" else quarter
        uu = uf[uf["quarter"] == qq].groupby("year", as_index=False)["registered_user_counts"].sum().rename(
            columns={"registered_user_counts": "users"})
        tr = fl.merge(uu, on="year", how="left")
        tr["label"] = tr["year"].astype(str)
        lag = 1
    tr["avg"] = tr["amount"] / tr["count"]
    tr["tpu"] = tr["count"] / tr["users"]
    f1 = px.area(tr, x="label", y=base, markers=True, color_discrete_sequence=["#5f259f"])
    f1.update_layout(height=270, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="", yaxis_title="")
    st.plotly_chart(f1, use_container_width=True)
    tr["growth_pct"] = tr[base].pct_change(lag) * 100
    st.subheader(f"Growth rate ({'YoY' if lag == 4 or trend_view == 'Yearly' else 'QoQ'})")
    f2 = px.bar(tr.dropna(subset=["growth_pct"]), x="label", y="growth_pct",
                color=tr.dropna(subset=["growth_pct"])["growth_pct"] >= 0,
                color_discrete_map={True: "#3d9b8f", False: "#d6453d"})
    f2.update_layout(height=220, margin=dict(l=0, r=0, t=10, b=0), showlegend=False, xaxis_title="",
                     yaxis_title="%")
    st.plotly_chart(f2, use_container_width=True)

# ---------------------------------------------------------------- mix / top states / top districts
c1, c2, c3 = st.columns(3)

with c1:
    st.subheader("Transaction type mix")
    mf = at[period_mask(at)]
    if state != "All India":
        mf = mf[mf["states"] == state]
    mx = mf.groupby("trans_type", as_index=False)[["trans_counts", "amount"]].sum()
    col = "amount" if base == "amount" else "trans_counts"
    st.plotly_chart(px.pie(mx, names="trans_type", values=col, hole=0.5,
                           color_discrete_sequence=px.colors.sequential.Purples_r).update_layout(
        height=330, margin=dict(l=0, r=0, t=10, b=0)), use_container_width=True)

with c2:
    st.subheader(f"Top states – by {METRICS[rank_states].lower()}")
    ts = st_tbl[rank_states].astype(float).sort_values(ascending=ascending).head(topn).reset_index()
    ts.columns = ["state", "value"]
    ts["sel"] = ts["state"] == state
    st.plotly_chart(px.bar(ts.iloc[::-1], x="value", y="state", orientation="h", color="sel",
                           color_discrete_map={True: "#f2b134", False: "#5f259f"}).update_layout(
        height=330, margin=dict(l=0, r=0, t=10, b=0), showlegend=False, xaxis_title="", yaxis_title=""),
        use_container_width=True)

with c3:
    st.subheader(f"Top districts – {'India' if state == 'All India' else state}")
    d = dist[period_mask(dist)]
    if state != "All India":
        d = d[d["states"] == state]
    k_ = latest_period()
    flow = d.groupby(["states", "district"], as_index=False)[["trans_counts", "amount"]].sum()
    usr = d[d["period"] == k_].groupby(["states", "district"], as_index=False)["registered_user_counts"].sum()
    dd = flow.merge(usr, on=["states", "district"], how="left").fillna(0)
    dd = dd.rename(columns={"trans_counts": "count", "registered_user_counts": "users"})
    dd["name"] = dd["district"] if state != "All India" else dd["district"] + " (" + dd["states"].str[:3] + ")"
    dd = dd.sort_values(rank_dist, ascending=ascending).head(topn)
    st.plotly_chart(px.bar(dd.iloc[::-1], x=rank_dist, y="name", orientation="h",
                           color_discrete_sequence=["#8a56d6"]).update_layout(
        height=330, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="", yaxis_title=""), use_container_width=True)

# ---------------------------------------------------------------- brands + insights
b1, b2 = st.columns(2)

with b1:
    st.subheader("Mobile brand share of users")
    bf = au[au["period"] == latest_period()]
    if state != "All India":
        bf = bf[bf["states"] == state]
    bs = bf.groupby("brand", as_index=False)["user_counts"].sum()
    bs["share"] = bs["user_counts"] / bs["user_counts"].sum() * 100
    bs = bs.sort_values("share", ascending=False)
    bs["hl"] = (bs["brand"] == brand) | (brand == "All")
    st.plotly_chart(px.bar(bs, x="brand", y="share", color="hl",
                           color_discrete_map={True: "#5f259f", False: "#cbb5e8"}).update_layout(
        height=360, margin=dict(l=0, r=0, t=10, b=0), showlegend=False, xaxis_title="", yaxis_title="% of users"),
        use_container_width=True)

with b2:
    st.subheader("Insights")
    ins = []
    if state == "All India" and st_tbl["amount"].sum() > 0:
        top = st_tbl["amount"].sort_values(ascending=False)
        ins.append(f"**{top.index[0]}** leads by amount with {top.iloc[0]/top.sum()*100:.1f}% of the national total; "
                   f"the top 5 states hold {top.head(5).sum()/top.sum()*100:.1f}%.")
        fg = {s: cagr(s) for s in STATES}
        fg = sorted(((s, v) for s, v in fg.items() if v is not None and
                     at[(at.states == s) & (at.year == FIRST)]["amount"].sum() > 1e7), key=lambda x: -x[1])[:3]
        if fg:
            ins.append("Fastest compound growth in amount since " + str(FIRST) + ": " +
                       ", ".join(f"**{s}** ({v:+.0f}%/yr)" for s, v in fg) + ".")
    if cg is not None:
        ins.append(f"Amount for this selection grew at a **{cg:.1f}% CAGR** from {FIRST} to {LAST}.")
    if ttype == "All" and len(mx):
        t0 = mx.sort_values("trans_counts", ascending=False).iloc[0]
        ins.append(f"**{t0['trans_type']}** is the biggest category by count "
                   f"({t0['trans_counts']/mx['trans_counts'].sum()*100:.1f}% of transactions).")
    if len(bs) > 1:
        ins.append(f"**{bs.iloc[0]['brand']}** is the most common device brand ({bs.iloc[0]['share']:.1f}% of users), "
                   f"followed by {bs.iloc[1]['brand']} ({bs.iloc[1]['share']:.1f}%).")
    if yoy is not None:
        ins.append(f"Year-over-year amount growth for this selection is **{yoy:+.1f}%**.")
    st.markdown("\n".join(f"- {x}" for x in ins) or "No data for this selection.")
    st.caption("Registered users are cumulative, so a period uses its latest quarter. "
               "Transactions and amounts are summed.")

# ---------------------------------------------------------------- leaderboard
st.subheader("State leaderboard")
lb = st_tbl.copy().sort_values("amount", ascending=False)
lb.insert(0, "Rank", range(1, len(lb) + 1))
lb = lb.rename(columns={"count": "Transactions", "amount": "Amount (₹)", "users": "Users", "avg": "Avg ticket (₹)",
                        "growth": "YoY %"})[["Rank", "Transactions", "Amount (₹)", "Users", "Avg ticket (₹)", "YoY %"]]
st.dataframe(lb.apply(pd.to_numeric, errors="coerce").round(1), use_container_width=True, height=420)
