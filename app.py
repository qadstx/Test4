import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from google import genai
from google.genai import types

# --- 1. ตั้งค่าหน้าเว็บ ---
st.set_page_config(
    page_title="HDD Ramp Fin Dimension Monitor & AI Simulator",
    page_icon="📐",
    layout="wide"
)

# --- 2. ฟังก์ชันสร้างข้อมูลจำลอง (สำหรับทดสอบก่อนอัปโหลดไฟล์จริง) ---
def generate_demo_data():
    np.random.seed(42)
    points = [f"B{i}" for i in range(1, 41)]

    # สร้างค่า Nominal จำลองให้คล้ายโครงสร้างจริง (B8/B9 คร่อม Datum B = 0)
    nominals = {}
    y_curr = -0.3280
    for i in range(1, 21):
        nominals[f"B{i}"] = round(y_curr, 4)
        y_curr += 0.0435 if i % 2 == 1 else 0.0402

    # B21-B40 เป็นจุดวัดบนทางลาด (เลขคี่ลาดลง, เลขคู่ลาดขึ้น)
    for i in range(1, 21):
        offset = -0.0085 if i % 2 == 1 else 0.0085
        nominals[f"B{i+20}"] = round(nominals[f"B{i}"] + offset, 4)

    dates = ["30-Oct-26", "31-Oct-26"]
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
            # จำลองเคสขัดแย้งที่ B12 (ขึ้น) กับ B32 (ลง) ในวันที่ 31-Oct-26 Cav 1
            if d == "31-Oct-26" and c == "Cav 1":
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

    sample_meta = []
    for idx, (d, c, n) in enumerate(meta_cols):
        col_key = f"{d} | {c} | n={n} (#{idx+1})"
        sample_meta.append({"col_key": col_key, "Date": d, "Cav": c, "Sample": n})
    df_meta = pd.DataFrame(sample_meta)
    df_values = pd.DataFrame(records).set_index("Point")[[m["col_key"] for m in sample_meta]]

    return df_spec, df_values, df_meta

# --- 3. ฟังก์ชันอ่านไฟล์ Excel ---
def parse_excel_dimension(uploaded_file):
    raw = pd.read_excel(uploaded_file, header=None)

    header_row_idx = None
    for idx, val in enumerate(raw.iloc[:, 1]):
        if isinstance(val, str) and "nominal" in val.lower():
            header_row_idx = idx
            break

    if header_row_idx is None or header_row_idx < 2:
        raise ValueError("ไม่พบหัวตาราง 'Nominal' ในคอลัมน์ B หรือโครงสร้างแถวบน (Date / Cav) ไม่ครบตามรูปแบบ")

    date_row = raw.iloc[header_row_idx - 2, 4:].ffill()
    cav_row = raw.iloc[header_row_idx - 1, 4:].ffill()
    sample_row = raw.iloc[header_row_idx, 4:]

    data_part = raw.iloc[header_row_idx + 1:].copy()
    data_part = data_part[data_part.iloc[:, 0].notna()].copy()
    data_part.iloc[:, 0] = data_part.iloc[:, 0].astype(str).str.strip().str.upper()

    valid_points = [f"B{i}" for i in range(1, 41)]
    data_part = data_part[data_part.iloc[:, 0].isin(valid_points)].copy()

    if data_part.empty:
        raise ValueError("ไม่พบชื่อพ้อยวัด B1 - B40 ในคอลัมน์ A")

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

        d_val = date_row.iloc[offset]
        if isinstance(d_val, pd.Timestamp):
            d_str = d_val.strftime("%d-%b-%y")
        else:
            d_str = str(d_val).strip() if pd.notna(d_val) else "Unknown Date"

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

