"""
modular_safety.py — 모듈러 건축 안전 가설물 물량·배치 산출기
아주대학교 프리팹 건축 시스템 과목 (조봉호 교수)

■ 도구 정체성
  모듈 치수·건물 구성을 입력하면, 양중 공정 단계(사전배치/양중/설치후)별로
  ① 안전 가설물을 "어디에" 배치할지(배치도)와
  ② "얼마나" 필요한지(물량·산출식·출처)를
  하나의 산출 엔진(build_boq)에서 동시에 생성하여 배치도와 물량이 항상 일치한다.

■ 데이터 근거 / 출처 (주요 수치는 코드 주석에 강의자료 페이지 p.xx 명시)
  · 프리팹 건축 시스템 강의자료 "06_모듈러 건축 현장 시공"(2026)
  · Design in Modular Construction, CRC Press, 2014
  · 모듈러 건축의 이해, 구미서관, 2022
  · 세종 5-1 블록 시공계획서(현대엔지니어링) — 안전관리계획(p.105·106)
  · KOSHA GUIDE C-27-2023 / 산업안전보건기준에관한규칙 / KCS 21 70 05:2021
"""
import math

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="모듈러 안전 가설물 물량·배치 산출기", layout="wide")

PHASES = ["설치 전 (사전배치)", "설치 중 (양중)", "설치 후 (즉시)"]

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📋 입력 조건")

    st.subheader("① 모듈 치수")
    # 기본값: 용인영덕 공동주택(13층) 실증 모듈 — 강의자료 p.103
    #   폭 3,305mm / 높이 3,250mm / 길이 9,500mm / 중량 25t
    mod_w = st.number_input("모듈 폭 (m)", 2.5, 4.0, 3.30, 0.05)
    mod_h = st.number_input("모듈 층고 (m)", 2.5, 3.5, 3.25, 0.05)
    mod_l = st.number_input("모듈 길이 (m)", 6.0, 16.0, 9.50, 0.10)
    mod_weight = st.number_input("모듈 중량 (ton)", 10.0, 40.0, 25.0, 0.5)
    st.caption("기본값 출처: 용인영덕 공동주택(13층) 실증, 강의자료 p.103")

    st.subheader("② 건물 구성")
    n_floors = st.slider("지상 층수", 1, 15, 4)
    layout_type = st.selectbox(
        "배치 형식", ["중복도형 (복도 양옆 2열)", "편복도형 (1열)"]
    )
    n_mod_per_row = st.slider("열당 모듈 수", 1, 10, 6)
    if layout_type.startswith("중복도"):
        n_rows = 2
        corridor_w = st.number_input("복도 폭 (m)", 1.2, 3.0, 1.8, 0.1)
    else:
        n_rows = 1
        corridor_w = 0.0
    orient = st.selectbox(
        "모듈 방향",
        ["모듈 길이 ⟂ 복도 (실제 배치, 기본)", "모듈 길이 ∥ 복도 (기존)"],
    )
    perp = orient.startswith("모듈 길이 ⟂")
    st.caption("복도형: 룸 모듈을 복도 양옆에 배열. 실제 중복도형은 모듈 "
               "긴 축이 복도와 직각 (강의 5.Corridor supports p.43)")

    st.divider()
    st.caption(
        "참조 기준 / 출처\n"
        "· 프리팹 건축 시스템 강의자료(아주대 조봉호, 2026)\n"
        "· Design in Modular Construction, CRC Press, 2014\n"
        "· 모듈러 건축의 이해, 구미서관, 2022\n"
        "· 세종 5-1 블록 시공계획서(현대엔지니어링)\n"
        "· KOSHA GUIDE C-27-2023 / 산업안전보건기준규칙 / KCS 21 70 05:2021"
    )


