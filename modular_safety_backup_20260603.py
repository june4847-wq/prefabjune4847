"""
modular_safety.py — 모듈러 건축 시공 안전 가설물 사전배치 시뮬레이터
아주대학교 프리팹 건축 시스템 과목 (조봉호 교수)

데이터 근거 / 출처:
  · 프리팹 건축 시스템 강의자료 "06_모듈러 건축 현장 시공"(2026)
      - 1.기초 인터페이스 / 2.공차 / 3.모듈 접합 / 6.운송 / 7.양중 / 9.안전관리계획
  · Design in Modular Construction, CRC Press, 2014
  · 모듈러 건축의 이해, 구미서관, 2022
  · 세종 5-1 블록 시공계획서(현대엔지니어링) — 안전관리계획
  · KOSHA GUIDE C-27-2023 / 산업안전보건기준에관한규칙 / KCS 21 70 05:2021
주요 수치는 코드 주석에 해당 강의자료 페이지(p.xx)를 명시함.
"""
import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="모듈러 안전 가설물 사전배치", layout="wide")

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📋 프로젝트 설정")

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
    n_mod_per_floor = st.slider("층당 모듈 수", 1, 10, 6)
    foundation_type = st.selectbox(
        "기초 형식",
        ["줄기초 (Strip)", "독립기초 (Pad)", "말뚝기초 (Pile)", "매트기초 (Mat)"],
    )
    connection_type = st.selectbox(
        "모듈 접합 방식",
        ["수평/수직 플레이트", "관통형 (케이블/강봉)", "Locating Pin"],
    )

    st.subheader("③ 크레인")
    crane_type = st.selectbox(
        "크레인 종류",
        ["이동식 (타이어식)", "이동식 (무한궤도식)", "타워크레인 (T형)", "타워크레인 (L형 러핑)"],
    )
    crane_radius = st.slider("크레인 작업 반경 (m)", 10, 60, 30)
    st.caption("크레인 선정 고려: 최대 양중부하 · Tip load · 설치/진출 가능여부 · "
               "모듈 설치순서 (강의 p.56)")

    st.subheader("④ 공사 일정")
    start_date = st.date_input("착공일", date(2026, 3, 1))

    st.divider()
    st.caption(
        "참조 기준 / 출처\n"
        "· 프리팹 건축 시스템 강의자료(아주대 건축학과 조봉호, 2026)\n"
        "· Design in Modular Construction, CRC Press, 2014\n"
        "· 모듈러 건축의 이해, 구미서관, 2022\n"
        "· 세종 5-1 블록 시공계획서(현대엔지니어링)\n"
        "· KOSHA GUIDE C-27-2023 / 산업안전보건기준에관한규칙 / KCS 21 70 05:2021"
    )


# ── HELPER FUNCTIONS ──────────────────────────────────────────────────────────

def check_transport(w, h, l, wt):
    """도로법 운행제한 검토.

    근거: 프리팹 건축 시스템 강의자료 6.Transport of modules(p.47)
      - 일반 운행제한: 폭 2.5m / 높이 4.0m / 길이 16.7m / 축하중 10t / 총중량 40t
      - 제한차량 운행허가(ospermit.go.kr) 시 초과 가능
        서울시 예: 길이 19m / 너비 3.4m / 높이 4.5m / 중량 40t
    """
    issues, permits = [], []
    ok = True
    # ── 폭: 일반 2.5m / 허가 3.4m ──────────────────────────────
    if w > 2.5:
        issues.append(f"폭 {w:.2f}m > 2.5m (일반 운행제한)")
        if w <= 3.4:
            permits.append(f"폭 {w:.2f}m → 제한차량 운행허가 필요 (허가 한도 3.4m)")
        else:
            ok = False
            issues[-1] += " ※ 허가 한도 3.4m 초과 — 운반 불가"
    # ── 높이: 일반 4.0m / 허가 4.5m ────────────────────────────
    if h > 4.0:
        issues.append(f"높이 {h:.2f}m > 4.0m (일반 운행제한)")
        if h <= 4.5:
            permits.append(f"높이 {h:.2f}m → 허가 노선 지정 필요 (허가 한도 4.5m)")
        else:
            ok = False
            issues[-1] += " ※ 허가 한도 4.5m 초과 — 운반 불가"
    # ── 길이: 일반 16.7m / 허가 19m ───────────────────────────
    if l > 16.7:
        issues.append(f"길이 {l:.2f}m > 16.7m (일반 운행제한)")
        if l <= 19.0:
            permits.append(f"길이 {l:.2f}m → 제한차량 운행허가 필요 (허가 한도 19m)")
        else:
            ok = False
            issues[-1] += " ※ 허가 한도 19m 초과 — 운반 불가"
    # ── 총중량: 40t 한도 ──────────────────────────────────────
    if wt > 40.0:
        issues.append(f"총중량 {wt:.1f}t > 40t — 운반 불가 (축하중 10t·총중량 40t 기준)")
        ok = False
    return ok, issues, permits