# --- 4. ฟังก์ชันวาดรูปจำลอง DWG (ป้องกันเส้นซ้อนกัน + แสดงชื่อพ้อย B1-B40 ครบ) ---
def build_fin_drawing(df_analysis, scale_factor=6.0, label_mode="ทั้งหมด", fin_range=(1, 10)):
    fig = go.Figure()
    pt = df_analysis.set_index("Point").to_dict("index")

    # พิกัดแกน X: B1-B20 ที่ x_tip, B21-B40 บนทางลาดที่ x_mid
    x_tip = 0.0
    x_mid = 0.16
    x_flat = 0.21
    x_recess = 0.36
    x_right = 0.55

    slope_ext_nom = (x_flat - x_tip) / (x_mid - x_tip)
    min_visual_gap = 0.0022  # ระยะห่างขั้นต่ำกันเส้น Fin ที่ติดกันซ้อน/ไขว้กัน

    start_fin, end_fin = fin_range
    fins_geom = {}
    visible_points = set()

    def y_scaled(p_name):
        return pt[p_name]["Nominal"] + (pt[p_name]["Deviation"] * scale_factor)

    # คำนวณพิกัดของแต่ละ Fin ก่อน
    for fin_idx in range(start_fin, end_fin + 1):
        p_odd = f"B{2 * fin_idx - 1}"
        p_even = f"B{2 * fin_idx}"
        s_odd = f"B{2 * fin_idx - 1 + 20}"
        s_even = f"B{2 * fin_idx + 20}"

        if not all(k in pt for k in [p_odd, p_even, s_odd, s_even]):
            continue

        visible_points.update([p_odd, p_even, s_odd, s_even])

        # Nominal
        ny_tip_odd = pt[p_odd]["Nominal"]
        ny_mid_odd = pt[s_odd]["Nominal"]
        ny_flat_odd = ny_tip_odd + (ny_mid_odd - ny_tip_odd) * slope_ext_nom

        ny_tip_even = pt[p_even]["Nominal"]
        ny_mid_even = pt[s_even]["Nominal"]
        ny_flat_even = ny_tip_even + (ny_mid_even - ny_tip_even) * slope_ext_nom

        # Actual (เลื่อนระดับ flat ตามความเบี้ยวของพ้อยทางลาดโดยตรง ไม่คูณขยายซ้ำ)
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

    # --- Non-Crossing Guard: ป้องกันเส้น Fin ล่างกับ Fin บนซ้อนหรือไขว้กัน ---
    sorted_fins = sorted(fins_geom.keys())
    for idx in range(len(sorted_fins) - 1):
        f_low = fins_geom[sorted_fins[idx]]
        f_high = fins_geom[sorted_fins[idx + 1]]

        # เช็กขอบเส้นแนวนอน (flat)
        if f_high["ay_flat_odd"] - f_low["ay_flat_even"] < min_visual_gap:
            mid_y = (f_high["ay_flat_odd"] + f_low["ay_flat_even"]) / 2.0
            f_low["ay_flat_even"] = mid_y - (min_visual_gap / 2.0)
            f_high["ay_flat_odd"] = mid_y + (min_visual_gap / 2.0)

        # เช็กจุดบนทางลาด (mid)
        if f_high["ay_mid_odd"] - f_low["ay_mid_even"] < min_visual_gap:
            mid_y = (f_high["ay_mid_odd"] + f_low["ay_mid_even"]) / 2.0
            f_low["ay_mid_even"] = mid_y - (min_visual_gap / 2.0)
            f_high["ay_mid_odd"] = mid_y + (min_visual_gap / 2.0)

    # เก็บพิกัดจุดที่ผ่าน Non-Crossing Guard แล้วสำหรับวาง Marker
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

    # 1. วาดเส้น Datum B (เฉพาะเมื่ออยู่ในช่วงที่ซูม)
    if y_coords_visible and (min(y_coords_visible) <= 0 <= max(y_coords_visible)):
        fig.add_hline(
            y=0, line_width=1.5, line_color="#16A34A", line_dash="dot",
            annotation_text="Datum B (0.0000)", annotation_position="bottom left",
            annotation_font=dict(color="#16A34A", size=11)
        )

    # 2. วาดเส้น Nominal (เส้นประสีเทา)
    fig.add_trace(go.Scatter(
        x=nom_x_all, y=nom_y_all,
        mode="lines",
        name="Nominal (Normal)",
        line=dict(color="#CBD5E1", width=1.5, dash="dash"),
        hoverinfo="skip"
    ))

    # 3. วาดเส้น Actual (เส้นทึบสีน้ำเงิน)
    fig.add_trace(go.Scatter(
        x=act_x_all, y=act_y_all,
        mode="lines",
        name=f"Actual (Scale x{int(scale_factor)})",
        line=dict(color="#2563EB", width=2.2),
        hoverinfo="skip"
    ))

    # 4. วางจุด Marker + ชื่อพ้อย B1-B40
    df_vis = df_analysis[df_analysis["Point"].isin(visible_points)]

    for group_name, statuses, m_size, m_opacity, font_sz, font_col in [
        ("OK", ["OK"], 6, 0.8, 9, "#475569"),
        ("Warning / NG", ["Warning", "NG"], 9, 1.0, 10, "#B91C1C")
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
                label_mode == "ทั้งหมด"
                or (label_mode == "เฉพาะ NG / Warning" and row["Status"] in ["NG", "Warning"])
            )

            if p_num <= 20:
                pos = "middle left"
                lbl = f"{p_name} " if row["Status"] == "OK" else f"{p_name} ({row['Deviation']:+.4f}) "
            else:
                # วางชื่อหนีออกจากช่องแคบระหว่าง Fin: เลขคี่อยู่บนขวา, เลขคู่อยู่ล่างขวา
                pos = "bottom right" if (p_num % 2 == 0) else "top right"
                lbl = f" {p_name}" if row["Status"] == "OK" else f" {p_name} ({row['Deviation']:+.4f})"

            mx.append(x_pos)
            my.append(y_pos)
            mcolors.append(color)
            mtexts.append(lbl if show_this_label else "")
            tpos.append(pos)
            htexts.append(
                f"<b>{p_name}</b> [{row['Status']}]<br>"
                f"Nominal: {row['Nominal']:.5f}<br>"
                f"Actual: {row['Actual']:.5f}<br>"
                f"Deviation: <b>{row['Deviation']:+.5f}</b><br>"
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
    chart_height = 580 if num_shown <= 4 else 880

    fig.update_layout(
        height=chart_height,
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        margin=dict(l=40, r=20, t=35, b=25),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.18, 0.65]),
        yaxis=dict(title="Distance from Datum B (mm)", showgrid=True, gridcolor="#F8FAFC", zeroline=False)
    )
    return fig

