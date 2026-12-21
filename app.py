import datetime
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from google import genai
from google.genai import types

# --- 1. Page Configuration ---
st.set_page_config(
    page_title="HDD Ramp Fin Dimension Monitor",
    page_icon="▪",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- 2. Minimalist Professional CSS ---
st.markdown("""
<style>
    /* Global Typography & Spacing */
    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        color: #0F172A;
    }
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1450px;
    }

    /* Compact Header */
    .app-header {
        margin-bottom: 1.25rem;
        padding-bottom: 0.75rem;
        border-bottom: 1px solid #E2E8F0;
    }
    .app-title {
        font-size: 1.35rem;
        font-weight: 600;
        color: #0F172A;
        letter-spacing: -0.02em;
        margin: 0;
    }
    .app-subtitle {
        font-size: 0.82rem;
        color: #64748B;
        margin-top: 0.2rem;
    }

    /* Section Headings */
    .section-title {
        font-size: 0.95rem;
        font-weight: 600;
        color: #1E293B;
        margin-bottom: 0.6rem;
        letter-spacing: -0.01em;
    }
    .sidebar-section {
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #64748B;
        margin-top: 0.75rem;
        margin-bottom: 0.4rem;
    }

    /* Clean Sidebar */
    [data-testid="stSidebar"] {
        background-color: #F8FAFC;
        border-right: 1px solid #E2E8F0;
    }
    [data-testid="stSidebar"] .block-container {
        padding-top: 1.2rem;
    }

    /* Compact Labels for Inputs */
    label, .stSelectbox label, .stRadio label, .stSlider label, .stTextInput label, .stFileUploader label {
        font-size: 0.8rem !important;
        font-weight: 500 !important;
        color: #334155 !important;
    }

    /* KPI Metric Cards (Prevents Value Truncation) */
    [data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 0.75rem 0.95rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.72rem !important;
        font-weight: 600 !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.25rem !important;
        font-weight: 600 !important;
        color: #0F172A !important;
        font-variant-numeric: tabular-nums;
    }

    /* Minimalist Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 1.5rem;
        border-bottom: 1px solid #E2E8F0;
        margin-top: 0.5rem;
    }
    .stTabs [data-baseweb="tab"] {
        font-size: 0.85rem;
        font-weight: 500;
        color: #64748B;
        padding: 0.5rem 0.25rem;
    }
    .stTabs [aria-selected="true"] {
        color: #0F172A !important;
        font-weight: 600 !important;
    }

    /* Refined Primary Button */
    .stButton > button[kind="primary"] {
        background-color: #0F172A;
        color: #FFFFFF;
        border: 1px solid #0F172A;
        border-radius: 6px;
        font-size: 0.82rem;
        font-weight: 500;
        padding: 0.45rem 1rem;
        transition: all 0.15s ease;
    }
    .stButton > button[kind="primary"]:hover {
        background-color: #1E293B;
        border-color: #1E293B;
    }

    /* Compact Info / Warning Boxes */
    .stAlert {
        font-size: 0.82rem;
        padding: 0.65rem 0.9rem;
        border-radius: 6px;
    }

    /* AI Output Card */
    .ai-card {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1rem 1.15rem;
        font-size: 0.86rem;
        line-height: 1.6;
        color: #1E293B;
        margin-top: 0.75rem;
    }
</style>
""", unsafe_allow_html=True)

# --- 3. Helper: Clean Date String ---
def format_date_value(d_val):
    if pd.isna(d_val):
        return "Unknown Date"
    if isinstance(d_val, (pd.Timestamp, datetime.datetime, datetime.date)):
        return d_val.strftime("%Y-%m-%d")
    s = str(d_val).strip()
    if " 00:00:00" in s:
        s = s.replace(" 00:00:00", "")
    return s

# --- 4. Demo Data Generator ---
def generate_demo_data():
    np.random.seed(42)
    points = [f"B{i}" for i in range(1, 41)]

    nominals = {}
    y_curr = -0.3280
    for i in range(1, 21):
        nominals[f"B{i}"] = round(y_curr, 4)
        y_curr += 0.0435 if i % 2 == 1 else 0.0402

    for i in range(1, 21):
        offset = -0.0085 if i % 2 == 1 else 0.0085
        nominals[f"B{i+20}"] = round(nominals[f"B{i}"] + offset, 4)

    dates = ["2026-10-30", "2026-10-31"]
    cavs = ["Cav 1", "Cav 2"]

    meta_cols = []
    for d in dates:
        for c in cavs:
            for n in [1, 2, 3]:
                meta_cols.append((d, c, str(n)))

    records = []
    for p in points:
        nom = nominals[p]
        row_data = {
            "Point": p,
            "Nominal": nom,
            "Upper_Tol": 0.0015,
            "Lower_Tol": -0.0015
        }
        for idx, (d, c, n) in enumerate(meta_cols):
            noise = np.random.normal(0, 0.00045)
            if d == "2026-10-31" and c == "Cav 1":
                if p == "B12":
                    noise = 0.0018
                elif p == "B32":
                    noise = -0.0017
                elif p in ["B1", "B21"]:
                    noise = -0.0014
            col_key = f"{d} | {c} | n={n} (#{idx+1})"
            row_data[col_key] = round(nom + noise, 5)
        records.append(row_data)

    df_spec = pd.DataFrame(records)[["Point", "Nominal", "Upper_Tol", "Lower_Tol"]]
    sample_meta = [
        {"col_key": f"{d} | {c} | n={n} (#{idx+1})", "Date": d, "Cav": c, "Sample": n}
        for idx, (d, c, n) in enumerate(meta_cols)
    ]
    df_meta = pd.DataFrame(sample_meta)
    df_values = pd.DataFrame(records).set_index("Point")[[m["col_key"] for m in sample_meta]]

    return df_spec, df_values, df_meta

# --- 5. Excel Parser ---
def parse_excel_dimension(uploaded_file):
    raw = pd.read_excel(uploaded_file, header=None)

    header_row_idx = None
    for idx, val in enumerate(raw.iloc[:, 1]):
        if isinstance(val, str) and "nominal" in val.lower():
            header_row_idx = idx
            break

    if header_row_idx is None or header_row_idx < 2:
        raise ValueError("Could not find 'Nominal' header in Column B, or Date/Cavity rows above it are missing.")

    date_row = raw.iloc[header_row_idx - 2, 4:].ffill()
    cav_row = raw.iloc[header_row_idx - 1, 4:].ffill()
    sample_row = raw.iloc[header_row_idx, 4:]

    data_part = raw.iloc[header_row_idx + 1:].copy()
    data_part = data_part[data_part.iloc[:, 0].notna()].copy()
    data_part.iloc[:, 0] = data_part.iloc[:, 0].astype(str).str.strip().str.upper()

    valid_points = [f"B{i}" for i in range(1, 41)]
    data_part = data_part[data_part.iloc[:, 0].isin(valid_points)].copy()

    if data_part.empty:
        raise ValueError("No valid measurement points (B1–B40) found in Column A.")

    df_spec = pd.DataFrame({
        "Point": data_part.iloc[:, 0].values,
        "Nominal": pd.to_numeric(data_part.iloc[:, 1], errors="coerce").values,
        "Upper_Tol": pd.to_numeric(data_part.iloc[:, 2], errors="coerce").values,
        "Lower_Tol": pd.to_numeric(data_part.iloc[:, 3], errors="coerce").values,
    })

    sample_meta = []
    val_dict = {}
    for offset, col_idx in enumerate(range(4, raw.shape[1])):
        col_series = pd.to_numeric(data_part.iloc[:, col_idx], errors="coerce")
        if col_series.isna().all():
            continue

        d_str = format_date_value(date_row.iloc[offset])
        c_val = cav_row.iloc[offset]
        c_str = str(c_val).strip() if pd.notna(c_val) else "Unknown Cav"

        s_val = sample_row.iloc[offset]
        s_str = str(int(s_val)) if isinstance(s_val, (int, float)) and pd.notna(s_val) else str(s_val).strip()

        col_key = f"{d_str} | {c_str} | n={s_str} (Col {col_idx+1})"
        sample_meta.append({"col_key": col_key, "Date": d_str, "Cav": c_str, "Sample": s_str})
        val_dict[col_key] = col_series.values

    df_meta = pd.DataFrame(sample_meta)
    df_values = pd.DataFrame(val_dict, index=df_spec["Point"])

    return df_spec, df_values, df_meta

# --- 6. DWG Fin Profile Plotter ---
def build_fin_drawing(df_analysis, scale_factor=6.0, label_mode="All", fin_range=(1, 10), px_per_fin=180):
    fig = go.Figure()
    pt = df_analysis.set_index("Point").to_dict("index")

    x_tip = 0.0
    x_mid = 0.16
    x_flat = 0.21
    x_recess = 0.36
    x_right = 0.55

    slope_ext_nom = (x_flat - x_tip) / (x_mid - x_tip)
    min_visual_gap = 0.0022

    start_fin, end_fin = fin_range
    fins_geom = {}
    visible_points = set()

    def y_scaled(p_name):
        return pt[p_name]["Nominal"] + (pt[p_name]["Deviation"] * scale_factor)

    for fin_idx in range(start_fin, end_fin + 1):
        p_odd = f"B{2 * fin_idx - 1}"
        p_even = f"B{2 * fin_idx}"
        s_odd = f"B{2 * fin_idx - 1 + 20}"
        s_even = f"B{2 * fin_idx + 20}"

        if not all(k in pt for k in [p_odd, p_even, s_odd, s_even]):
            continue

        visible_points.update([p_odd, p_even, s_odd, s_even])

        ny_tip_odd = pt[p_odd]["Nominal"]
        ny_mid_odd = pt[s_odd]["Nominal"]
        ny_flat_odd = ny_tip_odd + (ny_mid_odd - ny_tip_odd) * slope_ext_nom

        ny_tip_even = pt[p_even]["Nominal"]
        ny_mid_even = pt[s_even]["Nominal"]
        ny_flat_even = ny_tip_even + (ny_mid_even - ny_tip_even) * slope_ext_nom

        ay_tip_odd = y_scaled(p_odd)
        ay_mid_odd = y_scaled(s_odd)
        ay_flat_odd = ny_flat_odd + (pt[s_odd]["Deviation"] * scale_factor)

        ay_tip_even = y_scaled(p_even)
        ay_mid_even = y_scaled(s_even)
        ay_flat_even = ny_flat_even + (pt[s_even]["Deviation"] * scale_factor)

        fins_geom[fin_idx] = {
            "p_odd": p_odd, "p_even": p_even, "s_odd": s_odd, "s_even": s_even,
            "ny_tip_odd": ny_tip_odd, "ny_mid_odd": ny_mid_odd, "ny_flat_odd": ny_flat_odd,
            "ny_tip_even": ny_tip_even, "ny_mid_even": ny_mid_even, "ny_flat_even": ny_flat_even,
            "ay_tip_odd": ay_tip_odd, "ay_mid_odd": ay_mid_odd, "ay_flat_odd": ay_flat_odd,
            "ay_tip_even": ay_tip_even, "ay_mid_even": ay_mid_even, "ay_flat_even": ay_flat_even,
        }

    # Non-Crossing Guard
    sorted_fins = sorted(fins_geom.keys())
    for idx in range(len(sorted_fins) - 1):
        f_low = fins_geom[sorted_fins[idx]]
        f_high = fins_geom[sorted_fins[idx + 1]]

        if f_high["ay_flat_odd"] - f_low["ay_flat_even"] < min_visual_gap:
            mid_y = (f_high["ay_flat_odd"] + f_low["ay_flat_even"]) / 2.0
            f_low["ay_flat_even"] = mid_y - (min_visual_gap / 2.0)
            f_high["ay_flat_odd"] = mid_y + (min_visual_gap / 2.0)

        if f_high["ay_mid_odd"] - f_low["ay_mid_even"] < min_visual_gap:
            mid_y = (f_high["ay_mid_odd"] + f_low["ay_mid_even"]) / 2.0
            f_low["ay_mid_even"] = mid_y - (min_visual_gap / 2.0)
            f_high["ay_mid_odd"] = mid_y + (min_visual_gap / 2.0)

    marker_y_map = {}
    nom_x_all, nom_y_all = [], []
    act_x_all, act_y_all = [], []
    y_coords_visible = []

    for fin_idx in sorted_fins:
        g = fins_geom[fin_idx]
        marker_y_map[g["p_odd"]] = g["ay_tip_odd"]
        marker_y_map[g["p_even"]] = g["ay_tip_even"]
        marker_y_map[g["s_odd"]] = g["ay_mid_odd"]
        marker_y_map[g["s_even"]] = g["ay_mid_even"]

        nx = [x_right, x_flat, x_mid, x_tip, x_recess, x_recess, x_tip, x_mid, x_flat, x_right, None]
        ny = [
            g["ny_flat_odd"], g["ny_flat_odd"], g["ny_mid_odd"], g["ny_tip_odd"],
            g["ny_tip_odd"], g["ny_tip_even"], g["ny_tip_even"], g["ny_mid_even"],
            g["ny_flat_even"], g["ny_flat_even"], None
        ]
        nom_x_all.extend(nx)
        nom_y_all.extend(ny)

        ax = [x_right, x_flat, x_mid, x_tip, x_recess, x_recess, x_tip, x_mid, x_flat, x_right, None]
        ay = [
            g["ay_flat_odd"], g["ay_flat_odd"], g["ay_mid_odd"], g["ay_tip_odd"],
            g["ay_tip_odd"], g["ay_tip_even"], g["ay_tip_even"], g["ay_mid_even"],
            g["ay_flat_even"], g["ay_flat_even"], None
        ]
        act_x_all.extend(ax)
        act_y_all.extend(ay)

        y_coords_visible.extend([y for y in ny + ay if y is not None])

    if y_coords_visible and (min(y_coords_visible) <= 0 <= max(y_coords_visible)):
        fig.add_hline(
            y=0, line_width=1.2, line_color="#16A34A", line_dash="dot",
            annotation_text="Datum B (0.0000)", annotation_position="bottom left",
            annotation_font=dict(color="#15803D", size=10)
        )

    fig.add_trace(go.Scatter(
        x=nom_x_all, y=nom_y_all,
        mode="lines",
        name="Nominal Profile",
        line=dict(color="#CBD5E1", width=1.4, dash="dash"),
        hoverinfo="skip"
    ))

    fig.add_trace(go.Scatter(
        x=act_x_all, y=act_y_all,
        mode="lines",
        name=f"Actual (x{int(scale_factor)})",
        line=dict(color="#2563EB", width=2.0),
        hoverinfo="skip"
    ))

    df_vis = df_analysis[df_analysis["Point"].isin(visible_points)]

    for group_name, statuses, m_size, m_opacity, font_sz, font_col in [
        ("OK", ["OK"], 5.5, 0.85, 9.5, "#475569"),
        ("Warning / NG", ["Warning", "NG"], 8.5, 1.0, 10, "#B91C1C")
    ]:
        sub = df_vis[df_vis["Status"].isin(statuses)]
        if sub.empty:
            continue

        mx, my, mcolors, mtexts, htexts, tpos = [], [], [], [], [], []
        for _, row in sub.iterrows():
            p_name = row["Point"]
            if p_name not in marker_y_map:
                continue
            p_num = int(p_name[1:])
            x_pos = x_tip if p_num <= 20 else x_mid
            y_pos = marker_y_map[p_name]

            color = "#DC2626" if row["Status"] == "NG" else ("#D97706" if row["Status"] == "Warning" else "#16A34A")

            show_this_label = (
                label_mode == "All"
                or (label_mode == "NG / Warning Only" and row["Status"] in ["NG", "Warning"])
            )

            if p_num <= 20:
                pos = "middle left"
                lbl = f"{p_name} " if row["Status"] == "OK" else f"{p_name} ({row['Deviation']:+.4f}) "
            else:
                pos = "bottom right" if (p_num % 2 == 0) else "top right"
                lbl = f" {p_name}" if row["Status"] == "OK" else f" {p_name} ({row['Deviation']:+.4f})"

            mx.append(x_pos)
            my.append(y_pos)
            mcolors.append(color)
            mtexts.append(lbl if show_this_label else "")
            tpos.append(pos)
            htexts.append(
                f"<b>{p_name}</b> [{row['Status']}]<br>"
                f"Nominal: {row['Nominal']:.5f} mm<br>"
                f"Actual: {row['Actual']:.5f} mm<br>"
                f"Deviation: <b>{row['Deviation']:+.5f} mm</b><br>"
                f"Spec: [{row['LSL']:.5f}, {row['USL']:.5f}]"
            )

        fig.add_trace(go.Scatter(
            x=mx, y=my,
            mode="markers+text",
            text=mtexts,
            textposition=tpos,
            textfont=dict(size=font_sz, color=font_col),
            marker=dict(size=m_size, color=mcolors, opacity=m_opacity, line=dict(width=1, color="white")),
            hovertext=htexts,
            hoverinfo="text",
            name=group_name
        ))

    num_shown = end_fin - start_fin + 1
    chart_height = max(420, num_shown * px_per_fin + 70)

    fig.update_layout(
        height=chart_height,
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        margin=dict(l=45, r=20, t=30, b=20),
        font=dict(family="Inter, sans-serif", size=11, color="#334155"),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1, font=dict(size=10.5)),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.18, 0.65]),
        yaxis=dict(
            title="Distance from Datum B (mm)",
            title_font=dict(size=11, color="#64748B"),
            tickfont=dict(size=10, color="#64748B"),
            showgrid=True, gridcolor="#F1F5F9", zeroline=False
        )
    )
    return fig

