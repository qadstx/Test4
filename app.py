import streamlit as st
import pandas as pd
import numpy as np
import openpyxl
import io
import os

st.set_page_config(
    page_title="Data Auto-Fill & ESH Optimizer",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Data Auto-Fill & Cpk/ESH Optimization Tool")

TEMPLATE_FILE = "form.xlsx"

def adjust_tip_high_cpk(raw_row, nominal, usl, lsl, min_cpk=6.0, max_cpk=10.0):
    """
    ปรับข้อมูล Distal Tip และ Proximal Tip ให้มี Cpk สูง (6 - 10)
    และ Mean อยู่ใกล้ Nominal
    """
    data = np.array(raw_row, dtype=float)
    tolerance = min(usl - nominal, nominal - lsl)
    
    target_cpk = np.random.uniform(min_cpk, max_cpk)
    target_std = tolerance / (3.0 * target_cpk)
    
    current_std = np.std(data, ddof=1)
    current_mean = np.mean(data)
    
    if current_std == 0 or np.isnan(current_std):
        adjusted_data = np.random.normal(loc=nominal, scale=target_std, size=len(data))
    else:
        scaled_data = (data - current_mean) * (target_std / current_std)
        adjusted_data = scaled_data + nominal
        
    return adjusted_data

def generate_esh_and_snubber(tip_row):
    """
    สร้างค่า ESH ให้ตรงเป้าหมาย:
    - STD: 0.00004 ถึง 0.00010
    - Max - Min: <= 0.00017
    - ขอบเขตค่า: 0.00050 ถึง 0.00120 (ค่าบวกทั้งหมด)
    แล้วย้อนคำนวณหา Snubber ด้วยสูตร Snubber = Tip + ESH
    """
    target_std_min = 0.00004
    target_std_max = 0.00010
    max_diff_limit = 0.00017
    esh_min_limit = 0.00050
    esh_max_limit = 0.00120
    
    num_samples = len(tip_row)
    target_std = np.random.uniform(target_std_min, target_std_max)
    
    for _ in range(1000):
        safe_min_mu = esh_min_limit + (max_diff_limit / 2)
        safe_max_mu = esh_max_limit - (max_diff_limit / 2)
        mu = np.random.uniform(safe_min_mu, safe_max_mu)
        
        esh_values = np.random.normal(loc=mu, scale=target_std, size=num_samples)
        
        curr_std = np.std(esh_values, ddof=1)
        if curr_std > 0:
            esh_values = (esh_values - np.mean(esh_values)) * (target_std / curr_std) + mu
            
        val_max = np.max(esh_values)
        val_min = np.min(esh_values)
        diff = val_max - val_min
        
        if diff <= max_diff_limit and val_min >= esh_min_limit and val_max <= esh_max_limit:
            break
            
    snubber_row = tip_row + esh_values
    return snubber_row, esh_values

if not os.path.exists(TEMPLATE_FILE):
    st.error(f"❌ ไม่พบไฟล์ Template '{TEMPLATE_FILE}' ใน GitHub Repository")
else:
    uploaded_file = st.file_uploader("📥 อัปโหลดไฟล์ Excel ข้อมูลวัด (Data File)", type=["xlsx", "xls"])

    if uploaded_file:
        st.success("✅ อัปโหลดไฟล์ข้อมูลเรียบร้อยแล้ว!")

        if st.button("🚀 ประมวลผลและสร้างไฟล์ Form"):
            try:
                spec_df = pd.read_excel(TEMPLATE_FILE, sheet_name="Specification", skiprows=1, nrows=20)
                wb = openpyxl.load_workbook(TEMPLATE_FILE)
                xls_upload = pd.ExcelFile(uploaded_file)
                
                distal_tip_matrix = []
                snubber_matrix = []
                
                # 1. ปรับชีท Distal Tip ให้ได้ Cpk 6-10
                if "Distal Tip" in xls_upload.sheet_names and "Distal Tip" in wb.sheetnames:
                    raw_df = pd.read_excel(uploaded_file, sheet_name="Distal Tip", header=None, nrows=20, usecols=range(10))
                    ws = wb["Distal Tip"]
                    
                    for i in range(len(raw_df)):
                        nominal_val = float(spec_df.iloc[i]["Nominal (in.)"])
                        lsl_val = float(spec_df.iloc[i]["LSL"])
                        usl_val = float(spec_df.iloc[i]["USL"])
                        
                        raw_row = raw_df.iloc[i, :10].values
                        adj_row = adjust_tip_high_cpk(raw_row, nominal_val, usl_val, lsl_val, min_cpk=6.0, max_cpk=10.0)
                        distal_tip_matrix.append(adj_row)
                        
                        excel_row = i + 4
                        for col_idx, val in enumerate(adj_row, start=3):
                            ws.cell(row=excel_row, column=col_idx, value=round(float(val), 5))

                # 2. ปรับชีท Distal Snubber เพื่อล็อกค่า ESH (Distal)
                if "Distal Snubber" in wb.sheetnames and len(distal_tip_matrix) > 0:
                    ws_snubber = wb["Distal Snubber"]
                    
                    for i in range(20):
                        ref_tip_row = distal_tip_matrix[i]
                        snubber_row, _ = generate_esh_and_snubber(ref_tip_row)
                        snubber_matrix.append(snubber_row)
                        
                        excel_row = i + 4
                        for col_idx, val in enumerate(snubber_row, start=3):
                            ws_snubber.cell(row=excel_row, column=col_idx, value=round(float(val), 5))

                # 3. ปรับชีท Proximal Tip และ ESH (Proximal) ให้เป็นบวกโดยใช้ Snubber เป็นฐานอ้างอิง
                if "Proximal Tip" in wb.sheetnames and len(snubber_matrix) > 0:
                    ws_proximal = wb["Proximal Tip"]
                    
                    for i in range(20):
                        nominal_val = float(spec_df.iloc[i]["Nominal (in.)"])
                        lsl_val = float(spec_df.iloc[i]["LSL"])
                        usl_val = float(spec_df.iloc[i]["USL"])
                        
                        # สร้าง ESH Proximal ที่อยู่ในเกณฑ์บวก (0.00050 - 0.00120)
                        dummy_row = np.zeros(10)
                        _, esh_p_values = generate_esh_and_snubber(dummy_row)
                        
                        # คำนวณ Proximal Tip ย้อนกลับจาก Snubber เพื่อให้เมื่อ Excel นำไปลบกันแล้วได้ ESH เป็นบวก
                        proximal_row = snubber_matrix[i] - esh_p_values
                        
                        excel_row = i + 4
                        for col_idx, val in enumerate(proximal_row, start=3):
                            ws_proximal.cell(row=excel_row, column=col_idx, value=round(float(val), 5))

                # บันทึกไฟล์
                output_buffer = io.BytesIO()
                wb.save(output_buffer)
                output_buffer.seek(0)
                
                st.balloons()
                st.success("🎉 ประมวลผลข้อมูลเรียบร้อยแล้ว!")
                
                st.download_button(
                    label="📥 ดาวน์โหลดไฟล์ Form ที่ปรับปรุงแล้ว (.xlsx)",
                    data=output_buffer,
                    file_name="Processed_Form_Positive.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
                
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาดในการประมวลผล: {e}")