# --- 4.1 ฟังก์ชันกราฟแท่ง Deviation 40 พ้อย ---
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
    fig.add_hline(y=tol_up, line_dash="dash", line_color="#DC2626", annotation_text=f"Upper Tol (+{tol_up:.4f})")
    fig.add_hline(y=tol_lo, line_dash="dash", line_color="#DC2626", annotation_text=f"Lower Tol ({tol_lo:.4f})")
    fig.add_hline(y=0, line_color="#64748B", line_width=1)

    fig.update_layout(
        height=380,
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        margin=dict(l=40, r=20, t=30, b=40),
        yaxis_title="Deviation from Nominal (mm)",
        xaxis=dict(tickangle=-45, tickfont=dict(size=10))
    )
    return fig

# --- 5. ฟังก์ชันคำนวณสถิติและหาคู่ Fin ที่ขัดแย้งกัน ---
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
                    "แคบ/แหลมขึ้น"
                    if (i % 2 == 0 and d_c > 0 and d_s < 0) or (i % 2 == 1 and d_c < 0 and d_s > 0)
                    else "บาน/กว้างขึ้น"
                )
                conflicts.append({
                    "Pair": f"{p_corner} vs {p_slope}",
                    "Corner_Dev": round(d_c, 5),
                    "Slope_Dev": round(d_s, 5),
                    "Shape_Effect": direction
                })

    return df, pd.DataFrame(conflicts)