# --- 7. Deviation Bar Chart ---
def build_deviation_chart(df_analysis):
    fig = go.Figure()
    colors = [
        "#DC2626" if s == "NG" else ("#D97706" if s == "Warning" else "#3B82F6")
        for s in df_analysis["Status"]
    ]

    fig.add_trace(go.Bar(
        x=df_analysis["Point"],
        y=df_analysis["Deviation"],
        marker_color=colors,
        hovertemplate="<b>%{x}</b><br>Deviation: %{y:+.5f} mm<extra></extra>",
        name="Deviation"
    ))

    tol_up = df_analysis["Upper_Tol"].abs().max()
    tol_lo = -df_analysis["Lower_Tol"].abs().max()
    fig.add_hline(y=tol_up, line_dash="dash", line_color="#DC2626", line_width=1.2, annotation_text=f"USL (+{tol_up:.4f})", annotation_font=dict(size=10, color="#DC2626"))
    fig.add_hline(y=tol_lo, line_dash="dash", line_color="#DC2626", line_width=1.2, annotation_text=f"LSL ({tol_lo:.4f})", annotation_font=dict(size=10, color="#DC2626"))
    fig.add_hline(y=0, line_color="#94A3B8", line_width=1)

    fig.update_layout(
        height=380,
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        margin=dict(l=45, r=20, t=30, b=40),
        font=dict(family="Inter, sans-serif", size=11, color="#334155"),
        yaxis_title="Deviation from Nominal (mm)",
        yaxis_title_font=dict(size=11, color="#64748B"),
        xaxis=dict(tickangle=-45, tickfont=dict(size=9.5, color="#475569")),
        yaxis=dict(tickfont=dict(size=10, color="#64748B"), gridcolor="#F1F5F9")
    )
    return fig