def generate_schedule(n_floors, n_mod_total, n_mod_floor, start):
    """안전 선행 작업이 시공 작업 앞에 명시된 공정표."""
    tasks = []
    cur = start

    def add(name, days, phase, group):
        nonlocal cur
        end = cur + timedelta(days=days)
        tasks.append({
            "Task": name, "Start": pd.Timestamp(cur),
            "Finish": pd.Timestamp(end), "Duration": days,
            "Phase": phase, "Group": group,
        })
        cur = end

    add("설계·인허가", 30, "사전", "현장")
    add("기초 터파기·기초 시공", 20, "기초", "현장")
    add("코어 골조 시공", 15 + n_floors * 3, "골조", "현장")
    add("크레인 반입·설치", 5, "양중준비", "현장")

    fac_start = start + timedelta(days=30)
    fab_days = int(n_mod_total * 1.5) + 20
    tasks.append({
        "Task": f"공장 모듈 제작 ({n_mod_total}유닛)",
        "Start": pd.Timestamp(fac_start),
        "Finish": pd.Timestamp(fac_start + timedelta(days=fab_days)),
        "Duration": fab_days, "Phase": "공장제작", "Group": "공장",
    })

    days_per_floor = max(3, n_mod_floor // 2 + 1)
    for fl in range(1, n_floors + 1):
        # 안전 선행 (BEFORE 모듈 양중)
        add(f"{fl}층 안전 가설물 사전배치", 1, "안전선행", "안전")
        add(f"{fl}층 모듈 양중·설치", days_per_floor, "양중설치", "현장")
        # 안전 후속 (설치 직후)
        add(f"{fl}층 난간·덮개 즉시설치", 1, "안전후속", "안전")

    add("모듈간 접합부 마감", n_floors * 2, "접합마감", "현장")
    add("복도 MEP 및 마감", 15, "마감", "현장")
    add("외벽 조인트·방수", 10, "마감", "현장")
    add("가설물 일괄 철거", 5, "안전철거", "안전")
    add("크레인 해체·반출", 5, "철수", "현장")
    add("준공·검사", 10, "준공", "현장")

    return pd.DataFrame(tasks)


def make_safety_map(n_mod, mod_w, mod_l, phase, floor_no):
    """
    2D 상부 평면도: 안전 가설물 사전배치 위치 시각화.
    phase: "설치 전 (사전배치)" | "설치 중 (양중)" | "설치 후 (즉시)"
    """
    G = 0.06  # 모듈간 시각적 간격
    total_x = n_mod * (mod_l + G) - G
    crane_x = total_x + 8.0
    crane_y = mod_w / 2.0

    fig = go.Figure()

    # 배경
    fig.add_shape(type="rect", x0=-5, y0=-5, x1=crane_x + 12, y1=mod_w + 5,
                  fillcolor="#111827", line_color="#1f2937")

    # 현장 부지 경계 (점선)
    fp = 2.5
    sx = [-fp, total_x + fp, total_x + fp, -fp, -fp]
    sy = [-fp, -fp, mod_w + fp, mod_w + fp, -fp]
    fig.add_trace(go.Scatter(x=sx, y=sy, mode="lines",
        line=dict(color="#555566", width=1.5, dash="longdash"),
        name="현장 부지 경계", hoverinfo="name"))

    # 모듈 박스
    mod_fill = {"설치 전 (사전배치)": "#1e3a5f", "설치 중 (양중)": "#2b5ea7", "설치 후 (즉시)": "#2b5ea7"}
    for m in range(n_mod):
        x0 = m * (mod_l + G)
        x1 = x0 + mod_l
        fig.add_shape(type="rect", x0=x0, y0=0, x1=x1, y1=mod_w,
                      fillcolor=mod_fill[phase], opacity=0.80,
                      line=dict(color="#7aaddd", width=1.5))
        fig.add_annotation(x=(x0 + x1) / 2, y=mod_w / 2, text=f"M{m+1}",
                           showarrow=False, font=dict(color="white", size=10))

    # 크레인 심볼
    fig.add_trace(go.Scatter(x=[crane_x], y=[crane_y], mode="markers+text",
        marker=dict(symbol="triangle-up", color="#FFD700", size=18,
                    line=dict(color="white", width=1)),
        text=["크레인"], textposition="top center",
        textfont=dict(color="#FFD700", size=9),
        name=crane_type,
        hovertemplate=f"{crane_type}<extra></extra>"))

    legend_rows = []  # (항목명, 색상, 설명)

    # ─── 설치 전 (사전배치) ──────────────────────────────────────────
    if phase == "설치 전 (사전배치)":
        net_off = 1.1
        # 추락방지망 (외주부 점선)
        for seg in [
            (-net_off, -net_off, total_x + net_off, -net_off),
            (-net_off, mod_w + net_off, total_x + net_off, mod_w + net_off),
            (-net_off, -net_off, -net_off, mod_w + net_off),
            (total_x + net_off, -net_off, total_x + net_off, mod_w + net_off),
        ]:
            fig.add_shape(type="line", x0=seg[0], y0=seg[1], x1=seg[2], y1=seg[3],
                          line=dict(color="#0099FF", width=2.5, dash="dot"))
        legend_rows.append(("추락방지망 (Net #4)", "#0099FF", "외주부 하부 전개 완료 확인"))

        # 안전생명줄 2열
        for yf in [0.28, 0.72]:
            yl = mod_w * yf
            fig.add_shape(type="line", x0=0, y0=yl, x1=total_x, y1=yl,
                          line=dict(color="#FF8800", width=2.5))
        # 아이볼트 앵커
        ebx, eby = [], []
        for m in range(n_mod):
            mx = m * (mod_l + G) + mod_l / 2
            for yf in [0.28, 0.72]:
                ebx.append(mx)
                eby.append(mod_w * yf)
        fig.add_trace(go.Scatter(x=ebx, y=eby, mode="markers",
            marker=dict(symbol="circle", color="#FF8800", size=9,
                        line=dict(color="white", width=1)),
            name="아이볼트 M20",
            hovertemplate="아이볼트 M20<br>안전생명줄 앵커<extra></extra>"))
        legend_rows.append(("안전생명줄 (Φ16mm) + 아이볼트 M20", "#FF8800",
                             f"2열 수평 설치, 앵커 {len(ebx)}점"))

        # 임시 가설계단
        fig.add_trace(go.Scatter(
            x=[total_x + 1.5], y=[-2.0],
            mode="markers+text",
            marker=dict(symbol="square", color="#AA44CC", size=14),
            text=["가설계단"], textposition="bottom center",
            textfont=dict(color="#AA44CC", size=8),
            name="임시 가설계단",
            hovertemplate="임시 가설계단<br>층간 이동 전용 통로<extra></extra>"))
        legend_rows.append(("임시 가설계단", "#AA44CC", "동측 외부 설치 확인"))

        # 크레인 배타구역 펜스 (r=5m)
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
        legend_rows.append(("크레인 배타구역 이동식 펜스 (r=5m)", "#FFDD00",
                             "펜스 + 경보장치 설치, 양중 중 출입금지"))

        # 양중 신호수
        fig.add_trace(go.Scatter(
            x=[total_x + 2.0], y=[mod_w + 1.8],
            mode="markers+text",
            marker=dict(symbol="diamond", color="#FF44FF", size=14),
            text=["신호수"], textposition="top right",
            textfont=dict(color="#FF44FF", size=9),
            name="양중 신호수",
            hovertemplate="양중 유도 신호수<br>크레인↔현장 전담<extra></extra>"))
        legend_rows.append(("양중 유도 신호수", "#FF44FF", "크레인 운전자↔현장 전담 신호원"))

    # ─── 설치 중 (양중) ──────────────────────────────────────────────
    elif phase == "설치 중 (양중)":
        # 양중 착지 구역 (마지막 모듈 위치 강조)
        lx0 = (n_mod - 1) * (mod_l + G)
        fig.add_shape(type="rect",
                      x0=lx0 - 0.2, y0=-0.2, x1=lx0 + mod_l + 0.2, y1=mod_w + 0.2,
                      line=dict(color="#FFFF00", width=3),
                      fillcolor="rgba(255,255,0,0.07)")
        fig.add_annotation(x=lx0 + mod_l / 2, y=mod_w + 0.7,
                           text="▼ 양중 착지 구역", showarrow=False,
                           font=dict(color="#FFFF00", size=11))
        legend_rows.append(("양중 착지 구역", "#FFFF00", "착지 완료 신호 전 출입금지"))

        # 크레인 배타구역 활성 (채워진 원)
        theta = np.linspace(0, 2 * math.pi, 72)
        er = 5.0
        fig.add_trace(go.Scatter(
            x=crane_x + er * np.cos(theta),
            y=crane_y + er * np.sin(theta),
            mode="lines", line=dict(color="#FF4444", width=3),
            fill="toself", fillcolor="rgba(255,68,68,0.10)",
            name="배타구역 (활성)", hoverinfo="name"))
        legend_rows.append(("크레인 배타구역 (활성)", "#FF4444", "양중 중 전원 즉시 대피"))

        # 와이어로프 경로 (점선)
        fig.add_trace(go.Scatter(
            x=[crane_x, lx0 + mod_l / 2],
            y=[crane_y, mod_w / 2],
            mode="lines", line=dict(color="#FFD700", width=2, dash="dot"),
            name="와이어로프 경로", hoverinfo="name"))

        # 작업자 대피 대기 구역
        fig.add_shape(type="rect", x0=0, y0=-2.5, x1=total_x, y1=-0.4,
                      fillcolor="rgba(255,100,68,0.10)",
                      line=dict(color="#FF6644", width=1.5, dash="dash"))
        fig.add_annotation(x=total_x / 2, y=-1.4,
                           text="◀ 작업자 대피 대기 구역 ▶",
                           showarrow=False, font=dict(color="#FF9966", size=9))
        legend_rows.append(("작업자 대피 대기 구역", "#FF6644", "양중 중 현장 인원 집결·대기점"))

        # 신호수
        fig.add_trace(go.Scatter(
            x=[total_x + 2.0], y=[mod_w + 1.8],
            mode="markers+text",
            marker=dict(symbol="diamond", color="#FF44FF", size=14),
            text=["신호수"], textposition="top right",
            textfont=dict(color="#FF44FF", size=9),
            name="양중 신호수", hoverinfo="name"))

    # ─── 설치 후 (즉시) ──────────────────────────────────────────────
    elif phase == "설치 후 (즉시)":
        rc = "#FF4444"
        # 안전난간 (외주부 4변)
        for seg in [
            (0, mod_w, total_x, mod_w),       # 북측
            (0, 0, total_x, 0),                # 남측
            (0, 0, 0, mod_w),                  # 서측
            (total_x, 0, total_x, mod_w),      # 동측
        ]:
            fig.add_shape(type="line", x0=seg[0], y0=seg[1], x1=seg[2], y1=seg[3],
                          line=dict(color=rc, width=5))
        legend_rows.append(("안전난간 (H=1.2m, 강관난간)", rc, "외주부 전체, 설치 직후 즉시"))

        # Gap 덮개판 (모듈간)
        for m in range(n_mod - 1):
            gx = (m + 1) * (mod_l + G) - G
            fig.add_shape(type="rect", x0=gx, y0=0, x1=gx + G, y1=mod_w,
                          fillcolor="#888888", opacity=0.95, line_color="white")
        if n_mod > 1:
            legend_rows.append(("Gap 덮개판 (강판 t=3.2mm)", "#888888",
                                 f"모듈간 {n_mod - 1}개소, 볼트 고정"))

        # 임시 가새 (단부 모듈 X-브레이스)
        # 서측 단부
        lbx = mod_l * 0.4
        fig.add_shape(type="line", x0=0, y0=0, x1=lbx, y1=mod_w,
                      line=dict(color="#00CC44", width=2.5))
        fig.add_shape(type="line", x0=0, y0=mod_w, x1=lbx, y1=0,
                      line=dict(color="#00CC44", width=2.5))
        # 동측 단부
        rbx0 = (n_mod - 1) * (mod_l + G) + mod_l * 0.6
        rbx1 = (n_mod - 1) * (mod_l + G) + mod_l
        fig.add_shape(type="line", x0=rbx0, y0=0, x1=rbx1, y1=mod_w,
                      line=dict(color="#00CC44", width=2.5))
        fig.add_shape(type="line", x0=rbx0, y0=mod_w, x1=rbx1, y1=0,
                      line=dict(color="#00CC44", width=2.5))
        legend_rows.append(("임시 가새 (단부 모듈)", "#00CC44",
                             "구조 안정 확보, 접합부 확정 전 유지"))

        # 아이볼트 (다음 층 생명줄 앵커 준비)
        ebx, eby = [], []
        for m in range(n_mod):
            mx = m * (mod_l + G) + mod_l / 2
            for yf in [0.28, 0.72]:
                ebx.append(mx)
                eby.append(mod_w * yf)
        fig.add_trace(go.Scatter(x=ebx, y=eby, mode="markers",
            marker=dict(symbol="circle-open", color="#FF8800", size=9,
                        line=dict(color="#FF8800", width=2)),
            name="아이볼트 M20 (차층 준비)",
            hovertemplate="아이볼트 M20<br>다음 층 생명줄 앵커<extra></extra>"))
        legend_rows.append(("아이볼트 M20 (차층 앵커 준비)", "#FF8800",
                             f"{len(ebx)}점, 다음 층 양중 대비"))

    # ── 레이아웃 ──────────────────────────────────────────────────────
    x_max = crane_x + 10 if phase != "설치 후 (즉시)" else total_x + 5

    fig.update_layout(
        xaxis=dict(range=[-4, x_max], showgrid=False, zeroline=False,
                   title="길이 방향 (m)", title_font=dict(size=11)),
        yaxis=dict(range=[-4.5, mod_w + 5], showgrid=False, zeroline=False,
                   title="폭 방향 (m)", title_font=dict(size=11)),
        paper_bgcolor="#0e1117", plot_bgcolor="#111827",
        font_color="white", height=500,
        title=dict(text=f"{floor_no}층 — {phase}", font=dict(size=14, color="white")),
        legend=dict(bgcolor="rgba(0,0,0,0.55)", bordercolor="#444",
                    borderwidth=1, font=dict(size=9)),
        margin=dict(l=60, r=20, t=55, b=45),
    )
    return fig, legend_rows


def make_3d_scene(n_floors, n_mod_per_floor, mod_w, mod_h, mod_l, crane_radius, current_floor):
    fig = go.Figure()
    G = 0.03
    for fl in range(n_floors):
        for m in range(n_mod_per_floor):
            x0 = m * (mod_l + G); x1 = x0 + mod_l
            y0 = 0.0;              y1 = mod_w
            z0 = fl * (mod_h + G); z1 = z0 + mod_h
            if fl < current_floor:
                color, opacity = "#4682B4", 0.70
            elif fl == current_floor:
                color, opacity = "#FFA500", 0.92
            else:
                color, opacity = "#AAAAAA", 0.25
            vx = [x0, x1, x1, x0, x0, x1, x1, x0]
            vy = [y0, y0, y1, y1, y0, y0, y1, y1]
            vz = [z0, z0, z0, z0, z1, z1, z1, z1]
            fig.add_trace(go.Mesh3d(
                x=vx, y=vy, z=vz,
                i=[0,0,0,1,1,2,4,4,4,5,5,6],
                j=[1,2,4,2,5,3,5,6,0,6,1,7],
                k=[2,3,5,3,6,7,6,7,1,7,2,3],
                color=color, opacity=opacity,
                showscale=False, name=f"{fl+1}F-M{m+1}"))
    cx = n_mod_per_floor * (mod_l + G) + 6.0
    cy = mod_w / 2
    top = n_floors * (mod_h + G) + 12.0
    fig.add_trace(go.Scatter3d(x=[cx, cx], y=[cy, cy], z=[0, top],
        mode="lines", line=dict(color="#FFD700", width=7), name="크레인 마스트"))
    fig.add_trace(go.Scatter3d(x=[cx - crane_radius * 0.85, cx], y=[cy, cy], z=[top, top],
        mode="lines", line=dict(color="#FFD700", width=4), name="크레인 붐"))
    theta = np.linspace(0, 2 * math.pi, 72)
    fig.add_trace(go.Scatter3d(
        x=cx + crane_radius * np.cos(theta),
        y=cy + crane_radius * np.sin(theta),
        z=np.zeros(72), mode="lines",
        line=dict(color="red", width=2, dash="dash"),
        name=f"작업반경 {crane_radius}m"))
    fig.update_layout(
        scene=dict(xaxis_title="길이(m)", yaxis_title="폭(m)", zaxis_title="높이(m)",
                   aspectmode="data", bgcolor="rgb(18,18,28)"),
        paper_bgcolor="rgb(18,18,28)", font_color="white", height=570,
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(bgcolor="rgba(0,0,0,0.4)"))
    return fig


def calc_safety_qty(n_floors, n_mod, mod_w, mod_l, mod_h):
    perim = 2 * (n_mod * mod_l + mod_w)
    return {
        "안전난간 (m)": round(perim * n_floors, 1),
        "추락방지망 (m²)": round(perim * mod_h * n_floors * 0.5, 1),
        "안전생명줄 (m)": round(n_mod * mod_l * n_floors * 2, 1),
        "아이볼트 M20 (개)": n_mod * n_floors * 4,
        "밸런스빔 (대)": max(1, n_mod // 6 + 1),
        "와이어로프 세트 (세트)": n_mod * n_floors * 4,
        "Gap 덮개판 (m²)": round((n_mod - 1) * mod_w * n_floors * 0.07, 2),
        "크레인 배타구역 펜스 (m)": round(math.pi * 2 * 5, 1),
        "임시 가설계단 (세트)": n_floors,
        "안전표지판 (개)": n_mod * n_floors + 6,
    }


def cpm_analysis(df, delay_task, delay_days):
    df = df.copy().sort_values("Start").reset_index(drop=True)
    idx_list = df[df["Task"] == delay_task].index.tolist()
    if not idx_list:
        return df, 0
    i = idx_list[0]
    df.loc[i, "Finish"] = df.loc[i, "Finish"] + timedelta(days=delay_days)
    df.loc[i, "Duration"] = (df.loc[i, "Finish"] - df.loc[i, "Start"]).days
    for j in range(i + 1, len(df)):
        if df.loc[j, "Group"] in ("현장", "안전"):
            df.loc[j, "Start"] = df.loc[j - 1, "Finish"]
            df.loc[j, "Finish"] = (df.loc[j, "Start"]
                                   + timedelta(days=int(df.loc[j, "Duration"])))
    return df, delay_days


# ── PRE-COMPUTE ───────────────────────────────────────────────────────────────
n_total = n_floors * n_mod_per_floor
sched_df = generate_schedule(n_floors, n_total, n_mod_per_floor, start_date)
safety_qty = calc_safety_qty(n_floors, n_mod_per_floor, mod_w, mod_l, mod_h)
ok_transport, transport_issues, transport_permits = check_transport(
    mod_w, mod_h, mod_l, mod_weight
)

# ── MAIN UI ───────────────────────────────────────────────────────────────────
st.title("🏗️ 모듈러 건축 시공 안전 가설물 사전배치")
st.caption(
    "아주대학교 프리팹 건축 시스템 과목 | 조봉호 교수님 | "
    "KOSHA GUIDE C-27-2023 / KCS 21 70 05:2021"
)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "⚙️ 프로젝트 설정",
    "🗺️ 안전 사전배치 맵",
    "📅 공정·안전 일정",
    "🏗️ 4D 시뮬레이션",
    "📦 물량 산출",
    "✅ 층별 선행조건 체크",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 : 프로젝트 설정
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    st.header("프로젝트 설정 검토")

    col_t, col_f = st.columns(2)

    with col_t:
        st.subheader("🚛 운반 제한 검토 (도로법 시행령)")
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

        st.markdown("---")
        st.dataframe(pd.DataFrame({
            "항목": ["폭", "높이", "길이", "중량"],
            "일반 운행제한": ["2.5m", "4.0m", "16.7m", "총중량 40t / 축하중 10t"],
            "허가 시 최대(서울시 예)": ["3.4m", "4.5m", "19m", "40t"],
        }), use_container_width=True, hide_index=True)
        st.caption("출처: 강의자료 6.Transport of modules(p.47) / 제한차량 운행허가 ospermit.go.kr")

    with col_f:
        st.subheader("🏔️ 기초 형식")
        fnd_info = {
            "줄기초 (Strip)": ("연속 벽체 하부 설치. 저층 모듈러 적합.", "경제적, 연약지반 부적합", "1~3층"),
            "독립기초 (Pad)": ("기둥 하부 독립 설치.", "시공 간단, 지내력 확보 필요", "2~5층"),
            "말뚝기초 (Pile)": ("연약지반 심층 지지.", "공기·비용 증가, 연약지반 필수", "전층·연약지반"),
            "매트기초 (Mat)": ("전면 두꺼운 슬래브.", "부동침하 방지, 비용 높음", "고층·지하 포함"),
        }
        desc, feat, apply = fnd_info[foundation_type]
        st.info(f"**{foundation_type}**\n\n{desc}")
        st.markdown(f"- **특징:** {feat}")
        st.markdown(f"- **모듈러 적용 범위:** {apply}")

        # 코너기둥 집중하중 추정 — 강의자료 p.6·17 (경량강재 모듈 50~80kN/층)
        corner_load_lo = 50 * n_floors
        corner_load_hi = 80 * n_floors
        st.markdown(
            f"- **코너기둥당 집중하중(추정):** {corner_load_lo}~{corner_load_hi} kN "
            f"(층당 50~80kN × {n_floors}층) · 풍/지진 인발력(uplift) 별도 검토"
        )
        st.caption(
            "정착: 솔플레이트 강재 shim ≤20mm, 수직공차 0~-3mm, 인발 시 케미컬 앵커 / "
            "부식방지: DPC 상부 위치·Z460 아연도금 / 출처: 강의자료 p.6·17·18"
        )

    st.divider()

    col_tol, col_conn = st.columns(2)
    with col_tol:
        st.subheader("📏 모듈 제작 허용오차")
        # 근거: 강의자료 2.Module tolerances(p.22, p.27)
        #  길이·폭·수직도 = h/500 (h=모듈높이, h=3m→6mm), 측면휨 bow = h/1000
        #  ※ 국내 실무는 2mm 이내 관리 요구(유창·MCF연구단 사례 ±1mm)
        h_mm = mod_h * 1000
        st.dataframe(pd.DataFrame({
            "항목": ["길이", "폭", "수직도", "측면휨(Bow)"],
            "기준(강의)": ["h/500", "h/500", "h/500", "h/1000"],
            "허용오차 (mm)": [
                round(h_mm / 500, 1),
                round(h_mm / 500, 1),
                round(h_mm / 500, 1),
                round(h_mm / 1000, 1),
            ],
            "국내 실무 관리": ["≤2mm", "≤2mm", "≤2mm", "≤2mm"],
        }), use_container_width=True, hide_index=True)
        st.caption("출처: 강의자료 2.Module tolerances(p.22·27), Design in Modular Construction, CRC Press, 2014")

    with col_conn:
        st.subheader("🔩 접합 방식")
        # 근거: 강의자료 3.Module to module connection(p.28~40)
        conn_info = {
            "수평/수직 플레이트": {
                "원리": "상·하부 코너 앵글의 엔드플레이트(수직)+후면 용접너트 볼트(수평) 연결",
                "장점": "시공 간단, 분해 가능 (국외 Unite 사례)",
                "단점": "외부 접근 필요, 현장 용접/볼팅 작업",
                "구조성능": "12mm 커넥터 플레이트+M20 단일 볼트 → 전단 90kN 저항(예시, p.36)",
            },
            "관통형 (케이블/강봉)": {
                "원리": "수직 관통재(케이블/강봉)로 다수 층 일체 고정 (평창 기자단 숙소 사례)",
                "장점": "일체화 거동, 횡력 저항 유리·고층 적용",
                "단점": "설치 난이도 높음",
                "구조성능": "지진·풍하중 수평력 및 지지상실 시 극한하중 전달 설계(p.36)",
            },
            "Locating Pin": {
                "원리": "코너 핀-소켓으로 위치 결정 (공릉동 기숙사 사례)",
                "장점": "위치 정밀도 높음, 빠른 설치",
                "단점": "제작 정밀도 요구",
                "구조성능": "위치 고정·전단 저항용, 인발 시 케미컬 앵커 병용(p.18)",
            },
        }
        ci = conn_info[connection_type]
        for k, v in ci.items():
            st.markdown(f"- **{k}:** {v}")
        st.info(
            "🔥 **접합부 방화·방수**: 모듈 사이 공동은 미네랄울 sock형 "
            "Cavity Barrier로 화염·연기 확산 차단, 접합부는 EPDM 방수지 부착 "
            "(각 층 설치 진행에 맞춰 순차 시공) — 강의자료 p.37·40"
        )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 : 안전 사전배치 맵 (핵심 기능)
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.header("안전 가설물 사전배치 맵")
    st.markdown(
        "모듈 양중·설치 각 단계별로 **어디에 어떤 가설물을 사전 배치**해야 하는지를 "
        "2D 평면도로 확인합니다."
    )

    col_sel1, col_sel2 = st.columns([1, 2])
    with col_sel1:
        floor_sel = st.selectbox(
            "확인할 층",
            list(range(1, n_floors + 1)),
            format_func=lambda x: f"{x}층",
        )
    with col_sel2:
        phase_sel = st.radio(
            "공정 단계",
            ["설치 전 (사전배치)", "설치 중 (양중)", "설치 후 (즉시)"],
            horizontal=True,
        )

    # 단계별 설명 배너
    phase_desc = {
        "설치 전 (사전배치)": (
            "warning",
            "🟡 **양중 시작 전** — 아래 가설물이 모두 설치 완료된 것을 확인한 후에만 크레인 작업을 허가합니다."
        ),
        "설치 중 (양중)": (
            "error",
            "🔴 **양중 진행 중** — 배타구역 내 전원 대피, 착지 완료 신호 전 접근 금지."
        ),
        "설치 후 (즉시)": (
            "info",
            "🔵 **양중 완료 직후** — 다음 모듈 양중 전에 아래 가설물을 즉시 설치합니다."
        ),
    }
    banner_type, banner_msg = phase_desc[phase_sel]
    if banner_type == "warning":
        st.warning(banner_msg)
    elif banner_type == "error":
        st.error(banner_msg)
    else:
        st.info(banner_msg)

    fig_map, leg = make_safety_map(n_mod_per_floor, mod_w, mod_l, phase_sel, floor_sel)
    st.plotly_chart(fig_map, use_container_width=True)

    # 범례 테이블
    if leg:
        st.subheader("📋 배치 항목 상세")
        leg_df = pd.DataFrame(leg, columns=["가설물 항목", "색상코드", "배치 조건·기준"])
        # 색상 컬럼 제거하고 표시
        st.dataframe(
            leg_df[["가설물 항목", "배치 조건·기준"]],
            use_container_width=True, hide_index=True,
        )

    st.divider()
    st.subheader("🔑 사전배치 핵심 원칙")
    st.markdown("""
| 원칙 | 내용 |
|------|------|
| **선행 배치** | 안전 가설물은 모듈 양중 시작 *전* 설치 완료 후 확인서 서명 |
| **즉시 설치** | 모듈 착지 직후 — 안전난간·Gap 덮개판 30분 이내 설치 |
| **기상 조건** | 순간 풍속 10 m/s 초과 시 양중 작업 중지 (15 m/s: 즉시 전 작업 중지) |
| **배타구역** | 크레인 반경 5 m 내 인원 0명 유지 (KOSHA GUIDE C-27-2023) |
| **서류 확인** | 층별 사전배치 체크리스트 현장소장 서명 후 양중 허가 |
""")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 : 공정·안전 일정
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.header("공정·안전 통합 일정 (Gantt)")
    st.info(
        "🟠 **안전선행** 작업은 해당 층 양중 바로 전에 위치합니다. "
        "안전 작업이 완료되지 않으면 양중 공정을 시작할 수 없습니다."
    )

    color_map = {
        "사전": "#636EFA", "기초": "#EF553B", "골조": "#00CC96",
        "공장제작": "#AB63FA", "양중준비": "#FFA15A",
        "안전선행": "#FF6600",      # 주황 — 안전 사전배치
        "양중설치": "#19D3F3",
        "안전후속": "#FF9933",      # 연주황 — 설치 후 즉시 안전
        "접합마감": "#FF6692", "마감": "#B6E880",
        "안전철거": "#FF6600",
        "철수": "#FF97FF", "준공": "#FECB52",
    }

    gantt = px.timeline(
        sched_df,
        x_start="Start", x_end="Finish",
        y="Task", color="Phase",
        color_discrete_map=color_map,
        hover_data={"Duration": True, "Group": True},
        title="모듈러 건축 공정·안전 통합 일정",
    )
    gantt.update_yaxes(autorange="reversed")
    gantt.update_layout(
        height=max(520, len(sched_df) * 18 + 60),
        paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
        font_color="white", legend_title_text="공정 단계",
    )
    st.plotly_chart(gantt, use_container_width=True)

    total_days = (sched_df["Finish"].max() - sched_df["Start"].min()).days
    safety_task_days = sched_df[sched_df["Group"] == "안전"]["Duration"].sum()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("총 공사 기간", f"{total_days}일")
    m2.metric("총 모듈 수", f"{n_total}유닛")
    m3.metric("안전 작업 일수 합계", f"{safety_task_days}일")
    m4.metric("준공 예정일", sched_df["Finish"].max().strftime("%Y-%m-%d"))

    st.divider()
    st.subheader("공정 상세 (안전 작업 강조)")
    disp = sched_df.copy()
    disp["Start"] = disp["Start"].dt.strftime("%Y-%m-%d")
    disp["Finish"] = disp["Finish"].dt.strftime("%Y-%m-%d")
    disp["분류"] = disp["Group"].map({"안전": "🟠 안전", "현장": "🔵 시공", "공장": "🟣 공장"})
    st.dataframe(
        disp[["분류", "Task", "Start", "Finish", "Duration", "Phase"]],
        use_container_width=True, hide_index=True,
    )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 : 4D 시뮬레이션
# ══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.header("4D 시공 시뮬레이션")

    current_floor = st.slider(
        "현재 시공 층 (0 = 기초 단계)",
        0, n_floors, 0,
        help="슬라이더를 움직여 공정 진행 상황을 확인하세요.",
    )

    col_3d, col_info = st.columns([3, 1])
    with col_3d:
        fig_3d = make_3d_scene(
            n_floors, n_mod_per_floor, mod_w, mod_h, mod_l,
            crane_radius,
            current_floor - 1 if current_floor > 0 else -1,
        )
        st.plotly_chart(fig_3d, use_container_width=True)

    with col_info:
        st.markdown("**범례**")
        st.markdown("🟦 시공 완료")
        st.markdown("🟧 현재 시공 중")
        st.markdown("⬜ 미시공")
        st.markdown("🟡 크레인")
        st.markdown("🔴 작업반경")
        st.divider()
        installed = current_floor * n_mod_per_floor
        remaining = n_total - installed
        st.metric("설치 완료 모듈", f"{installed}유닛")
        st.metric("잔여 모듈", f"{remaining}유닛")
        progress = installed / n_total if n_total > 0 else 0
        st.progress(progress)
        st.caption(f"진행률 {progress * 100:.1f}%")

    if current_floor > 0:
        st.divider()
        st.subheader(f"🦺 {current_floor}층 양중 안전 체크리스트")
        checks_4d = [
            f"{current_floor}층 안전 가설물 사전배치 완료 확인",
            f"밸런스빔 + 와이어로프 4점 체결 확인 (크레인: {crane_type})",
            f"아이볼트 M20 4코너 체결 토크 확인",
            "풍속 10 m/s 미만 확인",
            "크레인 배타구역 이동식 펜스 설치 확인",
            "양중 신호수 배치 확인",
            f"{current_floor-1}층 Gap 덮개판·난간 설치 완료 확인" if current_floor > 1 else "기초 레벨 앵커볼트 확인",
            "현장 인원 배타구역 외 대피 확인",
        ]
        for c in checks_4d:
            st.markdown(f"- ☐ {c}")
    else:
        st.info("층 슬라이더를 1 이상으로 설정하면 안전 체크리스트가 표시됩니다.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 : 물량 산출
# ══════════════════════════════════════════════════════════════════════════════
with tab5:
    st.header("안전 가설물 물량 산출")

    col_bar, col_tbl = st.columns([3, 2])
    with col_bar:
        qty_df = pd.DataFrame(list(safety_qty.items()), columns=["항목", "수량"])
        bar = px.bar(
            qty_df, x="수량", y="항목", orientation="h",
            color="수량", color_continuous_scale="Blues",
            title="안전 가설물 물량",
        )
        bar.update_layout(
            paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
            font_color="white", height=420,
            yaxis={"categoryorder": "total ascending"},
        )
        st.plotly_chart(bar, use_container_width=True)

    with col_tbl:
        st.subheader("물량 산출 결과")
        st.dataframe(qty_df, use_container_width=True, hide_index=True)
        st.divider()
        st.subheader("모듈 기본 정보")
        st.dataframe(pd.DataFrame({
            "항목": ["폭", "층고", "길이", "중량", "층수", "층당 모듈", "총 모듈"],
            "값": [f"{mod_w}m", f"{mod_h}m", f"{mod_l}m", f"{mod_weight}ton",
                   f"{n_floors}층", f"{n_mod_per_floor}유닛", f"{n_total}유닛"],
        }), use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("🚧 양중 안전 설비 사양표")
    st.markdown("""
| 가설물 | 사양 | 관련 기준 / 출처 | 비고 |
|--------|------|-----------|------|
| 밸런스빔 | 2m × 3.1m, 양중점 기둥 정렬 | 강의 p.67·105 | 4점 양중 균형, 사전 확인 |
| 양중용 러그 | 4개소 | 강의 p.105·106 | 모듈 착지 후 해체 |
| 아이볼트 | M20, **사용하중 17t** (90° 작업 시 변동 없음) | 강의 p.106 | 안전대걸이용 로프 설치, 2개소 |
| 인양빔·샤클·케이블 | 사용 전 **안전율 ≥2** 하중시험, 동적하중 고려 | 강의 p.67 | 정기 하중시험 |
| 안전난간 | 강관 Φ48.6mm, H=1.2m | 산업안전보건기준규칙 §13 | 추락방지 2중조치(난간+로프) p.105 |
| 추락방지망 | Net #4, 10×10cm | KOSHA GUIDE C-27-2023 | 외주부 하부 전 구간 |
| 안전생명줄 | Φ16mm 강선 | KS F 8006 | 모듈 상부 양 끝 앵커 |
| 사다리 | 걸쇠 포함 | 강의 p.105·106 | 승하강 시 하부 2인1조 지지 |
| 후크 해지장치 | 자동 해지형 | 의무 사항 | 모듈 착지 후 자동 해제 |
| Gap 덮개판 | 강판 t=3.2mm 이상 | — | 모듈간 설치 직후, 볼트 고정 |
| 임시 가새 | H형강 또는 각파이프 | — | 단부 모듈, 접합 확정 전 유지 |
| 배타구역 펜스 | 이동식 울타리, 출입통제인 배치 | KOSHA GUIDE C-27-2023 / 강의 p.105 | 크레인 운영범위 통제 |
""")
    st.caption(
        "안전관리계획 출처: 세종 5-1 블록 시공계획서(현대엔지니어링), 강의자료 9.Safety Management Plan(p.105·106)"
    )


# ══════════════════════════════════════════════════════════════════════════════
# TAB 6 : 층별 선행조건 체크리스트
# ══════════════════════════════════════════════════════════════════════════════
with tab6:
    st.header("층별 양중 허가 선행조건 체크리스트")
    st.markdown(
        "각 층 모듈 양중 **전** 아래 항목을 모두 확인하고 체크합니다. "
        "전 항목 완료 시 해당 층 양중 허가 상태가 됩니다."
    )

    col_ws, col_fl = st.columns([1, 1])
    with col_ws:
        wind_speed = st.number_input(
            "현재 풍속 (m/s)", min_value=0.0, max_value=40.0, value=5.0, step=0.5
        )
        if wind_speed >= 15.0:
            st.error(f"⛔ 풍속 {wind_speed} m/s — 즉시 전 작업 중지 (강풍 경보)")
        elif wind_speed >= 10.0:
            st.warning(f"⚠️ 풍속 {wind_speed} m/s — 양중 작업 중지")
        else:
            st.success(f"✅ 풍속 {wind_speed} m/s — 양중 가능 조건")
    with col_fl:
        check_floor = st.selectbox(
            "점검할 층",
            list(range(1, n_floors + 1)),
            format_func=lambda x: f"{x}층",
            key="checklist_floor",
        )

    st.divider()

    CHECKS = [
        ("추락방지망 외주부 하부 전개 완료", "Net #4, 10×10cm — 외주부 전 구간"),
        ("안전생명줄 2열 수평 설치 완료 (Φ16mm 강선)", "모듈 상부 양 끝 앵커 고정 확인"),
        ("아이볼트 M20 4코너 체결 토크 확인", "사용 전 하중 시험 완료"),
        ("밸런스빔 + 와이어로프 4점 결합 확인", "안전율 5 이상, 손상 여부 점검"),
        ("크레인 일일 작동 점검 완료", "와이어로프·훅·브레이크 상태 확인"),
        ("크레인 배타구역 이동식 펜스 설치 확인 (r=5m)", "경보장치 작동 여부 포함"),
        ("양중 유도 신호수 배치 확인 (1인 전담)", "크레인 운전자와 교신 테스트 완료"),
        ("임시 가설계단 설치 및 고정 확인", "층간 이동 전용 통로"),
        ("현장 인원 배타구역 외 대피 확인", "양중 시작 전 현장소장 육안 확인"),
        (f"풍속 10 m/s 미만 확인", f"현재 {wind_speed:.1f} m/s"),
    ]

    # 마지막 항목(풍속)은 자동 체크
    wind_auto = wind_speed < 10.0

    all_checked = True
    for i, (label, note) in enumerate(CHECKS):
        key = f"fl{check_floor}_check{i}"
        if i == len(CHECKS) - 1:
            # 풍속 항목: 자동
            val = wind_auto
            icon = "✅" if val else "❌"
            st.markdown(f"{icon} **{label}** — *{note}*")
            if not val:
                all_checked = False
        else:
            checked = st.checkbox(f"**{label}**", key=key, help=note)
            if not checked:
                all_checked = False

    st.divider()

    if all_checked:
        st.success(
            f"✅ **{check_floor}층 양중 허가** — 모든 선행조건 완료. "
            "현장소장 서명 후 양중 작업을 시작합니다."
        )
        st.balloons()
    else:
        remaining_cnt = sum(
            1 for i in range(len(CHECKS) - 1)
            if not st.session_state.get(f"fl{check_floor}_check{i}", False)
        ) + (0 if wind_auto else 1)
        st.error(f"⛔ 양중 불가 — 미완료 항목 {remaining_cnt}개를 확인하세요.")

    st.divider()
    st.subheader("📋 선행조건 항목별 위험요인")
    risk_tbl = pd.DataFrame({
        "가설물 / 조건": [c[0] for c in CHECKS],
        "미설치 시 위험요인": [
            "모듈 낙하·작업자 추락 (중대재해)",
            "작업자 모듈 상부 추락",
            "모듈 리프팅 중 탈락·낙하",
            "모듈 기울어짐·낙하",
            "장비 결함에 의한 모듈 낙하",
            "인원 크레인 충격 (즉사 위험)",
            "오신호로 인한 모듈 충돌",
            "층간 이동 중 추락",
            "양중 중 인원 충격·압사",
            "강풍에 의한 모듈 전도·탈락",
        ],
    })
    st.dataframe(risk_tbl, use_container_width=True, hide_index=True)