# --- 6. ส่วนหัวและ Sidebar ---
st.title("📐 HDD Ramp Fin Dimension Monitor & AI Simulator")
st.caption("ระบบจำลองรูปทรงหน้าตัด Fin เปรียบเทียบกับ Nominal จาก Datum B พร้อมวิเคราะห์ความเบี้ยวด้วย AI")

with st.sidebar:
    st.header("1. ตั้งค่าและนำเข้าข้อมูล")
    selected_model = st.selectbox("เลือก Model", ["10-Fin Ramp (B1–B40)"])

    data_source = st.radio("แหล่งข้อมูล", ["อัปโหลดไฟล์ Excel (.xlsx)", "ใช้ข้อมูลจำลอง (Demo)"])

    uploaded_file = None
    if data_source == "อัปโหลดไฟล์ Excel (.xlsx)":
        uploaded_file = st.file_uploader("อัปโหลดไฟล์ Dimension Excel", type=["xlsx"])

    st.divider()
    st.header("2. ตั้งค่าการแสดงผล DWG")
    scale_factor = st.slider("ตัวคูณขยายความเบี้ยว (Scale)", min_value=1, max_value=20, value=6, step=1)
    label_mode = st.selectbox("การแสดงชื่อพ้อย", ["ทั้งหมด", "เฉพาะ NG / Warning", "ซ่อน (ดูผ่าน Hover)"])

    st.divider()
    st.header("3. ตั้งค่า AI (Gemini API)")
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        api_key = ""

    if not api_key:
        api_key = st.text_input("Gemini API Key (ถ้ายังไม่ได้ใส่ใน Secrets)", type="password")

# --- 7. โหลดข้อมูล ---
df_spec, df_values, df_meta = None, None, None

if data_source == "ใช้ข้อมูลจำลอง (Demo)":
    df_spec, df_values, df_meta = generate_demo_data()
elif uploaded_file is not None:
    try:
        df_spec, df_values, df_meta = parse_excel_dimension(uploaded_file)
    except Exception as e:
        st.error(f"อ่านไฟล์ไม่สำเร็จ: {e}")

if df_spec is None:
    st.info("👈 กรุณาอัปโหลดไฟล์ Excel หรือเลือก **ใช้ข้อมูลจำลอง (Demo)** ทางแถบด้านซ้ายเพื่อเริ่มต้นใช้งาน")
    st.stop()

# --- 8. ตัวเลือก Date / Cavity / โหมด Mean หรือ รายชิ้น ---
col_f1, col_f2, col_f3, col_f4 = st.columns([1.2, 1.2, 1.2, 1.5])

with col_f1:
    date_list = df_meta["Date"].unique().tolist()
    sel_date = st.selectbox("📅 เลือกวันที่ (Date)", date_list)

meta_by_date = df_meta[df_meta["Date"] == sel_date]
with col_f2:
    cav_list = ["ทั้งหมด (All Cav)"] + meta_by_date["Cav"].unique().tolist()
    sel_cav = st.selectbox("⚙️ เลือก Cavity", cav_list)

if sel_cav != "ทั้งหมด (All Cav)":
    meta_filtered = meta_by_date[meta_by_date["Cav"] == sel_cav]
else:
    meta_filtered = meta_by_date

with col_f3:
    view_mode = st.radio("📊 โหมดแสดงผล", ["ค่าเฉลี่ย (Mean)", "รายชิ้น (Individual)"], horizontal=True)

with col_f4:
    if view_mode == "รายชิ้น (Individual)":
        sel_sample_col = st.selectbox("🔎 เลือกชิ้นงาน (n)", meta_filtered["col_key"].tolist())
        actual_series = df_values[sel_sample_col]
        active_label = sel_sample_col
    else:
        cols_to_avg = meta_filtered["col_key"].tolist()
        actual_series = df_values[cols_to_avg].mean(axis=1)
        active_label = f"Mean ({sel_date} | {sel_cav} | n={len(cols_to_avg)})"
        st.markdown(
            f"<div style='padding-top:28px; color:#475569;'>กำลังเฉลี่ยจาก <b>{len(cols_to_avg)}</b> ชิ้นงาน</div>",
            unsafe_allow_html=True
        )