# --- 8. Statistical & Conflict Analysis ---
def analyze_points(df_spec, actual_series):
    df = df_spec.copy()
    df["Actual"] = df["Point"].map(actual_series)
    df["Deviation"] = df["Actual"] - df["Nominal"]
    df["USL"] = df["Nominal"] + df["Upper_Tol"].abs()
    df["LSL"] = df["Nominal"] - df["Lower_Tol"].abs()

    def get_status(r):
        if pd.isna(r["Actual"]):
            return "No Data"
        if r["Actual"] > r["USL"] or r["Actual"] < r["LSL"]:
            return "NG"
        tol_half = max(abs(r["Upper_Tol"]), abs(r["Lower_Tol"]), 1e-9)
        if abs(r["Deviation"]) >= 0.8 * tol_half:
            return "Warning"
        return "OK"

    df["Status"] = df.apply(get_status, axis=1)

    pt_dev = df.set_index("Point")["Deviation"].to_dict()
    conflicts = []
    for i in range(1, 21):
        p_corner = f"B{i}"
        p_slope = f"B{i+20}"
        if p_corner in pt_dev and p_slope in pt_dev:
            d_c, d_s = pt_dev[p_corner], pt_dev[p_slope]
            if (d_c * d_s < 0) and (abs(d_c - d_s) >= 0.0010):
                direction = (
                    "Narrower / Steeper"
                    if (i % 2 == 0 and d_c > 0 and d_s < 0) or (i % 2 == 1 and d_c < 0 and d_s > 0)
                    else "Wider / Flatter"
                )
                conflicts.append({
                    "Pair": f"{p_corner} / {p_slope}",
                    "Corner Dev (mm)": round(d_c, 5),
                    "Slope Dev (mm)": round(d_s, 5),
                    "Geometry Effect": direction
                })

    return df, pd.DataFrame(conflicts)

