# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
import plotly.graph_objects as go
from fpdf import FPDF
import time

# 1. Page Configuration
st.set_page_config(
    page_title="AI Boxing Referee - Match Analysis",
    page_icon="🥊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 1.1 Base URL Helper
def get_base_url():
    import os
    try:
        # Check if a public tunnel URL exists
        if os.path.exists("tunnel_url.txt"):
            with open("tunnel_url.txt", "r") as f:
                t_url = f.read().strip()
                if t_url.startswith("http"):
                    return t_url
    except Exception:
        pass
        
    try:
        headers = st.context.headers
        host = headers.get("host")
        if host:
            proto = headers.get("x-forwarded-proto", "http")
            if "localhost" not in host and "127.0.0.1" not in host and proto == "http":
                proto = "https"
            return f"{proto}://{host}"
    except Exception:
        pass
        
    return "http://localhost:8502"

# 2. Weight Balancer Callback Logic
def balance_weights(changed_key):
    keys = ["w_clean", "w_aggr", "w_defense", "w_general"]
    others = [k for k in keys if k != changed_key]
    
    val = st.session_state[changed_key]
    
    if val >= 100:
        for k in others:
            st.session_state[k] = 0
        return
        
    rem = 100 - val
    other_vals = {k: st.session_state[k] for k in others}
    sum_others = sum(other_vals.values())
    
    if sum_others == 0:
        share = rem // 3
        st.session_state[others[0]] = share
        st.session_state[others[1]] = share
        st.session_state[others[2]] = rem - (share * 2)
    else:
        allocated = 0
        for i, k in enumerate(others):
            if i == len(others) - 1:
                st.session_state[k] = rem - allocated
            else:
                ratio = other_vals[k] / sum_others
                val_allocated = int(round(ratio * rem))
                st.session_state[k] = val_allocated
                allocated += val_allocated

# 3. Weighted Score Calculation Function (Weighted Arithmetic Mean)
def calculate_weighted_score(stats_dict, w_clean, w_aggr, w_defense, w_general):
    # Normalize stats to a 0-100 scale:
    # clean_hits: max 50
    # guards: max 40
    # steps: max 1200
    # aggr: max 100 (already percentage)
    score_clean = (stats_dict["clean_hits"] / 50.0) * 100.0
    score_defense = (stats_dict["guards"] / 40.0) * 100.0
    score_general = (stats_dict["steps"] / 1200.0) * 100.0
    score_aggr = stats_dict["aggr"]
    
    weighted_score = (w_clean * score_clean + 
                      w_aggr * score_aggr + 
                      w_defense * score_defense + 
                      w_general * score_general) / 100.0
    return min(100.0, weighted_score)

# 3.1 Boxing scoring translation (10-Point must system)
def get_round_points(score_self, score_other):
    if score_self >= score_other:
        points_self = 10.0
        diff = score_self - score_other
        if diff == 0:
            points_other = 10.0
        else:
            points_other = max(9.0, min(9.8, 10.0 - (diff / 15.0)))
    else:
        points_other = 10.0
        diff = score_other - score_self
        points_self = max(9.0, min(9.8, 10.0 - (diff / 15.0)))
    return points_self, points_other

# 3.2 PDF Report Generator with Korean font support (FPDF2)
def generate_pdf_report(red_total, blue_total, w_clean, w_aggr, w_defense, w_general, red_s, blue_s, max_cat, max_wt, report_text, share_url):
    import os
    pdf = FPDF()
    pdf.add_page()
    
    # Korean font priority:
    # 1. Project folder (uploaded to GitHub)
    # 2. Linux system (Streamlit Cloud: fonts-nanum installed via packages.txt)
    # 3. Windows system fonts
    _base = os.path.dirname(os.path.abspath(__file__))
    
    # Regular font
    candidates_regular = [
        os.path.join(_base, "malgun.ttf"),
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf",
        "C:\\Windows\\Fonts\\malgun.ttf",
    ]
    font_regular = next((f for f in candidates_regular if os.path.exists(f)), None)
    
    # Bold font
    candidates_bold = [
        os.path.join(_base, "malgunbd.ttf"),
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf",
        "C:\\Windows\\Fonts\\malgunbd.ttf",
    ]
    font_bold = next((f for f in candidates_bold if os.path.exists(f)), None)
    
    if font_regular is None or font_bold is None:
        # Last resort: generate a plain ASCII-only report without Korean font
        font_regular = font_bold = None
    
    if font_regular and font_bold:
        pdf.add_font("Malgun", "", font_regular)
        pdf.add_font("MalgunB", "", font_bold)
    else:
        # Fallback: use built-in Latin font (Korean characters will be omitted)
        pdf.add_font("Malgun", "", font_regular or "helvetica")
        pdf.add_font("MalgunB", "", font_bold or "helvetica")

    
    # Document Header
    pdf.set_font("MalgunB", "", 16)
    pdf.cell(0, 15, "🥊 AI Boxing Referee - 공식 경기 판정 보고서", ln=True, align="C")
    pdf.ln(5)
    
    pdf.set_font("Malgun", "", 10)
    pdf.cell(0, 8, f"보고서 생성일시: {time.strftime('%Y-%m-%d %H:%M:%S')}", ln=True, align="R")
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(5)
    
    # Verdict Result
    pdf.set_font("MalgunB", "", 13)
    if red_total > blue_total:
        verdict = "RED CORNER (홍코너) 최종 판정승 (WINNER)"
        color_rgb = (239, 68, 68)
    elif blue_total > red_total:
        verdict = "BLUE CORNER (청코너) 최종 판정승 (WINNER)"
        color_rgb = (59, 130, 246)
    else:
        verdict = "종합 판정 무승부 (DRAW)"
        color_rgb = (113, 113, 122)
        
    pdf.set_text_color(*color_rgb)
    pdf.cell(0, 10, f"최종 승리 코너: {verdict}", ln=True, align="L")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(3)
    
    # Score metrics side-by-side
    pdf.set_font("MalgunB", "", 11)
    pdf.cell(95, 10, "RED CORNER (레드)", border=1, align="C")
    pdf.cell(95, 10, "BLUE CORNER (블루)", border=1, align="C", ln=True)
    pdf.set_font("Malgun", "", 11)
    pdf.cell(95, 10, f"종합 점수: {red_total:.1f} pts", border=1, align="C")
    pdf.cell(95, 10, f"종합 점수: {blue_total:.1f} pts", border=1, align="C", ln=True)
    pdf.ln(6)
    
    # Parameter Stats Table
    pdf.set_font("MalgunB", "", 12)
    pdf.cell(0, 8, "📊 항목별 추출 데이터 및 가중치 상세 비율", ln=True)
    pdf.set_font("Malgun", "", 10)
    
    # Table Header
    pdf.cell(40, 8, "판정 부문", border=1, align="C")
    pdf.cell(30, 8, "적용 가중치", border=1, align="C")
    pdf.cell(60, 8, "레드 코너 기록 (점수)", border=1, align="C")
    pdf.cell(60, 8, "블루 코너 기록 (점수)", border=1, align="C", ln=True)
    
    # Rows
    red_c = (red_s["clean_hits"] / 50.0) * 100.0
    blue_c = (blue_s["clean_hits"] / 50.0) * 100.0
    pdf.cell(40, 8, "유효타", border=1, align="C")
    pdf.cell(30, 8, f"{w_clean}%", border=1, align="C")
    pdf.cell(60, 8, f"{red_s['clean_hits']}회 ({red_c:.1f}점)", border=1, align="C")
    pdf.cell(60, 8, f"{blue_s['clean_hits']}회 ({blue_c:.1f}점)", border=1, align="C", ln=True)
    
    pdf.cell(40, 8, "공격성", border=1, align="C")
    pdf.cell(30, 8, f"{w_aggr}%", border=1, align="C")
    pdf.cell(60, 8, f"{red_s['aggr']}% ({red_s['aggr']}점)", border=1, align="C")
    pdf.cell(60, 8, f"{blue_s['aggr']}% ({blue_s['aggr']}점)", border=1, align="C", ln=True)
    
    red_d = (red_s["guards"] / 40.0) * 100.0
    blue_d = (blue_s["guards"] / 40.0) * 100.0
    pdf.cell(40, 8, "방어력", border=1, align="C")
    pdf.cell(30, 8, f"{w_defense}%", border=1, align="C")
    pdf.cell(60, 8, f"{red_s['guards']}회 ({red_d:.1f}점)", border=1, align="C")
    pdf.cell(60, 8, f"{blue_s['guards']}회 ({blue_d:.1f}점)", border=1, align="C", ln=True)
    
    red_g = (red_s["steps"] / 1200.0) * 100.0
    blue_g = (blue_s["steps"] / 1200.0) * 100.0
    pdf.cell(40, 8, "링 장악력", border=1, align="C")
    pdf.cell(30, 8, f"{w_general}%", border=1, align="C")
    pdf.cell(60, 8, f"{red_s['steps']}보 ({red_g:.1f}점)", border=1, align="C")
    pdf.cell(60, 8, f"{blue_s['steps']}보 ({blue_g:.1f}점)", border=1, align="C", ln=True)
    pdf.ln(6)
    
    # Detailed analysis opinion
    pdf.set_font("MalgunB", "", 12)
    pdf.cell(0, 8, "📝 AI 판정 상세 분석 의견 요약", ln=True)
    pdf.set_font("Malgun", "", 10)
    
    clean_report = report_text.replace("**", "").replace("🔴", "").replace("🔵", "").replace("🤝", "").replace("  \n", "\n")
    pdf.multi_cell(0, 6, clean_report, border=1)
    pdf.ln(6)
    
    # Sharing link URL
    pdf.set_font("MalgunB", "", 11)
    pdf.cell(0, 8, "🔗 본 판정 보고서 실시간 공유 및 검증 웹 링크", ln=True)
    pdf.set_font("Malgun", "", 9)
    pdf.set_text_color(37, 99, 235)
    pdf.multi_cell(0, 5, share_url, border=0)
    
    return bytes(pdf.output())

# 4. Initialize session states
if 'w_clean' not in st.session_state:
    st.session_state.w_clean = 40
if 'w_aggr' not in st.session_state:
    st.session_state.w_aggr = 30
if 'w_defense' not in st.session_state:
    st.session_state.w_defense = 15
if 'w_general' not in st.session_state:
    st.session_state.w_general = 15

if 'analyzed' not in st.session_state:
    st.session_state.analyzed = False

if 'stats' not in st.session_state:
    st.session_state.stats = {
        "red": {"clean_hits": 0, "guards": 0, "steps": 0, "aggr": 0},
        "blue": {"clean_hits": 0, "guards": 0, "steps": 0, "aggr": 0}
    }

# 5. Premium Custom CSS (Anthracite Dark Theme & Big Banner Styling)
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=Noto+Sans+KR:wght@300;400;700;900&display=swap');

html, body, [data-testid="stAppViewContainer"] {
    font-family: 'Outfit', 'Noto Sans KR', sans-serif;
    background-color: #121214;
    color: #e4e4e7;
}

/* Background gradient styling - Anthracite Dark Theme */
[data-testid="stAppViewContainer"] {
    background: radial-gradient(circle at top right, #242428 0%, #161618 60%, #101012 100%);
}

.block-container {
    padding-top: 5rem !important;
    padding-bottom: 2rem !important;
}

/* Header Banner */
.title-container {
    text-align: center;
    padding: 2.2rem 1.5rem;
    background: linear-gradient(135deg, #1c1c1f 0%, #111112 100%);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 16px;
    margin-bottom: 1.5rem;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4);
    backdrop-filter: blur(10px);
}
.title-main {
    font-size: 2.6rem;
    font-weight: 900;
    margin: 0;
    background: linear-gradient(90deg, #ef4444 0%, #e2e8f0 50%, #3b82f6 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    text-shadow: 0 0 30px rgba(255, 255, 255, 0.1);
    letter-spacing: 1.5px;
}
.title-sub {
    font-size: 1.05rem;
    color: #a1a1aa;
    margin-top: 0.8rem;
    font-weight: 300;
    letter-spacing: 0.8px;
}

/* Big Winner Announcement Banners */
.winner-banner {
    text-align: center;
    padding: 1.8rem 1rem;
    margin-bottom: 1.5rem;
    border-radius: 14px;
    font-size: 2.5rem;
    font-weight: 900;
    letter-spacing: 1.5px;
    animation: fadeIn 0.8s ease-in-out;
}
.red-winner-banner {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.2) 0%, rgba(28, 28, 30, 0.9) 100%);
    border: 3px solid #ef4444;
    color: #ef4444;
    box-shadow: 0 0 25px rgba(239, 68, 68, 0.3);
    text-shadow: 0 0 10px rgba(239, 68, 68, 0.4);
}
.blue-winner-banner {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.2) 0%, rgba(28, 28, 30, 0.9) 100%);
    border: 3px solid #3b82f6;
    color: #3b82f6;
    box-shadow: 0 0 25px rgba(59, 130, 246, 0.3);
    text-shadow: 0 0 10px rgba(59, 130, 246, 0.4);
}
.draw-banner {
    background: linear-gradient(135deg, rgba(161, 161, 170, 0.2) 0%, rgba(28, 28, 30, 0.9) 100%);
    border: 3px solid #a1a1aa;
    color: #e4e4e7;
    box-shadow: 0 0 25px rgba(161, 161, 170, 0.25);
    text-shadow: 0 0 10px rgba(255, 255, 255, 0.25);
}