# คำนวณค่าวิเคราะห์
df_analysis, df_conflicts = analyze_points(df_spec, actual_series)

# --- 9. KPI Summary Cards ---
ng_count = (df_analysis["Status"] == "NG").sum()
warn_count = (df_analysis["Status"] == "Warning").sum()
mean_shift = df_analysis["Deviation"].mean()
max_pos = df_analysis["Deviation"].max()
max_neg = df_analysis["Deviation"].min()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("จุดหลุด Spec (NG)", f"{ng_count} / {len(df_analysis)}", delta_color="inverse")
k2.metric("จุดใกล้ขอบ (Warning)", f"{warn_count}")
k3.metric("Overall Shift (จาก Datum B)", f"{mean_shift:+.5f} mm")
k4.metric("เบี้ยวขึ้นสูงสุด (+)", f"{max_pos:+.5f} mm")
k5.metric("เบี้ยวลงสูงสุด (-)", f"{max_neg:+.5f} mm")

# --- 10. แบ่งแท็บการทำงาน ---
tab_sim, tab_table, tab_trend = st.tabs([
    "📐 DWG Visual Simulator & AI Analysis",
    "📋 ตารางข้อมูล & จุดขัดแย้ง",
    "📈 Trend เปรียบเทียบรายวัน"
])

# ================= TAB 1: SIMULATOR + AI =================
with tab_sim:
    left_col, right_col = st.columns([1.4, 1.0])

    with left_col:
        st.subheader(f"ภาพจำลองหน้าตัด Fin: {active_label}")

        c_view1, c_view2 = st.columns([1.2, 1.8])
        with c_view1:
            chart_type = st.radio("รูปแบบกราฟ", ["📐 หน้าตัด DWG", "📊 กราฟแท่ง Deviation"], horizontal=True)
        with c_view2:
            if chart_type == "📐 หน้าตัด DWG":
                fin_range = st.slider("🔍 ซูมช่วง Fin (1=ล่างสุด, 10=บนสุด)", 1, 10, (1, 10))

        if chart_type == "📐 หน้าตัด DWG":
            fig_dwg = build_fin_drawing(
                df_analysis,
                scale_factor=scale_factor,
                label_mode=label_mode,
                fin_range=fin_range
            )
            st.plotly_chart(fig_dwg, use_container_width=True)
        else:
            fig_dev = build_deviation_chart(df_analysis)
            st.plotly_chart(fig_dev, use_container_width=True)

    with right_col:
        st.subheader("🤖 AI วิเคราะห์รูปทรงและแนวโน้ม Process")

        if not df_conflicts.empty:
            st.warning(f"⚠️ ตรวจพบจุดขัดแย้งระหว่างมุมกับทางลาด (Fin Conflict) จำนวน **{len(df_conflicts)}** คู่:")
            st.dataframe(df_conflicts, use_container_width=True, hide_index=True)

        if st.button("✨ ให้ AI วิเคราะห์สภาพชิ้นงานนี้", type="primary", use_container_width=True):
            if not api_key:
                st.error("กรุณาใส่ Gemini API Key ใน Streamlit Secrets หรือช่องด้านซ้ายก่อนใช้งาน AI ครับ")
            else:
                ng_rows = df_analysis[df_analysis["Status"] == "NG"][["Point", "Nominal", "Actual", "Deviation"]]
                warn_rows = df_analysis[df_analysis["Status"] == "Warning"][["Point", "Deviation"]]

                corners = df_analysis[df_analysis["Point"].isin([f"B{i}" for i in range(1, 21)])]
                bottom_avg = corners.head(6)["Deviation"].mean()
                top_avg = corners.tail(6)["Deviation"].mean()

                summary_text = f"""
ข้อมูลการวัด: {active_label}
- Overall Mean Shift จาก Datum B: {mean_shift:+.5f} mm
- ค่าเบี้ยวเฉลี่ย Fin โซนล่าง (B1-B6): {bottom_avg:+.5f} mm | โซนบน (B15-B20): {top_avg:+.5f} mm
- จุดที่หลุด Spec (NG) ({len(ng_rows)} จุด):
{ng_rows.to_string(index=False) if not ng_rows.empty else 'ไม่มี'}

- จุดที่ใกล้ขอบ Spec (Warning) ({len(warn_rows)} จุด):
{warn_rows.to_string(index=False) if not warn_rows.empty else 'ไม่มี'}

- คู่ Fin ที่มุม (B1-B20) กับทางลาด (B21-B40) เบี้ยวสวนทางกัน:
{df_conflicts.to_string(index=False) if not df_conflicts.empty else 'ไม่มี'}
"""
                prompt = f"""
คุณคือ Senior Quality Engineer (QE) ผู้เชี่ยวชาญงานฉีดพลาสติก HDD Ramp
จากผลสรุปค่า Dimension ของส่วน Fin (อ้างอิง Datum B: ค่าบวก = เลื่อนขึ้นบน, ค่าลบ = เลื่อนลงล่าง) ด้านล่างนี้:
{summary_text}

ช่วยวิเคราะห์เป็นภาษาไทยให้กระชับและตรงประเด็น 3 หัวข้อ:
1. **ลักษณะรูปทรงจริงของชิ้นงาน (Visual Geometry):** อธิบายให้เห็นภาพว่า Fin หน้าตาเปลี่ยนไปจาก Nominal อย่างไร (เช่น ชิ้นงานเลื่อนทั้งชิ้น, มีอาการหด/ขยายสะสมจากล่างขึ้นบน, หรือมี Fin ไหนที่แคบลง/บานออก)
2. **จุดวิกฤตที่ต้องเฝ้าระวัง:** ชี้เป้าจุด NG / Warning หรือคู่ Fin ที่ขัดแย้งกัน
3. **สมมติฐานเบื้องต้นฝั่ง Process / Mold:** เสนอแนวทางเช็กเบื้องต้น (เช่น Packing/Cooling/Shrinkage, Mold Insert wear, หรือตำแหน่ง Gate)
"""
                with st.spinner("AI กำลังวิเคราะห์รูปทรงและแนวโน้ม..."):
                    try:
                        client = genai.Client(api_key=api_key)
                        resp = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                            config=types.GenerateContentConfig(temperature=0.2)
                        )
                        st.markdown(resp.text)
                    except Exception as e:
                        st.error(f"เกิดข้อผิดพลาดในการเรียก AI: {e}")