# --- 9. Header ---
st.markdown("""
<div class="app-header">
    <p class="app-title">HDD Ramp Fin Dimension Monitor</p>
    <p class="app-subtitle">Datum B visual profile simulator, tolerance tracking, and AI-assisted geometry diagnostics</p>
</div>
""", unsafe_allow_html=True)

# --- 10. Sidebar Controls ---
with st.sidebar:
    st.markdown('<div class="sidebar-section">1. Data Configuration</div>', unsafe_allow_html=True)
    selected_model = st.selectbox("Model", ["10-Fin Ramp (B1–B40)"])
    data_source = st.radio("Source", ["Upload Excel (.xlsx)", "Demo Dataset"])

    uploaded_file = None
    if data_source == "Upload Excel (.xlsx)":
        uploaded_file = st.file_uploader("Dimension Excel File", type=["xlsx"])

    st.divider()
    st.markdown('<div class="sidebar-section">2. Display Settings</div>', unsafe_allow_html=True)
    scale_factor = st.slider("Exaggeration Scale", min_value=1, max_value=20, value=6, step=1)
    label_mode = st.selectbox("Point Labels", ["All", "NG / Warning Only", "Hidden (Hover)"])
    px_per_fin = st.slider("Height per Fin (px)", min_value=100, max_value=320, value=180, step=20)

    st.divider()
    st.markdown('<div class="sidebar-section">3. AI Engine</div>', unsafe_allow_html=True)
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        api_key = ""

    if not api_key:
        api_key = st.text_input("Gemini API Key", type="password", placeholder="Enter key if not in Secrets")
    else:
        st.caption("API Key loaded from Secrets.")