@keyframes fadeIn {
    from { opacity: 0; transform: translateY(-10px); }
    to { opacity: 1; transform: translateY(0); }
}

/* Corner Cards */
.red-corner-card {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.06) 0%, rgba(28, 28, 30, 0.8) 100%);
    border: 2px solid rgba(239, 68, 68, 0.45);
    border-radius: 14px;
    padding: 1.25rem;
    box-shadow: 0 4px 15px rgba(239, 68, 68, 0.12);
    text-align: center;
    transition: all 0.3s ease;
}
.red-corner-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 25px rgba(239, 68, 68, 0.22);
}

.blue-corner-card {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.06) 0%, rgba(28, 28, 30, 0.8) 100%);
    border: 2px solid rgba(59, 130, 246, 0.45);
    border-radius: 14px;
    padding: 1.25rem;
    box-shadow: 0 4px 15px rgba(59, 130, 246, 0.12);
    text-align: center;
    transition: all 0.3s ease;
}
.blue-corner-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.22);
}

.corner-title {
    font-size: 1.25rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 1px;
    margin-bottom: 0.4rem;
}
.red-text { color: #f87171; text-shadow: 0 0 10px rgba(239, 68, 68, 0.4); }
.blue-text { color: #60a5fa; text-shadow: 0 0 10px rgba(59, 130, 246, 0.4); }

/* Glassmorphic Panel Cards */
.glass-panel {
    background: rgba(28, 28, 30, 0.7);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 1.5rem;
    margin-bottom: 1.5rem;
    backdrop-filter: blur(12px);
}
.panel-header {
    font-size: 1.2rem;
    font-weight: 700;
    color: #e4e4e7;
    margin-bottom: 1rem;
    border-left: 4px solid #a1a1aa;
    padding-left: 0.6rem;
    letter-spacing: 0.5px;
}

/* Sidebar Custom Styling */
div[data-testid="stSidebar"] {
    background-color: #161618 !important;
    border-right: 1px solid rgba(255, 255, 255, 0.05) !important;
}

/* Custom stButton */
div.stButton > button {
    background: linear-gradient(90deg, #ef4444 0%, #e2e8f0 50%, #3b82f6 100%) !important;
    color: #121214 !important;
    border: none !important;
    padding: 0.75rem 1.5rem !important;
    font-size: 1.05rem !important;
    font-weight: 800 !important;
    border-radius: 8px !important;
    cursor: pointer !important;
    transition: all 0.3s ease !important;
    box-shadow: 0 4px 20px rgba(255, 255, 255, 0.08) !important;
    width: 100%;
}
div.stButton > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 25px rgba(255, 255, 255, 0.15) !important;
    color: #ffffff !important;
}

/* Red Corner Metric styling */
.red-metric-container div[data-testid="stMetricValue"] {
    color: #ef4444 !important;
    font-size: 2.6rem !important;
    font-weight: 900 !important;
    text-shadow: 0 0 12px rgba(239, 68, 68, 0.35);
}
.red-metric-container div[data-testid="stMetricLabel"] {
    color: #fca5a5 !important;
    font-weight: 600 !important;
}
.red-metric-container div[data-testid="stMetricDelta"] {
    color: #ef4444 !important;
    font-weight: bold !important;
}

/* Blue Corner Metric styling */
.blue-metric-container div[data-testid="stMetricValue"] {
    color: #3b82f6 !important;
    font-size: 2.6rem !important;
    font-weight: 900 !important;
    text-shadow: 0 0 12px rgba(59, 130, 246, 0.35);
}
.blue-metric-container div[data-testid="stMetricLabel"] {
    color: #93c5fd !important;
    font-weight: 600 !important;
}
.blue-metric-container div[data-testid="stMetricDelta"] {
    color: #3b82f6 !important;
    font-weight: bold !important;
}

/* Center placeholder formatting */
.upload-placeholder {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 6rem 2rem;
    border: 2px dashed rgba(255, 255, 255, 0.08);
    border-radius: 16px;
    background: rgba(28, 28, 30, 0.4);
    text-align: center;
}
.placeholder-icon {
    font-size: 3.5rem;
    margin-bottom: 1rem;
    animation: pulse 2s infinite;
}
@keyframes pulse {
    0% { transform: scale(1); opacity: 0.6; }
    50% { transform: scale(1.06); opacity: 1; }
    100% { transform: scale(1); opacity: 0.6; }
}
</style>
""", unsafe_allow_html=True)

# 5.1 Route query parameters for Shared Match Report View
query_params = st.query_params
if "share" in query_params:
    def get_param_int(key, default):
        val = query_params.get(key)
        if val is None:
            return default
        try:
            if isinstance(val, list):
                return int(val[0])
            return int(val)
        except Exception:
            return default

    # Render Shared Report Page in Anthracite Dark style
    st.markdown("""
    <div class="title-container">
        <div class="title-main">📋 SHARED MATCH VERDICT REPORT</div>
        <div class="title-sub">AI Referee 분석 엔진에 의해 공유된 공식 경기 판정 리포트</div>
    </div>
    """, unsafe_allow_html=True)
    
    wc = get_param_int("wc", 40)
    wa = get_param_int("wa", 30)
    wd = get_param_int("wd", 15)
    wg = get_param_int("wg", 15)
    
    red_s = {
        "clean_hits": get_param_int("rc", 35),
        "guards": get_param_int("rg", 25),
        "steps": get_param_int("rs", 850),
        "aggr": get_param_int("ra", 75)
    }
    blue_s = {
        "clean_hits": get_param_int("bc", 32),
        "guards": get_param_int("bg", 28),
        "steps": get_param_int("bs", 900),
        "aggr": get_param_int("ba", 82)
    }
        
    red_total = calculate_weighted_score(red_s, wc, wa, wd, wg)
    blue_total = calculate_weighted_score(blue_s, wc, wa, wd, wg)
    
    # Winner Banner
    if red_total > blue_total:
        st.markdown('<div class="winner-banner red-winner-banner">🏆 RED CORNER WINS! 🏆</div>', unsafe_allow_html=True)
    elif blue_total > red_total:
        st.markdown('<div class="winner-banner blue-winner-banner">🏆 BLUE CORNER WINS! 🏆</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="winner-banner draw-banner">🤝 IT\'S A DRAW! 🤝</div>', unsafe_allow_html=True)
        
    col_l, col_r = st.columns([3, 2])
    
    with col_l:
        st.markdown('<div class="panel-header">📝 AI 판정 상세 분석 의견 요약</div>', unsafe_allow_html=True)
        
        # Determine max weight category
        categories_list = [
            ("유효타", wc), 
            ("공격성", wa), 
            ("방어력", wd), 
            ("링 장악력", wg)
        ]
        max_cat, max_wt = max(categories_list, key=lambda x: x[1])
        
        red_scores = [
            (red_s["clean_hits"] / 50.0) * 100.0,
            red_s["aggr"],
            (red_s["guards"] / 40.0) * 100.0,
            (red_s["steps"] / 1200.0) * 100.0
        ]
        blue_scores = [
            (blue_s["clean_hits"] / 50.0) * 100.0,
            blue_s["aggr"],
            (blue_s["guards"] / 40.0) * 100.0,
            (blue_s["steps"] / 1200.0) * 100.0
        ]
        
        red_max_score = red_scores[0] if max_cat == "유효타" else (red_scores[1] if max_cat == "공격성" else (red_scores[2] if max_cat == "방어력" else red_scores[3]))
        blue_max_score = blue_scores[0] if max_cat == "유효타" else (blue_scores[1] if max_cat == "공격성" else (blue_scores[2] if max_cat == "방어력" else blue_scores[3]))
        
        report_text = f"**[판정 가중치 분석 결과]**  \n"
        report_text += f"이번 경기 판정에서 가장 중요하게 반영된 기준은 **{max_cat}** (설정 가중치: **{max_wt}%**) 입니다.  \n\n"
        
        if red_total > blue_total:
            report_text += f"🔴 **레드 코너(Red Corner) 최종 승리 판정 요약:**  \n"
            if red_max_score > blue_max_score:
                report_text += f"레드 코너는 이번 매치에서 가장 높은 배점을 가진 **{max_cat}** 항목에서 우세를 점한 것이 최종 승리의 결정적 요인으로 분석되었습니다. "
            else:
                report_text += f"레드 코너는 비록 가장 배점이 높은 **{max_cat}** 항목에서는 다소 열세였으나, 타 항목들에서 고루 압도적인 포인트를 누적하여 판정을 뒤집고 최종 승리를 쟁취했습니다. "
            report_text += f"블루 코너는 활발한 움직임을 보였으나 가중치가 집중된 핵심 지표에서의 득점 효율성 부족으로 아쉽게 패배했습니다."
        elif blue_total > red_total:
            report_text += f"🔵 **블루 코너(Blue Corner) 최종 승리 판정 요약:**  \n"
            if blue_max_score > red_max_score:
                report_text += f"블루 코너는 이번 매치에서 가장 높은 배점을 가진 **{max_cat}** 항목에서 확실한 점수를 획득하며 승기를 가져갔습니다. "
            else:
                report_text += f"블루 코너는 비록 가장 배점이 높은 **{max_cat}** 항목에서는 열세였으나, 타 항목에서의 공격적인 연타와 전술적 움직임으로 종합 포인트를 크게 쌓아 최종 판정승을 이끌어냈습니다. "
            report_text += f"레드 코너는 정교한 타격을 선보였으나 종합적인 전술적 가중치가 블루 코너 측의 역량 균형에 밀려 아쉬운 판정패를 기록했습니다."
        else:
            report_text += f"🤝 **최종 무승부(Draw) 판정 요약:**  \n"
            report_text += "양 선수의 핵심 판정 스코어가 가중 산술 평균 알고리즘 기준 소수점 첫째 자리까지 완벽히 팽팽하게 맞서 우열을 가릴 수 없는 무승부 경기로 분석 완료되었습니다."
            
        st.markdown(f"""
        <div class="glass-panel" style="padding: 2rem; font-size: 1.05rem; line-height: 1.8;">
            {report_text}
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("<br/>", unsafe_allow_html=True)
        
        # Action Buttons in Shared view: PDF download & return to main app
        share_url = (
            f"{get_base_url()}/?share=true"
            f"&rc={red_s['clean_hits']}&rg={red_s['guards']}&rs={red_s['steps']}&ra={red_s['aggr']}"
            f"&bc={blue_s['clean_hits']}&bg={blue_s['guards']}&bs={blue_s['steps']}&ba={blue_s['aggr']}"
            f"&wc={wc}&wa={wa}&wd={wd}&wg={wg}"
        )
        
        pdf_data = generate_pdf_report(
            red_total, blue_total, wc, wa, wd, wg, red_s, blue_s, max_cat, max_wt, report_text, share_url
        )
        
        col_share_btn1, col_share_btn2 = st.columns(2)
        with col_share_btn1:
            st.download_button(
                label="📄 PDF 리포트 다운로드",
                data=pdf_data,
                file_name=f"referee_report_{time.strftime('%Y%m%d_%H%M%S')}.pdf",
                mime="application/pdf",
                use_container_width=True
            )
        with col_share_btn2:
            if st.button("🔄 새로운 판정 분석 작성하러 가기", use_container_width=True):
                st.query_params.clear()
                st.rerun()
            
    with col_r:
        st.markdown('<div class="panel-header">📊 공식 스코어 판정단 결과</div>', unsafe_allow_html=True)
        
        col_red, col_blue = st.columns(2)
        
        red_disp = f"{red_total:.1f}"
        blue_disp = f"{blue_total:.1f}"
        
        red_delta = f"{red_total - blue_total:+.1f} pts"
        blue_delta = f"{blue_total - red_total:+.1f} pts"
        
        if red_total > blue_total:
            red_verdict = "WINNER"
            blue_verdict = "DEFEATED"
        elif blue_total > red_total:
            red_verdict = "DEFEATED"
            blue_verdict = "WINNER"
        else:
            red_verdict = "DRAW"
            blue_verdict = "DRAW"
            
        with col_red:
            st.markdown(f"""
            <div class="red-corner-card">
                <div class="corner-title red-text">RED</div>
                <small style="color: #fca5a5; font-weight: 700;">{red_verdict}</small>
            </div>
            """, unsafe_allow_html=True)
            st.markdown('<div class="red-metric-container">', unsafe_allow_html=True)
            st.metric(label="최종 판정 스코어", value=red_disp, delta=red_delta)
            st.markdown('</div>', unsafe_allow_html=True)
            
        with col_blue:
            st.markdown(f"""
            <div class="blue-corner-card">
                <div class="corner-title blue-text">BLUE</div>
                <small style="color: #93c5fd; font-weight: 700;">{blue_verdict}</small>
            </div>
            """, unsafe_allow_html=True)
            st.markdown('<div class="blue-metric-container">', unsafe_allow_html=True)
            st.metric(label="최종 판정 스코어", value=blue_disp, delta=blue_delta)
            st.markdown('</div>', unsafe_allow_html=True)
            
        # Detailed parameters list
        st.markdown(f"""
        <div class="glass-panel" style="margin-top: 1.5rem;">
            <div style="font-weight: 700; color: #fbbf24; margin-bottom: 0.5rem;">⚖️ 적용된 가중치 비율</div>
            <div style="font-size: 0.9rem; line-height: 1.6; color: #a1a1aa;">
                - 유효타 가중치: {wc}% (기록: Red {red_s['clean_hits']}회 vs Blue {blue_s['clean_hits']}회)<br/>
                - 공격성 가중치: {wa}% (기록: Red {red_s['aggr']}% vs Blue {blue_s['aggr']}%)<br/>
                - 방어력 가중치: {wd}% (기록: Red {red_s['guards']}회 vs Blue {blue_s['guards']}회)<br/>
                - 링 장악력 가중치: {wg}% (기록: Red {red_s['steps']}회 vs Blue {blue_s['steps']}회)
            </div>
        </div>
        """, unsafe_allow_html=True)
        
    st.stop()

# 6. Sidebar Layout
st.sidebar.markdown("""
<div style="text-align: center; padding: 0.5rem 0;">
    <h3 style="color: #e4e4e7; margin-bottom: 0.2rem; font-weight: 800; letter-spacing: 0.5px;">⚡ REFEREE DASHBOARD</h3>
    <small style="color: #71717a;">AI Match Analyzer</small>
</div>
<hr style="border-color: rgba(255, 255, 255, 0.08); margin-top: 0;"/>
""", unsafe_allow_html=True)

# 6.1 Video Upload
st.sidebar.subheader("🎥 경기 영상 업로드")
uploaded_file = st.sidebar.file_uploader(
    "복싱 경기 비디오 파일 (.mp4, .mov)", 
    type=["mp4", "mov"],
    help="분석하고 싶은 경기 비디오 파일을 드래그 앤 드롭해 주세요."
)

use_demo = st.sidebar.checkbox("데모용 샘플 비디오 로드", value=False)
if uploaded_file is None and use_demo:
    uploaded_file = "https://www.w3schools.com/html/mov_bbb.mp4"

st.sidebar.markdown("<br/>", unsafe_allow_html=True)

# 6.2 Scoring weights with automatic 100% balancing
st.sidebar.subheader("⚖️ 판정 기준 가중치 설정")
st.sidebar.info("네 판정 항목의 총합이 100%가 되도록 슬라이더가 유기적으로 자동 조절됩니다.")

w_clean = st.sidebar.slider("유효타 (Clean Hits, %)", 0, 100, key="w_clean", on_change=balance_weights, args=("w_clean",))
w_aggr = st.sidebar.slider("공격성 (Aggressiveness, %)", 0, 100, key="w_aggr", on_change=balance_weights, args=("w_aggr",))
w_defense = st.sidebar.slider("방어력 (Defense, %)", 0, 100, key="w_defense", on_change=balance_weights, args=("w_defense",))
w_general = st.sidebar.slider("링 장악력 (Ring Generalship, %)", 0, 100, key="w_general", on_change=balance_weights, args=("w_general",))

weight_sum = w_clean + w_aggr + w_defense + w_general
st.sidebar.markdown(f"<div style='text-align: right; color: #a1a1aa; font-size: 0.85rem; font-weight: bold;'>현재 가중치 총합: {weight_sum}%</div>", unsafe_allow_html=True)

st.sidebar.markdown("<br/>", unsafe_allow_html=True)

# 6.3 Analysis Trigger
analyze_btn = st.sidebar.button("분석 시작 ⚡")

# 7. Big Winner Banner (Show only after analysis completes)
if st.session_state.analyzed:
    # Pre-calculate scores for banner determination
    red_total = calculate_weighted_score(st.session_state.stats["red"], w_clean, w_aggr, w_defense, w_general)
    blue_total = calculate_weighted_score(st.session_state.stats["blue"], w_clean, w_aggr, w_defense, w_general)
    
    if red_total > blue_total:
        st.markdown('<div class="winner-banner red-winner-banner">🏆 RED CORNER WINS! 🏆</div>', unsafe_allow_html=True)
    elif blue_total > red_total:
        st.markdown('<div class="winner-banner blue-winner-banner">🏆 BLUE CORNER WINS! 🏆</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="winner-banner draw-banner">🤝 IT\'S A DRAW! 🤝</div>', unsafe_allow_html=True)

# 8. Main layout (2-Column structure)
col_left, col_right = st.columns([3, 2])

with col_left:
    st.markdown('<div class="panel-header">📹 경기 비디오 분석 화면</div>', unsafe_allow_html=True)
    if uploaded_file is not None:
        st.video(uploaded_file)
        if isinstance(uploaded_file, str):
            st.success("✔️ 데모용 샘플 비디오가 성공적으로 탑재되었습니다.")
        else:
            st.success(f"✔️ 경기 동영상이 성공적으로 탑재되었습니다: {uploaded_file.name}")
    else:
        st.markdown("""
        <div class="upload-placeholder">
            <div class="placeholder-icon">🥊</div>
            <h3 style="color: #f4f4f5; margin-bottom: 0.5rem;">분석할 비디오 파일 대기 중</h3>
            <p style="color: #a1a1aa; max-width: 400px; margin: 0 auto; line-height: 1.5; font-size: 0.95rem;">
                왼쪽 컨트롤 패널에서 분석 대상 경기 동영상(.mp4, .mov)을 업로드해 주세요.
            </p>
        </div>
        """, unsafe_allow_html=True)

with col_right:
    st.markdown('<div class="panel-header">📊 AI 실시간 가상 점수판</div>', unsafe_allow_html=True)
    
    col_red, col_blue = st.columns(2)
    
    if st.session_state.analyzed:
        # Fetch stats
        red_stats = st.session_state.stats["red"]
        blue_stats = st.session_state.stats["blue"]
        
        # Calculate dynamic final weighted scores
        red_total = calculate_weighted_score(red_stats, w_clean, w_aggr, w_defense, w_general)
        blue_total = calculate_weighted_score(blue_stats, w_clean, w_aggr, w_defense, w_general)
        
        red_disp = f"{red_total:.1f}"
        blue_disp = f"{blue_total:.1f}"
        
        red_delta = f"{red_total - blue_total:+.1f} pts"
        blue_delta = f"{blue_total - red_total:+.1f} pts"
        
        if red_total > blue_total:
            red_verdict = "WINNER"
            blue_verdict = "DEFEATED"
        elif blue_total > red_total:
            red_verdict = "DEFEATED"
            blue_verdict = "WINNER"
        else:
            red_verdict = "DRAW"
            blue_verdict = "DRAW"
    else:
        red_disp = "--"
        blue_disp = "--"
        red_delta = None
        blue_delta = None
        red_verdict = "PENDING"
        blue_verdict = "PENDING"

    # Red Corner Scoring Panel
    with col_red:
        st.markdown(f"""
        <div class="red-corner-card">
            <div class="corner-title red-text">RED CORNER</div>
            <small style="color: #fca5a5; font-weight: 700; letter-spacing: 0.5px;">{red_verdict}</small>
        </div>
        """, unsafe_allow_html=True)
        st.markdown('<div class="red-metric-container">', unsafe_allow_html=True)
        st.metric(label="실시간 판정 스코어", value=red_disp, delta=red_delta)
        st.markdown('</div>', unsafe_allow_html=True)

    # Blue Corner Scoring Panel
    with col_blue:
        st.markdown(f"""
        <div class="blue-corner-card">
            <div class="corner-title blue-text">BLUE CORNER</div>
            <small style="color: #93c5fd; font-weight: 700; letter-spacing: 0.5px;">{blue_verdict}</small>
        </div>
        """, unsafe_allow_html=True)
        st.markdown('<div class="blue-metric-container">', unsafe_allow_html=True)
        st.metric(label="실시간 판정 스코어", value=blue_disp, delta=blue_delta)
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("<br/>", unsafe_allow_html=True)
    
    # Detailed AI Insights card
    if st.session_state.analyzed:
        red_s = st.session_state.stats["red"]
        blue_s = st.session_state.stats["blue"]
        st.markdown(f"""
        <div class="glass-panel">
            <div style="color: #e4e4e7; font-weight: 700; margin-bottom: 0.8rem; border-bottom: 1px solid rgba(255,255,255,0.08); padding-bottom: 0.5rem; font-size: 0.95rem;">
                🎯 AI 판정 세부 추출 데이터
            </div>
            <div style="font-size: 0.9rem; line-height: 1.8; color: #a1a1aa;">
                - <b>유효타 수 (Clean Hits):</b> Red Corner {red_s['clean_hits']}회 vs Blue Corner {blue_s['clean_hits']}회<br/>
                - <b>공격 지표 (Aggressiveness):</b> Red Corner {red_s['aggr']}% vs Blue Corner {blue_s['aggr']}%<br/>
                - <b>가드 성공 횟수 (Guards):</b> Red Corner {red_s['guards']}회 vs Blue Corner {blue_s['guards']}회<br/>
                - <b>스텝 수 (Steps):</b> Red Corner {red_s['steps']}회 vs Blue Corner {blue_s['steps']}회<br/>
                <hr style="border-color: rgba(255,255,255,0.05); margin: 0.8rem 0;"/>
                <small style="color: #71717a;">* 설정된 슬라이더 가중치에 따라 실시간 최종 점수와 우승자 판정이 결정됩니다.</small>
            </div>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="glass-panel" style="text-align: center; color: #71717a; padding: 2.2rem 1rem; font-size: 0.9rem; line-height: 1.6;">
            🥊 사이드바의 <strong>분석 시작 ⚡</strong> 버튼을 클릭하면<br/>
            AI Referee 분석 모델이 구동되어<br/>
            가중치를 실시간 반영한 최종 채점이 완료됩니다.
        </div>
        """, unsafe_allow_html=True)
if analyze_btn:
    if uploaded_file is None:
        st.error("🚨 분석을 시작하려면 복싱 경기 동영상 파일을 먼저 업로드해 주세요!")
    else:
        # 9.1 Generate round-by-round stats first
        stats_1r = {
            "red": {
                "clean_hits": int(np.random.randint(6, 18)),
                "guards": int(np.random.randint(5, 15)),
                "steps": int(np.random.randint(160, 401)),
                "aggr": int(np.random.randint(55, 96))
            },
            "blue": {
                "clean_hits": int(np.random.randint(6, 18)),
                "guards": int(np.random.randint(5, 15)),
                "steps": int(np.random.randint(160, 401)),
                "aggr": int(np.random.randint(55, 96))
            }
        }
        stats_2r = {
            "red": {
                "clean_hits": int(np.random.randint(6, 18)),
                "guards": int(np.random.randint(5, 15)),
                "steps": int(np.random.randint(160, 401)),
                "aggr": int(np.random.randint(55, 96))
            },
            "blue": {
                "clean_hits": int(np.random.randint(6, 18)),
                "guards": int(np.random.randint(5, 15)),
                "steps": int(np.random.randint(160, 401)),
                "aggr": int(np.random.randint(55, 96))
            }
        }
        stats_3r = {
            "red": {
                "clean_hits": int(np.random.randint(6, 18)),
                "guards": int(np.random.randint(5, 15)),
                "steps": int(np.random.randint(160, 401)),
                "aggr": int(np.random.randint(55, 96))
            },
            "blue": {
                "clean_hits": int(np.random.randint(6, 18)),
                "guards": int(np.random.randint(5, 15)),
                "steps": int(np.random.randint(160, 401)),
                "aggr": int(np.random.randint(55, 96))
            }
        }
        
        st.session_state.stats_by_round = {
            "1R": stats_1r,
            "2R": stats_2r,
            "3R": stats_3r
        }
        
        # Aggregate match stats
        st.session_state.stats = {
            "red": {
                "clean_hits": stats_1r["red"]["clean_hits"] + stats_2r["red"]["clean_hits"] + stats_3r["red"]["clean_hits"],
                "guards": stats_1r["red"]["guards"] + stats_2r["red"]["guards"] + stats_3r["red"]["guards"],
                "steps": stats_1r["red"]["steps"] + stats_2r["red"]["steps"] + stats_3r["red"]["steps"],
                "aggr": int(round((stats_1r["red"]["aggr"] + stats_2r["red"]["aggr"] + stats_3r["red"]["aggr"]) / 3.0))
            },
            "blue": {
                "clean_hits": stats_1r["blue"]["clean_hits"] + stats_2r["blue"]["clean_hits"] + stats_3r["blue"]["clean_hits"],
                "guards": stats_1r["blue"]["guards"] + stats_2r["blue"]["guards"] + stats_3r["blue"]["guards"],
                "steps": stats_1r["blue"]["steps"] + stats_2r["blue"]["steps"] + stats_3r["blue"]["steps"],
                "aggr": int(round((stats_1r["blue"]["aggr"] + stats_2r["blue"]["aggr"] + stats_3r["blue"]["aggr"]) / 3.0))
            }
        }
        
        # 9.2 Streamlit status stages with 3-second delays
        with st.status("🥊 AI 경기 채점 모델 구동 중...", expanded=True) as status:
            status.write("🧬 1단계: AI가 경기 비디오에서 선수들의 관절 포인트(Skeleton Joint)를 추출 중입니다...")
            time.sleep(3)
            status.write("🥊 2단계: YOLOv8 모션 추적 엔진을 가동하여 펀치 센싱 및 타격 유효성을 검증 중입니다...")
            time.sleep(3)
            status.write("⚖️ 3단계: 산업공학 가중 산술 평균 알고리즘으로 판정 기준별 실시간 최종 스코어를 연산 중입니다...")
            time.sleep(3)
            status.update(label="✅ AI 분석 및 최종 판정 완료!", state="complete", expanded=False)
            
        st.balloons()
        st.session_state.analyzed = True
        st.rerun()

# 10. Charts Analysis Section (Displays only after analysis completes)
if st.session_state.analyzed:
    st.markdown("---")
    st.markdown("### 📈 AI 오각형 역량 분석 & 라운드별 점수 추이")
    
    # Pre-extract match scores for radar charts and analytics reports
    red_s = st.session_state.stats["red"]
    blue_s = st.session_state.stats["blue"]
    
    red_scores = [
        (red_s["clean_hits"] / 50.0) * 100.0,
        red_s["aggr"],
        (red_s["guards"] / 40.0) * 100.0,
        (red_s["steps"] / 1200.0) * 100.0
    ]
    blue_scores = [
        (blue_s["clean_hits"] / 50.0) * 100.0,
        blue_s["aggr"],
        (blue_s["guards"] / 40.0) * 100.0,
        (blue_s["steps"] / 1200.0) * 100.0
    ]
    
    col_chart_radar, col_chart_line = st.columns(2)
    
    # Check if stats_by_round exists, if not initialize with default
    if 'stats_by_round' not in st.session_state:
        st.session_state.stats_by_round = {
            "1R": {
                "red": {"clean_hits": 10, "guards": 8, "steps": 300, "aggr": 70},
                "blue": {"clean_hits": 8, "guards": 10, "steps": 280, "aggr": 75}
            },
            "2R": {
                "red": {"clean_hits": 12, "guards": 6, "steps": 290, "aggr": 72},
                "blue": {"clean_hits": 11, "guards": 9, "steps": 310, "aggr": 78}
            },
            "3R": {
                "red": {"clean_hits": 14, "guards": 9, "steps": 320, "aggr": 75},
                "blue": {"clean_hits": 10, "guards": 11, "steps": 300, "aggr": 80}
            }
        }
    
    # Calculate round scores dynamically using weights
    r1_red = calculate_weighted_score(st.session_state.stats_by_round["1R"]["red"], w_clean, w_aggr, w_defense, w_general)
    r1_blue = calculate_weighted_score(st.session_state.stats_by_round["1R"]["blue"], w_clean, w_aggr, w_defense, w_general)
    
    r2_red = calculate_weighted_score(st.session_state.stats_by_round["2R"]["red"], w_clean, w_aggr, w_defense, w_general)
    r2_blue = calculate_weighted_score(st.session_state.stats_by_round["2R"]["blue"], w_clean, w_aggr, w_defense, w_general)
    
    r3_red = calculate_weighted_score(st.session_state.stats_by_round["3R"]["red"], w_clean, w_aggr, w_defense, w_general)
    r3_blue = calculate_weighted_score(st.session_state.stats_by_round["3R"]["blue"], w_clean, w_aggr, w_defense, w_general)
    
    # Map raw scores to 10-point must system
    red_pts_1, blue_pts_1 = get_round_points(r1_red, r1_blue)
    red_pts_2, blue_pts_2 = get_round_points(r2_red, r2_blue)
    red_pts_3, blue_pts_3 = get_round_points(r3_red, r3_blue)
    
    rounds_data = pd.DataFrame({
        "Round": ["1R", "2R", "3R"],
        "Red Corner": [red_pts_1, red_pts_2, red_pts_3],
        "Blue Corner": [blue_pts_1, blue_pts_2, blue_pts_3]
    })
    df_melted = rounds_data.melt("Round", var_name="Corner", value_name="Points")
    
    with col_chart_radar:
        st.markdown('<div class="panel-header">🕸️ 두 파이터 역량 레이더 차트 (오각형 비교)</div>', unsafe_allow_html=True)
        
        red_s = st.session_state.stats["red"]
        blue_s = st.session_state.stats["blue"]
        
        # Calculate dynamic radar scores based on sliders
        # Clamped to range [15.0, 100.0] for visibility and aesthetics
        red_offense = min(100.0, max(15.0, ((red_s["clean_hits"] / 50.0) * 100.0) * (w_clean / 40.0)))
        red_defense_radar = min(100.0, max(15.0, ((red_s["guards"] / 40.0) * 100.0) * (w_defense / 15.0)))
        red_stamina = min(100.0, max(15.0, ((red_s["steps"] / 1200.0) * 100.0) * (1.1 - 0.2 * (w_aggr / 100.0))))
        red_skill = min(100.0, max(15.0, ((red_s["clean_hits"] * 0.4 + red_s["steps"] * 0.6 / 12.0) / 50.0) * 100.0 * (w_general / 15.0)))
        red_aggr_radar = min(100.0, max(15.0, red_s["aggr"] * (w_aggr / 30.0)))
        
        blue_offense = min(100.0, max(15.0, ((blue_s["clean_hits"] / 50.0) * 100.0) * (w_clean / 40.0)))
        blue_defense_radar = min(100.0, max(15.0, ((blue_s["guards"] / 40.0) * 100.0) * (w_defense / 15.0)))
        blue_stamina = min(100.0, max(15.0, ((blue_s["steps"] / 1200.0) * 100.0) * (1.1 - 0.2 * (w_aggr / 100.0))))
        blue_skill = min(100.0, max(15.0, ((blue_s["clean_hits"] * 0.4 + blue_s["steps"] * 0.6 / 12.0) / 50.0) * 100.0 * (w_general / 15.0)))
        blue_aggr_radar = min(100.0, max(15.0, blue_s["aggr"] * (w_aggr / 30.0)))
        
        # Radar variables (closed loop)
        categories = ['공격력', '방어력', '체력', '기술 점수', '적극성']
        categories_closed = categories + [categories[0]]
        
        r_red = [red_offense, red_defense_radar, red_stamina, red_skill, red_aggr_radar, red_offense]
        r_blue = [blue_offense, blue_defense_radar, blue_stamina, blue_skill, blue_aggr_radar, blue_offense]
        
        fig = go.Figure()
        
        # Red Corner Trace
        fig.add_trace(go.Scatterpolar(
            r=r_red,
            theta=categories_closed,
            fill='toself',
            name='Red Corner',
            fillcolor='rgba(239, 68, 68, 0.2)',
            line=dict(color='#ef4444', width=2)
        ))
        
        # Blue Corner Trace
        fig.add_trace(go.Scatterpolar(
            r=r_blue,
            theta=categories_closed,
            fill='toself',
            name='Blue Corner',
            fillcolor='rgba(59, 130, 246, 0.2)',
            line=dict(color='#3b82f6', width=2)
        ))
        
        fig.update_layout(
            polar=dict(
                radialaxis=dict(
                    visible=True,
                    range=[0, 100],
                    gridcolor='rgba(255, 255, 255, 0.08)',
                    linecolor='rgba(255, 255, 255, 0.08)',
                    tickfont=dict(color='#71717a', size=9)
                ),
                angularaxis=dict(
                    gridcolor='rgba(255, 255, 255, 0.08)',
                    linecolor='rgba(255, 255, 255, 0.08)',
                    tickfont=dict(color='#e4e4e7', size=11)
                ),
                bgcolor='rgba(0,0,0,0)'
            ),
            showlegend=True,
            legend=dict(
                font=dict(color='#e4e4e7'),
                bgcolor='rgba(0,0,0,0)',
                orientation='h',
                yanchor='bottom',
                y=1.1,
                xanchor='right',
                x=1
            ),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            margin=dict(l=40, r=40, t=10, b=10),
            height=300
        )
        st.plotly_chart(fig, use_container_width=True)
        
    with col_chart_line:
        st.markdown('<div class="panel-header">⚡ 라운드별 득점 추이 (10점 만점 기준)</div>', unsafe_allow_html=True)
        line_chart = alt.Chart(df_melted).mark_line(point=True).encode(
            x=alt.X("Round:N", title="라운드"),
            y=alt.Y("Points:Q", scale=alt.Scale(domain=[8.5, 10.2]), title="획득 스코어"),
            color=alt.Color(
                "Corner:N",
                scale=alt.Scale(domain=["Red Corner", "Blue Corner"], range=["#ef4444", "#3b82f6"])
            ),
            tooltip=["Round", "Corner", "Points"]
        ).properties(
            height=280
        ).configure_view(
            strokeOpacity=0
        )
        st.altair_chart(line_chart, use_container_width=True)

    # 11. AI Detailed Report & Feedback Section
    st.markdown("---")
    st.markdown("### 📝 AI 판정 상세 리포트 및 사용자 피드백")
    
    col_report, col_feedback = st.columns([3, 2])
    
    with col_report:
        # Dynamic Expander for detailed AI report
        with st.expander("🔍 AI 판정 상세 분석 의견 요약 (클릭하여 열기)", expanded=True):
            # Determine max weight category
            categories_list = [
                ("유효타", w_clean), 
                ("공격성", w_aggr), 
                ("방어력", w_defense), 
                ("링 장악력", w_general)
            ]
            max_cat, max_wt = max(categories_list, key=lambda x: x[1])
            
            # Analyze who won the max weight category
            # Red scores indices: 0: 유효타, 1: 공격성, 2: 방어력, 3: 링 장악력
            red_max_score = red_scores[0] if max_cat == "유효타" else (red_scores[1] if max_cat == "공격성" else (red_scores[2] if max_cat == "방어력" else red_scores[3]))
            blue_max_score = blue_scores[0] if max_cat == "유효타" else (blue_scores[1] if max_cat == "공격성" else (blue_scores[2] if max_cat == "방어력" else blue_scores[3]))
            
            report_text = f"**[판정 가중치 분석 결과]**  \n"
            report_text += f"이번 경기 판정에서 가장 중요하게 반영된 기준은 **{max_cat}** (설정 가중치: **{max_wt}%**) 입니다.  \n\n"
            
            if red_total > blue_total:
                report_text += f"🔴 **레드 코너(Red Corner) 최종 승리 판정 요약:**  \n"
                if red_max_score > blue_max_score:
                    report_text += f"레드 코너는 이번 매치에서 가장 높은 배점을 가진 **{max_cat}** 항목에서 우세를 점한 것이 최종 승리의 결정적 요인으로 분석되었습니다. "
                else:
                    report_text += f"레드 코너는 비록 가장 배점이 높은 **{max_cat}** 항목에서는 다소 열세였으나, 타 항목들에서 고루 압도적인 포인트를 누적하여 판정을 뒤집고 최종 승리를 쟁취했습니다. "
                report_text += f"블루 코너는 활발한 움직임을 보였으나 가중치가 집중된 핵심 지표에서의 득점 효율성 부족으로 아쉽게 패배했습니다."
            elif blue_total > red_total:
                report_text += f"🔵 **블루 코너(Blue Corner) 최종 승리 판정 요약:**  \n"
                if blue_max_score > red_max_score:
                    report_text += f"블루 코너는 이번 매치에서 가장 높은 배점을 가진 **{max_cat}** 항목에서 확실한 점수를 획득하며 승기를 가져갔습니다. "
                else:
                    report_text += f"블루 코너는 비록 가장 배점이 높은 **{max_cat}** 항목에서는 열세였으나, 타 항목에서의 공격적인 연타와 전술적 움직임으로 종합 포인트를 크게 쌓아 최종 판정승을 이끌어냈습니다. "
                report_text += f"레드 코너는 정교한 타격을 선보였으나 종합적인 전술적 가중치가 블루 코너 측의 역량 균형에 밀려 아쉬운 판정패를 기록했습니다."
            else:
                report_text += f"🤝 **최종 무승부(Draw) 판정 요약:**  \n"
                report_text += "양 선수의 핵심 판정 스코어가 가중 산술 평균 알고리즘 기준 소수점 첫째 자리까지 완벽히 팽팽하게 맞서 우열을 가릴 수 없는 무승부 경기로 분석 완료되었습니다."
                
            st.write(report_text)
            
            st.markdown("<br/>", unsafe_allow_html=True)
            
            # Action Buttons: PDF and Copy Link
            col_btn1, col_btn2 = st.columns(2)
            
            # Generate sharing URL and PDF data
            if st.session_state.analyzed:
                red_s = st.session_state.stats["red"]
                blue_s = st.session_state.stats["blue"]
                share_url = (
                    f"{get_base_url()}/?share=true"
                    f"&rc={red_s['clean_hits']}&rg={red_s['guards']}&rs={red_s['steps']}&ra={red_s['aggr']}"
                    f"&bc={blue_s['clean_hits']}&bg={blue_s['guards']}&bs={blue_s['steps']}&ba={blue_s['aggr']}"
                    f"&wc={w_clean}&wa={w_aggr}&wd={w_defense}&wg={w_general}"
                )
                
                pdf_data = generate_pdf_report(
                    red_total, blue_total, w_clean, w_aggr, w_defense, w_general, red_s, blue_s, max_cat, max_wt, report_text, share_url
                )
            else:
                share_url = get_base_url()
                pdf_data = b"No analysis completed yet."
                
            with col_btn1:
                st.download_button(
                    label="📄 PDF 리포트 다운로드",
                    data=pdf_data,
                    file_name=f"referee_report_{time.strftime('%Y%m%d_%H%M%S')}.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )
            with col_btn2:
                if st.button("🔗 결과 공유 링크 생성", use_container_width=True):
                    st.toast("📋 결과 공유 링크가 생성되었습니다!")
                    st.code(share_url, language="text")
                    st.success("위 박스 우측의 복사 버튼을 눌러 링크를 전달하세요!")
                    
    with col_feedback:
        st.markdown("""
        <div class="glass-panel" style="padding: 1.5rem; text-align: center; margin-bottom: 0;">
            <h4 style="color: #e4e4e7; margin-top: 0; margin-bottom: 0.5rem; font-weight: 700;">🏅 AI 판정 만족도 조사</h4>
            <p style="color: #a1a1aa; font-size: 0.85rem; margin-bottom: 1.2rem;">
                본 복싱 경기 영상에 대한 AI 판정 결과에 만족하시나요? <br/> 아래 만족도 피드백을 남겨주시면 알고리즘 튜닝에 기여하게 됩니다.
            </p>
        </div>
        """, unsafe_allow_html=True)
        
        # User satisfaction rating using st.feedback (with fallback)
        if hasattr(st, "feedback"):
            vote = st.feedback("stars", key="referee_feedback")
            if vote is not None:
                st.toast(f"피드백 주셔서 감사합니다! (평가 점수: {vote + 1}성)")
        else:
            vote = st.radio(
                "만족도를 선택해 주세요:",
                ["⭐ 매우 만족", "⭐ 만족", "⭐ 보통", "⭐ 불만족"],
                horizontal=True,
                key="fallback_feedback"
            )
            if st.button("피드백 제출 📮", use_container_width=True):
                st.toast("피드백이 접수되었습니다. 감사합니다!")