# ══════════════════════════════════════════════════════════════════════════════
#  산출 엔진 (배치도 + 물량의 단일 소스)
# ══════════════════════════════════════════════════════════════════════════════
def build_boq(n_floors, n_rows, n_mod, mod_w, mod_l, corridor_w):
    """공정 단계별 안전 가설물 물량을 산출한다.

    반환: (boq, perim)
      boq[phase] = [ {항목, color, 수량, 단위, 산출식, 출처, 배치}, ... ]
    배치도 범례(배치)와 물량표(수량·산출식·출처)가 모두 이 결과에서 생성되어
    항상 일치한다.

    n_rows  : 모듈 열 수 (1=편복도형, 2=중복도형 복도 양옆)
    n_mod   : 열당 모듈 수
    corridor_w : 복도 폭(m), 편복도형이면 0
    perim   : 한 층 건물 외주부 둘레
    """
    total_len = n_mod * mod_l                       # 길이 방향
    total_depth = n_rows * mod_w + corridor_w        # 폭 방향(복도 포함)
    perim = 2 * (total_len + total_depth)
    n_mod_floor = n_rows * n_mod                      # 층당 모듈 수
    n_total = n_floors * n_mod_floor
    rail_posts = math.ceil(perim / 1.8) + 1          # 난간기둥 간격 1.8m
    fence_len = round(2 * math.pi * 5, 1)            # 배타구역 r=5m 펜스 둘레
    rows_txt = f"{n_rows}열" + ("(복도 양옆)" if n_rows == 2 else "")

    boq = {
        "설치 전 (사전배치)": [
            dict(항목="추락방지망 (Net #4)", color="#0099FF",
                 수량=round(perim * 3 * n_floors, 1), 단위="m²",
                 산출식=f"외주 둘레 {perim:.1f}m × 내민 3m × {n_floors}층",
                 출처="KOSHA GUIDE C-27-2023 / C-31",
                 배치="외주부 하부 전개 완료 후 양중 허가"),
            dict(항목="안전생명줄 (Φ16mm)", color="#FF8800",
                 수량=round(n_rows * n_mod * mod_l * 2 * n_floors, 1), 단위="m",
                 산출식=f"{total_len:.1f}m × 2열 × {rows_txt} × {n_floors}층",
                 출처="KS F 8006 / 강의 p.106",
                 배치="모듈 상부 2열 수평 설치"),
            dict(항목="아이볼트 M20 (사용하중 17t)", color="#FF8800",
                 수량=n_mod_floor * 2 * n_floors, 단위="개",
                 산출식=f"층당 모듈 {n_mod_floor}개({rows_txt}) × 2개소 × {n_floors}층",
                 출처="강의 p.106 (M20, 17t, 90°변동없음)",
                 배치="생명줄 앵커, 사용 전 하중시험"),
            dict(항목="임시 가설계단", color="#AA44CC",
                 수량=n_floors, 단위="세트",
                 산출식=f"층당 1세트 × {n_floors}층",
                 출처="KOSHA GUIDE C-27-2023",
                 배치="동측 외부, 층간 이동 전용 통로"),
            dict(항목="크레인 배타구역 펜스 (r=5m)", color="#FFDD00",
                 수량=fence_len, 단위="m",
                 산출식="2π × 반경 5m (이동식·재사용)",
                 출처="KOSHA GUIDE C-27-2023",
                 배치="펜스+경보장치, 양중 중 출입금지"),
            dict(항목="양중 신호수·출입통제인", color="#FF44FF",
                 수량=1, 단위="인",
                 산출식="크레인 1대당 전담 1인",
                 출처="강의 p.105",
                 배치="크레인↔현장 신호 전담"),
        ],
        "설치 중 (양중)": [
            dict(항목="밸런스빔 (2m×3.1m)", color="#FFD700",
                 수량=max(1, n_mod_floor // 6 + 1), 단위="대",
                 산출식=f"max(1, 층당 모듈 {n_mod_floor}//6 + 1) — 재사용",
                 출처="강의 p.67·105",
                 배치="4점 양중 균형 유지, 사전 확인"),
            dict(항목="양중용 러그", color="#FFD700",
                 수량=4 * n_total, 단위="개",
                 산출식=f"4개소 × 모듈 {n_total}개",
                 출처="강의 p.105·106",
                 배치="모듈 착지 후 해체"),
            dict(항목="와이어로프 세트 (인양빔계)", color="#FFD700",
                 수량=4 * n_total, 단위="세트",
                 산출식=f"4점 × 모듈 {n_total}개 (사용 전 안전율≥2 하중시험)",
                 출처="강의 p.67",
                 배치="손상 시 즉시 교체"),
        ],
        "설치 후 (즉시)": [
            dict(항목="안전난간대 (상부대+중간대)", color="#FF4444",
                 수량=round(perim * 2 * n_floors, 1), 단위="m",
                 산출식=f"외주 둘레 {perim:.1f}m × 2단(상부 1.2m·중간 0.6m) × {n_floors}층",
                 출처="산업안전보건기준규칙 §13",
                 배치="설치 직후 외주부 전체(난간+로프 2중)"),
            dict(항목="난간기둥 (H=1.2m 강관)", color="#FF4444",
                 수량=rail_posts * n_floors, 단위="개",
                 산출식=f"(⌈{perim:.1f}÷1.8⌉+1) × {n_floors}층 (간격 1.8m)",
                 출처="산업안전보건기준규칙 §13",
                 배치="기둥 간격 1.8m"),
            dict(항목="발끝막이판 (Toe board)", color="#FF4444",
                 수량=round(perim * n_floors, 1), 단위="m",
                 산출식=f"외주 둘레 {perim:.1f}m × {n_floors}층",
                 출처="산업안전보건기준규칙 §13",
                 배치="난간 하부, 자재 낙하 방지"),
            dict(항목="Gap 덮개판 (t=3.2mm)", color="#888888",
                 수량=max(0, n_mod - 1) * n_rows * n_floors, 단위="개소",
                 산출식=f"열당 모듈간 {max(0, n_mod-1)}개소 × {rows_txt} × {n_floors}층",
                 출처="현장 표준(볼트 고정)",
                 배치="모듈간, 설치 직후"),
            dict(항목="임시 가새 (단부)", color="#00CC44",
                 수량=2 * n_rows * n_floors, 단위="개소",
                 산출식=f"열당 단부 2개소 × {rows_txt} × {n_floors}층",
                 출처="구조 안정(접합 확정 전)",
                 배치="단부 모듈 X-브레이스"),
        ],
    }
    return boq, perim


def check_transport(w, h, l, wt):
    """도로법 운행제한 검토.

    근거: 강의자료 6.Transport of modules(p.47)
      - 일반 운행제한: 폭 2.5m / 높이 4.0m / 길이 16.7m / 축하중 10t / 총중량 40t
      - 제한차량 운행허가(ospermit.go.kr) 서울시 예: 길이 19m / 폭 3.4m / 높이 4.5m / 40t
    """
    issues, permits = [], []
    ok = True
    if w > 2.5:
        issues.append(f"폭 {w:.2f}m > 2.5m (일반 운행제한)")
        if w <= 3.4:
            permits.append(f"폭 {w:.2f}m → 제한차량 운행허가 필요 (허가 한도 3.4m)")
        else:
            ok = False
            issues[-1] += " ※ 허가 한도 3.4m 초과 — 운반 불가"
    if h > 4.0:
        issues.append(f"높이 {h:.2f}m > 4.0m (일반 운행제한)")
        if h <= 4.5:
            permits.append(f"높이 {h:.2f}m → 허가 노선 지정 필요 (허가 한도 4.5m)")
        else:
            ok = False
            issues[-1] += " ※ 허가 한도 4.5m 초과 — 운반 불가"
    if l > 16.7:
        issues.append(f"길이 {l:.2f}m > 16.7m (일반 운행제한)")
        if l <= 19.0:
            permits.append(f"길이 {l:.2f}m → 제한차량 운행허가 필요 (허가 한도 19m)")
        else:
            ok = False
            issues[-1] += " ※ 허가 한도 19m 초과 — 운반 불가"
    if wt > 40.0:
        issues.append(f"총중량 {wt:.1f}t > 40t — 운반 불가 (축하중 10t·총중량 40t 기준)")
        ok = False
    return ok, issues, permits


def make_safety_map(n_rows, n_mod, mod_w, mod_l, corridor_w, phase, floor_no):
    """2D 상부 평면도: 안전 가설물 배치 위치 시각화.

    n_rows : 모듈 열 수 (1=편복도형, 2=중복도형 복도 양옆)
    배치 항목/색상은 build_boq의 정의와 일치한다(배치=물량 일관성).
    """
    G = 0.06  # 모듈간 시각적 간격
    total_x = n_mod * (mod_l + G) - G
    total_y = n_rows * mod_w + corridor_w        # 폭 방향 전체(복도 포함)
    row_y0 = [0.0] if n_rows == 1 else [0.0, mod_w + corridor_w]
    crane_x = total_x + 8.0
    crane_y = total_y / 2.0

    fig = go.Figure()

    # 배경
    fig.add_shape(type="rect", x0=-5, y0=-5, x1=crane_x + 12, y1=total_y + 5,
                  fillcolor="#111827", line_color="#1f2937")

    # 현장 부지 경계 (점선)
    fp = 2.5
    sx = [-fp, total_x + fp, total_x + fp, -fp, -fp]
    sy = [-fp, -fp, total_y + fp, total_y + fp, -fp]
    fig.add_trace(go.Scatter(x=sx, y=sy, mode="lines",
        line=dict(color="#555566", width=1.5, dash="longdash"),
        name="현장 부지 경계", hoverinfo="name"))

    # 복도 (중복도형) — 두 열 사이
    if n_rows == 2:
        fig.add_shape(type="rect", x0=0, y0=mod_w, x1=total_x, y1=mod_w + corridor_w,
                      fillcolor="rgba(120,120,140,0.18)",
                      line=dict(color="#888899", width=1, dash="dot"))
        fig.add_annotation(x=total_x / 2, y=mod_w + corridor_w / 2,
                           text=f"복도 (W={corridor_w:.1f}m)", showarrow=False,
                           font=dict(color="#aab", size=10))

    # 모듈 박스 (열 × 모듈)
    mod_fill = {"설치 전 (사전배치)": "#1e3a5f", "설치 중 (양중)": "#2b5ea7", "설치 후 (즉시)": "#2b5ea7"}
    for r, by in enumerate(row_y0):
        for m in range(n_mod):
            x0 = m * (mod_l + G)
            x1 = x0 + mod_l
            fig.add_shape(type="rect", x0=x0, y0=by, x1=x1, y1=by + mod_w,
                          fillcolor=mod_fill[phase], opacity=0.80,
                          line=dict(color="#7aaddd", width=1.5))
            tag = f"M{m+1}" if n_rows == 1 else f"{chr(65+r)}{m+1}"
            fig.add_annotation(x=(x0 + x1) / 2, y=by + mod_w / 2, text=tag,
                               showarrow=False, font=dict(color="white", size=10))

    # 크레인 심볼
    fig.add_trace(go.Scatter(x=[crane_x], y=[crane_y], mode="markers+text",
        marker=dict(symbol="triangle-up", color="#FFD700", size=18,
                    line=dict(color="white", width=1)),
        text=["크레인"], textposition="top center",
        textfont=dict(color="#FFD700", size=9),
        name="크레인 (양중 위치)",
        hovertemplate="크레인 양중 위치<br>반경 5m 배타구역<extra></extra>"))

    # ─── 설치 전 (사전배치) ──────────────────────────────────────────
    if phase == "설치 전 (사전배치)":
        net_off = 1.1
        for seg in [
            (-net_off, -net_off, total_x + net_off, -net_off),
            (-net_off, total_y + net_off, total_x + net_off, total_y + net_off),
            (-net_off, -net_off, -net_off, total_y + net_off),
            (total_x + net_off, -net_off, total_x + net_off, total_y + net_off),
        ]:
            fig.add_shape(type="line", x0=seg[0], y0=seg[1], x1=seg[2], y1=seg[3],
                          line=dict(color="#0099FF", width=2.5, dash="dot"))

        ebx, eby = [], []
        for by in row_y0:
            for yf in [0.28, 0.72]:
                yl = by + mod_w * yf
                fig.add_shape(type="line", x0=0, y0=yl, x1=total_x, y1=yl,
                              line=dict(color="#FF8800", width=2.5))
            for m in range(n_mod):
                mx = m * (mod_l + G) + mod_l / 2
                for yf in [0.28, 0.72]:
                    ebx.append(mx)
                    eby.append(by + mod_w * yf)
        fig.add_trace(go.Scatter(x=ebx, y=eby, mode="markers",
            marker=dict(symbol="circle", color="#FF8800", size=9,
                        line=dict(color="white", width=1)),
            name="아이볼트 M20",
            hovertemplate="아이볼트 M20<br>안전생명줄 앵커<extra></extra>"))

        fig.add_trace(go.Scatter(
            x=[total_x + 1.5], y=[-2.0],
            mode="markers+text",
            marker=dict(symbol="square", color="#AA44CC", size=14),
            text=["가설계단"], textposition="bottom center",
            textfont=dict(color="#AA44CC", size=8),
            name="임시 가설계단",
            hovertemplate="임시 가설계단<br>층간 이동 전용 통로<extra></extra>"))

        theta = np.linspace(0, 2 * math.pi, 72)
        er = 5.0
        fig.add_trace(go.Scatter(
            x=crane_x + er * np.cos(theta),
            y=crane_y + er * np.sin(theta),
            mode="lines", line=dict(color="#FFDD00", width=2, dash="dash"),
            name="배타구역 경계", hoverinfo="name"))
        nf_pts = 12
        fa = np.linspace(0, 2 * math.pi, nf_pts, endpoint=False)
        fig.add_trace(go.Scatter(
            x=crane_x + er * np.cos(fa),
            y=crane_y + er * np.sin(fa),
            mode="markers",
            marker=dict(symbol="x-thin-open", color="#FFDD00", size=10),
            name="이동식 펜스 기둥",
            hovertemplate="이동식 펜스 기둥<extra></extra>"))

        fig.add_trace(go.Scatter(
            x=[total_x + 2.0], y=[total_y + 1.8],
            mode="markers+text",
            marker=dict(symbol="diamond", color="#FF44FF", size=14),
            text=["신호수"], textposition="top right",
            textfont=dict(color="#FF44FF", size=9),
            name="양중 신호수",
            hovertemplate="양중 유도 신호수<br>크레인↔현장 전담<extra></extra>"))

    # ─── 설치 중 (양중) ──────────────────────────────────────────────
    elif phase == "설치 중 (양중)":
        # 가장 안쪽(크레인측) 열의 마지막 모듈을 착지 구역으로 강조
        by = row_y0[-1]
        lx0 = (n_mod - 1) * (mod_l + G)
        fig.add_shape(type="rect",
                      x0=lx0 - 0.2, y0=by - 0.2, x1=lx0 + mod_l + 0.2, y1=by + mod_w + 0.2,
                      line=dict(color="#FFFF00", width=3),
                      fillcolor="rgba(255,255,0,0.07)")
        fig.add_annotation(x=lx0 + mod_l / 2, y=by + mod_w + 0.7,
                           text="▼ 양중 착지 구역", showarrow=False,
                           font=dict(color="#FFFF00", size=11))

        theta = np.linspace(0, 2 * math.pi, 72)
        er = 5.0
        fig.add_trace(go.Scatter(
            x=crane_x + er * np.cos(theta),
            y=crane_y + er * np.sin(theta),
            mode="lines", line=dict(color="#FF4444", width=3),
            fill="toself", fillcolor="rgba(255,68,68,0.10)",
            name="배타구역 (활성)", hoverinfo="name"))

        fig.add_trace(go.Scatter(
            x=[crane_x, lx0 + mod_l / 2],
            y=[crane_y, by + mod_w / 2],
            mode="lines", line=dict(color="#FFD700", width=2, dash="dot"),
            name="와이어로프 경로", hoverinfo="name"))

        fig.add_shape(type="rect", x0=0, y0=-2.5, x1=total_x, y1=-0.4,
                      fillcolor="rgba(255,100,68,0.10)",
                      line=dict(color="#FF6644", width=1.5, dash="dash"))
        fig.add_annotation(x=total_x / 2, y=-1.4,
                           text="◀ 작업자 대피 대기 구역 ▶",
                           showarrow=False, font=dict(color="#FF9966", size=9))

        fig.add_trace(go.Scatter(
            x=[total_x + 2.0], y=[total_y + 1.8],
            mode="markers+text",
            marker=dict(symbol="diamond", color="#FF44FF", size=14),
            text=["신호수"], textposition="top right",
            textfont=dict(color="#FF44FF", size=9),
            name="양중 신호수", hoverinfo="name"))

    # ─── 설치 후 (즉시) ──────────────────────────────────────────────
    elif phase == "설치 후 (즉시)":
        rc = "#FF4444"
        # 안전난간: 건물 외주부 4변
        for seg in [
            (0, total_y, total_x, total_y),
            (0, 0, total_x, 0),
            (0, 0, 0, total_y),
            (total_x, 0, total_x, total_y),
        ]:
            fig.add_shape(type="line", x0=seg[0], y0=seg[1], x1=seg[2], y1=seg[3],
                          line=dict(color=rc, width=5))

        for r, by in enumerate(row_y0):
            # Gap 덮개판 — 열별 모듈간
            for m in range(n_mod - 1):
                gx = (m + 1) * (mod_l + G) - G
                fig.add_shape(type="rect", x0=gx, y0=by, x1=gx + G, y1=by + mod_w,
                              fillcolor="#888888", opacity=0.95, line_color="white")
            # 임시 가새 — 열별 양 단부
            lbx = mod_l * 0.4
            fig.add_shape(type="line", x0=0, y0=by, x1=lbx, y1=by + mod_w,
                          line=dict(color="#00CC44", width=2.5))
            fig.add_shape(type="line", x0=0, y0=by + mod_w, x1=lbx, y1=by,
                          line=dict(color="#00CC44", width=2.5))
            rbx0 = (n_mod - 1) * (mod_l + G) + mod_l * 0.6
            rbx1 = (n_mod - 1) * (mod_l + G) + mod_l
            fig.add_shape(type="line", x0=rbx0, y0=by, x1=rbx1, y1=by + mod_w,
                          line=dict(color="#00CC44", width=2.5))
            fig.add_shape(type="line", x0=rbx0, y0=by + mod_w, x1=rbx1, y1=by,
                          line=dict(color="#00CC44", width=2.5))

        ebx, eby = [], []
        for by in row_y0:
            for m in range(n_mod):
                mx = m * (mod_l + G) + mod_l / 2
                for yf in [0.28, 0.72]:
                    ebx.append(mx)
                    eby.append(by + mod_w * yf)
        fig.add_trace(go.Scatter(x=ebx, y=eby, mode="markers",
            marker=dict(symbol="circle-open", color="#FF8800", size=9,
                        line=dict(color="#FF8800", width=2)),
            name="아이볼트 M20 (차층 준비)",
            hovertemplate="아이볼트 M20<br>다음 층 생명줄 앵커<extra></extra>"))

    # ── 레이아웃 ──────────────────────────────────────────────────────
    x_max = crane_x + 10 if phase != "설치 후 (즉시)" else total_x + 5
    fig.update_layout(
        xaxis=dict(range=[-4, x_max], showgrid=False, zeroline=False,
                   title="길이 방향 (m)", title_font=dict(size=11)),
        yaxis=dict(range=[-4.5, total_y + 5], showgrid=False, zeroline=False,
                   title="폭 방향 (m)", title_font=dict(size=11)),
        paper_bgcolor="#0e1117", plot_bgcolor="#111827",
        font_color="white", height=500,
        title=dict(text=f"{floor_no}층 — {phase}", font=dict(size=14, color="white")),
        legend=dict(bgcolor="rgba(20,24,33,0.92)", bordercolor="#666",
                    borderwidth=1, font=dict(color="white", size=11)),
        margin=dict(l=60, r=20, t=55, b=45),
    )
    return fig


def _add_box(acc, x0, x1, y0, y1, z0, z1):
    """축에 정렬된 직육면체를 Mesh3d 누적 버퍼에 추가."""
    o = len(acc["x"])
    vs = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
          (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    for vx, vy, vz in vs:
        acc["x"].append(vx); acc["y"].append(vy); acc["z"].append(vz)
    faces = [(0,1,2),(0,2,3),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
             (3,2,6),(3,6,7),(0,3,7),(0,7,4),(1,2,6),(1,6,5)]
    for a, b, c in faces:
        acc["i"].append(o+a); acc["j"].append(o+b); acc["k"].append(o+c)


def _rect_corners(total_x, total_y):
    return [(0, 0), (total_x, 0), (total_x, total_y), (0, total_y), (0, 0)]


def make_3d_scene(n_floors, n_rows, n_mod, mod_w, mod_l, mod_h, corridor_w,
                  current_floor, show_rail, show_net, show_hazard):
    """건물 전체 3D + 단계별 안전 가설물/위험구역.

    current_floor: 0=기초, 1..n = 현재 시공(양중) 중인 층.
      · 완료 층(1..c-1): 안전난간 설치 완료(녹색)
      · 작업 층(c): 모듈 설치됨, 외주 단부 위험(빨강) — 난간 미설치
      · 추락방지망: 작업 층 한 단 아래(파랑, 외부 3m 내민)
    """
    G, Gz = 0.06, 0.05
    H = mod_h + Gz
    total_x = n_mod * (mod_l + G) - G
    total_y = n_rows * mod_w + corridor_w
    row_y0 = [0.0] if n_rows == 1 else [0.0, mod_w + corridor_w]

    fig = go.Figure()

    # ── 모듈 박스 (상태별 색상) ──────────────────────────────
    done = {"x": [], "y": [], "z": [], "i": [], "j": [], "k": []}
    work = {"x": [], "y": [], "z": [], "i": [], "j": [], "k": []}
    todo = {"x": [], "y": [], "z": [], "i": [], "j": [], "k": []}
    for fl in range(n_floors):
        level = fl + 1
        z0 = fl * H
        z1 = z0 + mod_h
        if current_floor == 0:
            acc = todo
        elif level < current_floor:
            acc = done
        elif level == current_floor:
            acc = work
        else:
            acc = todo
        for by in row_y0:
            for m in range(n_mod):
                x0 = m * (mod_l + G)
                _add_box(acc, x0, x0 + mod_l, by, by + mod_w, z0, z1)

    if todo["x"]:
        fig.add_trace(go.Mesh3d(**todo, color="#AAAAAA", opacity=0.18,
                                name="미시공", showscale=False, flatshading=True))
    if done["x"]:
        fig.add_trace(go.Mesh3d(**done, color="#4682B4", opacity=0.55,
                                name="시공 완료", showscale=False, flatshading=True))
    if work["x"]:
        fig.add_trace(go.Mesh3d(**work, color="#FFA500", opacity=0.9,
                                name="현재 시공 층", showscale=False, flatshading=True))

    corners = _rect_corners(total_x, total_y)

    # ── 안전난간 (작업 데크 = 직전 완료층 c-1 외주부): 상부대+중간대+기둥 ──
    #    하부 층은 상부 모듈 적층으로 벽체에 막혀 임시난간 불필요 → 표시하지 않음
    if show_rail and current_floor >= 2:
        px, py, pz = [], [], []   # 기둥
        tx, ty, tz = [], [], []   # 상부대(1.2)+중간대(0.6)
        for level in [current_floor - 1]:          # 작업 데크 한 층만
            zb = level * H                          # 슬래브 상단
            for h in (1.2, 0.6):                    # 상부대/중간대
                for a in range(len(corners) - 1):
                    (x1, y1), (x2, y2) = corners[a], corners[a + 1]
                    tx += [x1, x2, None]; ty += [y1, y2, None]; tz += [zb + h, zb + h, None]
            for a in range(len(corners) - 1):       # 기둥(간격 1.8m)
                (x1, y1), (x2, y2) = corners[a], corners[a + 1]
                seg = math.hypot(x2 - x1, y2 - y1)
                ns = max(1, int(math.ceil(seg / 1.8)))
                for s in range(ns + 1):
                    t = s / ns
                    xx, yy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                    px += [xx, xx, None]; py += [yy, yy, None]; pz += [zb, zb + 1.2, None]
        if tx:
            fig.add_trace(go.Scatter3d(x=tx, y=ty, z=tz, mode="lines",
                name="🟢 안전난간(상·중단)", line=dict(color="#00CC44", width=4)))
        if px:
            fig.add_trace(go.Scatter3d(x=px, y=py, z=pz, mode="lines",
                name="🟢 난간기둥", line=dict(color="#00AA33", width=2),
                showlegend=False))

    # ── 위험 단부 (현재 시공 층 외주부, 난간 미설치) ──────────
    if show_hazard and current_floor >= 1:
        zb = current_floor * H
        hx, hy, hz = [], [], []
        for a in range(len(corners) - 1):
            (x1, y1), (x2, y2) = corners[a], corners[a + 1]
            hx += [x1, x2, None]; hy += [y1, y2, None]; hz += [zb, zb, None]
        fig.add_trace(go.Scatter3d(x=hx, y=hy, z=hz, mode="lines",
            name="🔴 위험 단부(난간 미설치)", line=dict(color="#FF2D2D", width=7)))

    # ── 추락방지망 (작업 층 한 단 아래, 외부 3m 내민) ─────────
    if show_net and current_floor >= 2:
        zb = (current_floor - 1) * H
        wout = 3.0
        net = {"x": [], "y": [], "z": [], "i": [], "j": [], "k": []}
        sides = [  # (p1, p2, outward dx,dy)
            ((0, 0), (total_x, 0), (0, -1)),
            ((0, total_y), (total_x, total_y), (0, 1)),
            ((0, 0), (0, total_y), (-1, 0)),
            ((total_x, 0), (total_x, total_y), (1, 0)),
        ]
        for (x1, y1), (x2, y2), (ox, oy) in sides:
            o = len(net["x"])
            quad = [(x1, y1), (x2, y2),
                    (x2 + ox * wout, y2 + oy * wout), (x1 + ox * wout, y1 + oy * wout)]
            for vx, vy in quad:
                net["x"].append(vx); net["y"].append(vy); net["z"].append(zb)
            net["i"] += [o, o]; net["j"] += [o + 1, o + 2]; net["k"] += [o + 2, o + 3]
        fig.add_trace(go.Mesh3d(**net, color="#00C8FF", opacity=0.45,
            name="🔵 추락방지망(외부 3m)", showscale=False, flatshading=True))

    fig.update_layout(
        scene=dict(
            xaxis=dict(title="길이(m)", backgroundcolor="#0e1117",
                       gridcolor="#222", color="white"),
            yaxis=dict(title="폭(m)", backgroundcolor="#0e1117",
                       gridcolor="#222", color="white"),
            zaxis=dict(title="높이(m)", backgroundcolor="#0e1117",
                       gridcolor="#222", color="white"),
            aspectmode="data", bgcolor="#0e1117"),
        paper_bgcolor="#0e1117", font_color="white", height=620,
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(bgcolor="rgba(20,24,33,0.92)", bordercolor="#666",
                    borderwidth=1, font=dict(color="white", size=12)),
        title=dict(text=f"3D 안전 뷰 — 현재 시공 {current_floor}층 / 전체 {n_floors}층",
                   font=dict(color="white", size=13)),
    )
    return fig


# ── PRE-COMPUTE ───────────────────────────────────────────────────────────────
# 모듈 방향 → 평면상 X(복도 방향)·Y(깊이) 치수 결정
#   ⟂(기본): 복도 방향 X = 모듈 폭, 깊이 Y = 모듈 길이 (실제 중복도형)
#   ∥(기존): 복도 방향 X = 모듈 길이, 깊이 Y = 모듈 폭
ax_len, ax_dep = (mod_w, mod_l) if perp else (mod_l, mod_w)  # ax_len=X, ax_dep=Y
n_mod_floor = n_rows * n_mod_per_row
n_total = n_floors * n_mod_floor
# build_boq/맵 함수는 (…, Y치수, X치수, …) 순서로 받음 (내부 mod_w=Y, mod_l=X)
boq, perim = build_boq(n_floors, n_rows, n_mod_per_row, ax_dep, ax_len, corridor_w)
ok_transport, transport_issues, transport_permits = check_transport(
    mod_w, mod_h, mod_l, mod_weight
)

# ── MAIN UI ───────────────────────────────────────────────────────────────────
st.title("🏗️ 모듈러 안전 가설물 물량·배치 산출기")
st.caption(
    "입력 조건 → 단계별 **배치도**와 **물량**을 한 엔진에서 동시 산출 (배치=물량 일치) | "
    "아주대 프리팹 건축 시스템 · KOSHA GUIDE C-27-2023 / KCS 21 70 05:2021"
)

tab_map, tab_3d, tab_qty, tab_ref = st.tabs([
    "🗺️ 안전 가설물 배치도 (2D)",
    "🧊 3D 안전 뷰",
    "📦 물량 산출 (BOQ)",
    "📖 설계 근거",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 : 배치도
# ══════════════════════════════════════════════════════════════════════════════
with tab_map:
    st.header("공정 단계별 안전 가설물 배치도")

    col_sel1, col_sel2 = st.columns([1, 2])
    with col_sel1:
        floor_sel = st.selectbox(
            "확인할 층", list(range(1, n_floors + 1)),
            format_func=lambda x: f"{x}층",
        )
    with col_sel2:
        phase_sel = st.radio("공정 단계", PHASES, horizontal=True)

    phase_banner = {
        "설치 전 (사전배치)": ("warning",
            "🟡 **양중 시작 전** — 아래 가설물이 모두 설치 완료된 것을 확인한 후 크레인 작업 허가."),
        "설치 중 (양중)": ("error",
            "🔴 **양중 진행 중** — 배타구역 내 전원 대피, 착지 완료 신호 전 접근 금지."),
        "설치 후 (즉시)": ("info",
            "🔵 **양중 완료 직후** — 다음 모듈 양중 전에 아래 가설물을 즉시 설치."),
    }
    btype, bmsg = phase_banner[phase_sel]
    getattr(st, btype)(bmsg)

    fig_map = make_safety_map(n_rows, n_mod_per_row, ax_dep, ax_len, corridor_w,
                              phase_sel, floor_sel)
    st.plotly_chart(fig_map, use_container_width=True)

    # 배치 항목 = build_boq 결과 (물량표와 동일 소스)
    st.subheader("📋 이 단계 배치 항목")
    items = boq[phase_sel]
    leg_df = pd.DataFrame([
        {"가설물 항목": it["항목"], "배치 조건·기준": it["배치"], "출처": it["출처"]}
        for it in items
    ])
    st.dataframe(leg_df, use_container_width=True, hide_index=True)
    st.caption("※ 위 배치 항목은 '물량 산출(BOQ)' 탭의 동일 단계 항목과 1:1로 일치합니다.")

    st.divider()
    st.markdown("""
**🔑 사전배치 핵심 원칙**

| 원칙 | 내용 |
|------|------|
| **선행 배치** | 안전 가설물은 모듈 양중 *전* 설치 완료 후 확인서 서명 |
| **즉시 설치** | 모듈 착지 직후 안전난간·Gap 덮개판 30분 이내 설치 |
| **기상 조건** | 순간 풍속 10 m/s 초과 시 양중 중지 (15 m/s: 전 작업 중지) |
| **배타구역** | 크레인 반경 5 m 내 인원 0명 유지 (KOSHA GUIDE C-27-2023) |
""")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 : 3D 안전 뷰
# ══════════════════════════════════════════════════════════════════════════════
with tab_3d:
    st.header("3D 안전 뷰 — 건물 전체 위험·가설물")
    st.caption("층 슬라이더로 시공 진행을 움직이며, 어느 층 외주부가 위험하고 "
               "어디에 난간·방지망이 필요한지 한눈에 확인합니다.")

    c_top = st.columns([2, 3])
    with c_top[0]:
        cur_fl = st.slider("현재 시공(양중) 층  (0 = 기초)", 0, n_floors,
                           min(2, n_floors),
                           help="이 층을 양중 중이라고 가정하고 위험/가설물을 표시")
    with c_top[1]:
        t1, t2, t3 = st.columns(3)
        sh_rail = t1.toggle("🟢 안전난간", value=True)
        sh_net = t2.toggle("🔵 추락방지망", value=True)
        sh_haz = t3.toggle("🔴 위험 단부", value=True)

    fig3d = make_3d_scene(n_floors, n_rows, n_mod_per_row, ax_dep, ax_len, mod_h,
                          corridor_w, cur_fl, sh_rail, sh_net, sh_haz)
    st.plotly_chart(fig3d, use_container_width=True)

    inst = max(0, cur_fl) * n_mod_floor if cur_fl else 0
    cc = st.columns(4)
    cc[0].metric("설치 완료/진행 모듈", f"{inst} / {n_total} 유닛")
    cc[1].metric("위험 단부 (양중 직후)", f"{cur_fl}층" if cur_fl >= 1 else "-")
    cc[2].metric("안전난간 (작업 데크)", f"{cur_fl-1}층" if cur_fl >= 2 else "-")
    cc[3].metric("추락방지망", f"{cur_fl-1}층 하부" if cur_fl >= 2 else "-")
    st.info(
        "**안전난간 설치 타이밍** — 모듈러는 위로 모듈이 적층되면 하부 외주부가 "
        "모듈 벽체로 막히므로, 임시난간은 **작업이 진행되는 최상부에만** 필요하고 위로 따라 올라갑니다.\n\n"
        "🔴 **위험 단부** = 방금 양중된 최상층(현재 층) 외주부 — 난간 설치 *전* · "
        "🟢 **안전난간** = 작업 데크(직전 층) 외주부 — 설치 후 즉시(상부대 1.2m·중간대 0.6m·기둥 1.8m) · "
        "🔵 **추락방지망** = 작업면 한 단 아래 외부 3m 내민 (KOSHA C-31) · "
        "그 아래 층은 상부 모듈 적층으로 벽체에 막혀 임시난간 불필요"
    )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 : 물량 산출 (BOQ)
# ══════════════════════════════════════════════════════════════════════════════
with tab_qty:
    st.header("안전 가설물 물량 산출 (BOQ)")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("총 모듈 수", f"{n_total} 유닛")
    m2.metric("층수", f"{n_floors} 층")
    m3.metric("층당 외주 둘레", f"{perim:.1f} m")
    m4.metric("운반 검토", "가능" if ok_transport else "불가",
              delta=None if ok_transport else "치수 재검토")

    # 전체 평면 BOQ (단계 라벨 포함)
    flat = []
    for phase, items in boq.items():
        for it in items:
            flat.append({
                "단계": phase, "항목": it["항목"], "수량": it["수량"],
                "단위": it["단위"], "산출식": it["산출식"], "출처": it["출처"],
            })
    flat_df = pd.DataFrame(flat)

    col_bar, col_note = st.columns([3, 2])
    with col_bar:
        # 길이/면적/개수 단위가 섞이므로 정규화 대신 항목별 원수량 막대
        bar = px.bar(
            flat_df, x="수량", y="항목", orientation="h", color="단계",
            color_discrete_map={
                "설치 전 (사전배치)": "#FF8800",
                "설치 중 (양중)": "#FFD700",
                "설치 후 (즉시)": "#FF4444",
            },
            title="안전 가설물 물량 (단계별)",
            hover_data={"단위": True, "산출식": True},
        )
        bar.update_layout(paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
                          font_color="white", height=460,
                          yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(bar, use_container_width=True)
    with col_note:
        st.info(
            "단위가 항목별로 다릅니다 (m / m² / 개 / 세트 / 대 / 인).\n\n"
            "막대 길이는 같은 단위끼리만 비교하세요. 정확한 수량·산출식은 "
            "아래 표를 참고하세요."
        )
        st.markdown("**모듈 기본 정보**")
        st.dataframe(pd.DataFrame({
            "항목": ["폭", "층고", "길이", "중량", "총 모듈"],
            "값": [f"{mod_w}m", f"{mod_h}m", f"{mod_l}m",
                   f"{mod_weight}t", f"{n_total}유닛"],
        }), use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("단계별 산출 내역 (산출식·출처 포함)")
    for phase, items in boq.items():
        st.markdown(f"**{phase}**")
        df = pd.DataFrame([
            {"항목": it["항목"], "수량": it["수량"], "단위": it["단위"],
             "산출식": it["산출식"], "출처": it["출처"]}
            for it in items
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)

    # BOQ 다운로드 (CSV, 의존성 추가 없음 / Excel 호환 BOM)
    csv = flat_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "📥 BOQ 다운로드 (CSV)",
        data=csv,
        file_name=f"모듈러_안전가설물_물량_{n_floors}층_{n_total}유닛.csv",
        mime="text/csv",
        use_container_width=True,
        type="primary",
    )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 : 설계 근거 (운반·기초·접합·공차 — 압축)
# ══════════════════════════════════════════════════════════════════════════════
with tab_ref:
    st.header("설계 근거 / 참고 기준")
    st.caption("물량·배치 산출의 전제가 되는 모듈러 시공 기준 (강의자료 근거)")

    with st.expander("🚛 운반 제한 검토 (도로법 / 강의 p.47)", expanded=True):
        if ok_transport and not transport_issues:
            st.success("✅ 모든 운반 제한 기준 충족")
        elif ok_transport:
            st.warning("⚠️ 허가 조건부 운반 가능")
        else:
            st.error("❌ 운반 불가 — 모듈 치수 재검토 필요")
        if transport_issues:
            st.markdown("**검토 항목:**")
            for iss in transport_issues:
                st.markdown(f"- {iss}")
        if transport_permits:
            st.markdown("**필요 허가:**")
            for p in transport_permits:
                st.markdown(f"- {p}")
        st.dataframe(pd.DataFrame({
            "항목": ["폭", "높이", "길이", "중량"],
            "일반 운행제한": ["2.5m", "4.0m", "16.7m", "총중량 40t / 축하중 10t"],
            "허가 시 최대(서울시 예)": ["3.4m", "4.5m", "19m", "40t"],
        }), use_container_width=True, hide_index=True)
        st.caption("출처: 강의자료 6.Transport of modules(p.47) / 제한차량 운행허가 ospermit.go.kr")

    with st.expander("📏 모듈 제작 허용오차 (강의 p.22·27)"):
        # 길이·폭·수직도 = h/500 (h=모듈높이), 측면휨 bow = h/1000, 국내 실무 ≤2mm
        h_mm = mod_h * 1000
        st.dataframe(pd.DataFrame({
            "항목": ["길이", "폭", "수직도", "측면휨(Bow)"],
            "기준(강의)": ["h/500", "h/500", "h/500", "h/1000"],
            "허용오차 (mm)": [round(h_mm / 500, 1), round(h_mm / 500, 1),
                            round(h_mm / 500, 1), round(h_mm / 1000, 1)],
            "국내 실무 관리": ["≤2mm", "≤2mm", "≤2mm", "≤2mm"],
        }), use_container_width=True, hide_index=True)
        st.caption("출처: 강의자료 2.Module tolerances(p.22·27), CRC Press, 2014")

    with st.expander("🏔️ 기초 형식 / 코너기둥 하중 (강의 p.6·17·18)"):
        corner_lo, corner_hi = 50 * n_floors, 80 * n_floors
        st.markdown(
            f"- **코너기둥당 집중하중(추정):** {corner_lo}~{corner_hi} kN "
            f"(층당 50~80kN × {n_floors}층) · 풍/지진 인발력(uplift) 별도 검토"
        )
        st.markdown("- **기초-모듈 매칭:** 내력벽 모듈 → 줄기초/파일캡 지중보, "
                    "코너기둥 강재모듈 → 독립기초/파일캡")
        st.markdown("- **정착:** 솔플레이트 강재 shim ≤20mm, 수직공차 0~-3mm, "
                    "인발 시 케미컬 앵커")
        st.markdown("- **부식방지:** DPC 상부 위치, Z460 아연도금(460g/m²)")

    with st.expander("🔩 모듈 접합 방식 / 방화·방수 (강의 p.28~40)"):
        st.markdown("- **수평/수직 플레이트:** 코너 앵글 엔드플레이트(수직)+후면 용접너트 볼트(수평). "
                    "12mm 커넥터+M20 단일 볼트 → 전단 90kN 저항(예시, p.36)")
        st.markdown("- **관통형(케이블/강봉):** 다수 층 일체 고정, 고층 횡력 유리 (평창 기자단 숙소)")
        st.markdown("- **Locating Pin:** 코너 핀-소켓 위치 고정+전단 저항 (공릉동 기숙사)")
        st.info("🔥 **방화·방수:** 모듈 사이 공동은 미네랄울 sock형 Cavity Barrier로 "
                "화염·연기 확산 차단, 접합부 EPDM 방수지 부착 (각 층 순차 시공) — p.37·40")

    with st.expander("🏗️ 양중 방식 / 안전관리계획 (강의 p.55~70·105·106)"):
        st.markdown("- **양중 방식:** 1점 / secondary frame / cross-beam / 한 쌍 cross-beam / "
                    "사각 인양프레임 (모듈 형식·코너기둥 유무에 따라 선정)")
        st.markdown("- **밸런스빔:** 2m×3.1m, 양중점을 기둥과 정렬해 수평력 제거 (신기초 사례)")
        st.markdown("- **아이볼트:** M20, 사용하중 17t, 90° 작업 시 변동 없음 (안전대걸이용 2개소)")
        st.markdown("- **인양빔·샤클·케이블:** 사용 전 안전율 ≥2 하중시험, 동적하중 고려")
        st.markdown("- **추락방지 2중조치:** 안전난간 + 안전대 로프, 안전대 부착설비 즉시 설치")
        st.caption("출처: 세종 5-1 블록 시공계획서(현대엔지니어링), 강의 9.Safety Management Plan")