# --- 11. Load Data ---
df_spec, df_values, df_meta = None, None, None

if data_source == "Demo Dataset":
    df_spec, df_values, df_meta = generate_demo_data()
elif uploaded_file is not None:
    try:
        df_spec, df_values, df_meta = parse_excel_dimension(uploaded_file)
    except Exception as e:
        st.error(f"Failed to parse Excel file: {e}")

if df_spec is None:
    st.info("Upload a Dimension Excel file or switch to Demo Dataset in the sidebar to begin.")
    st.stop()

# --- 12. Filter Bar ---
col_f1, col_f2, col_f3, col_f4 = st.columns([1.1, 1.1, 1.2, 1.6])

with col_f1:
    date_list = df_meta["Date"].unique().tolist()
    sel_date = st.selectbox("Inspection Date", date_list)

meta_by_date = df_meta[df_meta["Date"] == sel_date]
with col_f2:
    cav_list = ["All Cavities"] + meta_by_date["Cav"].unique().tolist()
    sel_cav = st.selectbox("Cavity", cav_list)

if sel_cav != "All Cavities":
    meta_filtered = meta_by_date[meta_by_date["Cav"] == sel_cav]
else:
    meta_filtered = meta_by_date

with col_f3:
    view_mode = st.radio("View Mode", ["Mean", "Individual"], horizontal=True)