# ================= TAB 2: TABLE =================
with tab_table:
    st.subheader("ตารางค่าการวัดทั้งหมด (B1–B40)")

    def highlight_status(val):
        if val == "NG":
            return "background-color: #FEE2E2; color: #991B1B; font-weight: bold;"
        elif val == "Warning":
            return "background-color: #FEF3C7; color: #92400E; font-weight: bold;"
        elif val == "OK":
            return "background-color: #DCFCE7; color: #166534;"
        return ""

    styled_df = df_analysis.style.format({
        "Nominal": "{:.5f}", "Actual": "{:.5f}", "Deviation": "{:+.5f}",
        "Upper_Tol": "{:+.5f}", "Lower_Tol": "{:+.5f}", "USL": "{:.5f}", "LSL": "{:.5f}"
    }).map(highlight_status, subset=["Status"])

    st.dataframe(styled_df, use_container_width=True, height=600, hide_index=True)

# ================= TAB 3: MULTI-DATE TREND =================
with tab_trend:
    st.subheader("เปรียบเทียบแนวโน้มความเบี้ยว (Deviation) รายวัน")
    sel_points_trend = st.multiselect(
        "เลือกพ้อยที่ต้องการดูแนวโน้ม",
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
                mode="lines+markers", name=p
            ))
        fig_trend.add_hline(y=0, line_dash="dash", line_color="gray")
        fig_trend.update_layout(
            yaxis_title="Mean Deviation from Nominal (mm)",
            xaxis_title="Date",
            plot_bgcolor="#FFFFFF",
            height=450
        )
        st.plotly_chart(fig_trend, use_container_width=True)