with col_f4:
    if view_mode == "Individual":
        sel_sample_col = st.selectbox("Sample (n)", meta_filtered["col_key"].tolist())
        actual_series = df_values[sel_sample_col]
        active_label = sel_sample_col
    else:
        cols_to_avg = meta_filtered["col_key"].tolist()
        actual_series = df_values[cols_to_avg].mean(axis=1)
        active_label = f"Mean — {sel_date} | {sel_cav} (n={len(cols_to_avg)})"
        st.markdown(
            f"<div style='padding-top:26px; font-size:0.8rem; color:#64748B;'>Averaging across <b>{len(cols_to_avg)}</b> sample(s)</div>",
            unsafe_allow_html=True
        )

# Run analysis
df_analysis, df_conflicts = analyze_points(df_spec, actual_series)

# --- 13. KPI Summary Row ---
ng_count = int((df_analysis["Status"] == "NG").sum())
warn_count = int((df_analysis["Status"] == "Warning").sum())
mean_shift = df_analysis["Deviation"].mean()
max_pos = df_analysis["Deviation"].max()
max_neg = df_analysis["Deviation"].min()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Out of Spec (NG)", f"{ng_count} / {len(df_analysis)}")
k2.metric("Warning (≥80% Tol)", f"{warn_count}")
k3.metric("Overall Shift (Datum B)", f"{mean_shift:+.5f} mm")
k4.metric("Max Positive Dev.", f"{max_pos:+.5f} mm")
k5.metric("Max Negative Dev.", f"{max_neg:+.5f} mm")

# --- 14. Main Tabs ---
tab_sim, tab_table, tab_trend = st.tabs([
    "Visual Profile & AI Diagnostics",
    "Measurement Table",
    "Daily Trend"
])

# ================= TAB 1: SIMULATOR + AI =================
with tab_sim:
    left_col, right_col = st.columns([1.45, 1.0], gap="large")

    with left_col:
        st.markdown(f'<div class="section-title">Fin Cross-Section Profile &nbsp;·&nbsp; <span style="font-weight:400; color:#64748B; font-size:0.84rem;">{active_label}</span></div>', unsafe_allow_html=True)

        c_view1, c_view2 = st.columns([1.1, 1.9])
        with c_view1:
            chart_type = st.radio("Chart View", ["DWG Profile", "Deviation Bar"], horizontal=True)
        with c_view2:
            if chart_type == "DWG Profile":
                fin_range = st.slider("Fin Range (1 = Bottom, 10 = Top)", 1, 10, (1, 10))

        if chart_type == "DWG Profile":
            fig_dwg = build_fin_drawing(
                df_analysis,
                scale_factor=scale_factor,
                label_mode=label_mode,
                fin_range=fin_range,
                px_per_fin=px_per_fin
            )
            st.plotly_chart(fig_dwg, use_container_width=True)
        else:
            fig_dev = build_deviation_chart(df_analysis)
            st.plotly_chart(fig_dev, use_container_width=True)

    with right_col:
        st.markdown('<div class="section-title">AI Geometry & Process Diagnostics</div>', unsafe_allow_html=True)

        if not df_conflicts.empty:
            st.warning(f"Detected **{len(df_conflicts)}** corner-vs-slope directional conflict(s):")
            st.dataframe(df_conflicts, use_container_width=True, hide_index=True)

        if st.button("Run AI Diagnostics", type="primary", use_container_width=True):
            if not api_key:
                st.error("Please configure GEMINI_API_KEY in Streamlit Secrets or the sidebar first.")
            else:
                ng_rows = df_analysis[df_analysis["Status"] == "NG"][["Point", "Nominal", "Actual", "Deviation"]]
                warn_rows = df_analysis[df_analysis["Status"] == "Warning"][["Point", "Deviation"]]

                corners = df_analysis[df_analysis["Point"].isin([f"B{i}" for i in range(1, 21)])]
                bottom_avg = corners.head(6)["Deviation"].mean()
                top_avg = corners.tail(6)["Deviation"].mean()

                summary_text = f"""
Dataset: {active_label}
- Overall Mean Shift from Datum B: {mean_shift:+.5f} mm
- Mean Corner Deviation — Bottom Zone (B1–B6): {bottom_avg:+.5f} mm | Top Zone (B15–B20): {top_avg:+.5f} mm
- Out of Spec Points (NG) ({len(ng_rows)}):
{ng_rows.to_string(index=False) if not ng_rows.empty else 'None'}

- Warning Points (>=80% Tolerance) ({len(warn_rows)}):
{warn_rows.to_string(index=False) if not warn_rows.empty else 'None'}

- Corner (B1–B20) vs Slope (B21–B40) Opposing Deviations:
{df_conflicts.to_string(index=False) if not df_conflicts.empty else 'None'}
"""
                prompt = f"""
You are a Senior Quality Engineer specializing in precision plastic injection molding for HDD Ramp components.
Analyze the following Fin dimension measurement summary referenced to Datum B (positive = upward shift, negative = downward shift):
{summary_text}

Provide a concise, executive-ready technical assessment in English with 3 structured sections:
1. **Visual Geometry Summary:** Describe how the actual fin profile deviates from nominal (e.g., uniform datum shift, progressive shrinkage/warpage from bottom to top, or localized fin narrowing/widening).
2. **Critical Points & Risks:** Highlight any NG/Warning points and opposing corner-vs-slope conflicts.
3. **Process / Mold Hypotheses:** Suggest targeted checks (e.g., packing pressure, cooling balance, shrinkage gradient, mold insert wear, or gate-side bias).
"""
                with st.spinner("Analyzing profile geometry..."):
                    try:
                        client = genai.Client(api_key=api_key)
                        resp = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                            config=types.GenerateContentConfig(temperature=0.2)
                        )
                        st.markdown(f'<div class="ai-card">{resp.text}</div>', unsafe_allow_html=True)
                    except Exception as e:
                        st.error(f"AI request failed: {e}")

# ================= TAB 2: TABLE =================
with tab_table:
    st.markdown('<div class="section-title">Full Measurement Data (B1–B40)</div>', unsafe_allow_html=True)

    def highlight_status(val):
        if val == "NG":
            return "background-color: #FEE2E2; color: #991B1B; font-weight: 600;"
        elif val == "Warning":
            return "background-color: #FEF3C7; color: #92400E; font-weight: 600;"
        elif val == "OK":
            return "background-color: #DCFCE7; color: #166534;"
        return ""

    styled_df = df_analysis.style.format({
        "Nominal": "{:.5f}", "Actual": "{:.5f}", "Deviation": "{:+.5f}",
        "Upper_Tol": "{:+.5f}", "Lower_Tol": "{:+.5f}", "USL": "{:.5f}", "LSL": "{:.5f}"
    }).map(highlight_status, subset=["Status"])

    st.dataframe(styled_df, use_container_width=True, height=580, hide_index=True)

# ================= TAB 3: MULTI-DATE TREND =================
with tab_trend:
    st.markdown('<div class="section-title">Daily Mean Deviation Trend</div>', unsafe_allow_html=True)
    sel_points_trend = st.multiselect(
        "Select points to monitor",
        options=df_spec["Point"].tolist(),
        default=["B1", "B12", "B32"]
    )
    if sel_points_trend:
        trend_records = []
        for d in date_list:
            cols_d = df_meta[df_meta["Date"] == d]["col_key"].tolist()
            mean_d = df_values[cols_d].mean(axis=1)
            for p in sel_points_trend:
                nom_p = df_spec.loc[df_spec["Point"] == p, "Nominal"].values[0]
                trend_records.append({
                    "Date": d,
                    "Point": p,
                    "Mean_Deviation": mean_d[p] - nom_p
                })
        df_trend = pd.DataFrame(trend_records)

        fig_trend = go.Figure()
        for p in sel_points_trend:
            sub = df_trend[df_trend["Point"] == p]
            fig_trend.add_trace(go.Scatter(
                x=sub["Date"], y=sub["Mean_Deviation"],
                mode="lines+markers", name=p,
                line=dict(width=2), marker=dict(size=6)
            ))
        fig_trend.add_hline(y=0, line_dash="dash", line_color="#94A3B8", line_width=1)
        fig_trend.update_layout(
            yaxis_title="Mean Deviation from Nominal (mm)",
            xaxis_title="Date",
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            font=dict(family="Inter, sans-serif", size=11, color="#334155"),
            height=420,
            margin=dict(l=45, r=20, t=25, b=40),
            yaxis=dict(gridcolor="#F1F5F9")
        )
        st.plotly_chart(fig_trend, use_container_width=True)
