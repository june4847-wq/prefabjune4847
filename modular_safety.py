"""
modular_safety.py
프리팹 건축 시스템 - 모듈러 건축 현장 시공 시뮬레이터
아주대학교 프리팹 건축 시스템 과목
"""
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from datetime import date, timedelta
import math

st.set_page_config(page_title="모듈러 건축 시공 시뮬레이터", layout="wide")

# ── SIDEBAR ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("모듈러 건축 설정")

    st.subheader("1. 기본 모듈 치수")
    mod_w = st.number_input("모듈 폭 (m)", 2.5, 4.0, 3.27, 0.05)
    mod_h = st.number_input("모듈 층고 (m)", 2.5, 3.5, 3.05, 0.05)
    mod_l = st.number_input("모듈 길이 (m)", 6.0, 16.0, 9.36, 0.12)
    mod_weight = st.number_input("모듈 중량 (ton)", 10.0, 40.0, 23.0, 0.5)

    st.subheader("2. 건물 구성")
    n_floors = st.slider("지상 층수", 1, 15, 4)
    n_mod_per_floor = st.slider("층당 모듈 수", 1, 20, 6)
    foundation_type = st.selectbox(
        "기초 형식",
        ["줄기초 (Strip)", "독립기초 (Pad)", "말뚝기초 (Pile)", "매트기초 (Mat)"],
    )
    connection_type = st.selectbox(
        "모듈 접합 방식",
        ["수평/수직 플레이트", "관통형 (케이블/강봉)", "Locating Pin"],
    )

    st.subheader("3. 크레인 설정")
    crane_type = st.selectbox(
        "크레인 종류",
        ["이동식 (타이어식)", "이동식 (무한궤도식)", "타워크레인 (T형)", "타워크레인 (L형 러핑)"],
    )
    crane_radius = st.slider("크레인 작업 반경 (m)", 10, 60, 30)

    st.subheader("4. 공사 일정")
    start_date = st.date_input("착공일", date(2026, 3, 1))


# ── HELPER FUNCTIONS ─────────────────────────────────────────────────────────

def check_transport(w, h, l, wt):
    issues, permits = [], []
    ok = True
    if w > 2.5:
        issues.append(f"폭 {w:.2f}m > 2.5m (일반 제한)")
        if w <= 3.5:
            permits.append(f"폭 {w:.2f}m → 도로법 허가 필요 (최대 3.5m)")
        else:
            ok = False
            issues[-1] += " ※ 3.5m 초과 — 운반 불가"
    if h > 4.0:
        issues.append(f"높이 {h:.2f}m > 4.0m (일반 제한)")
        if h <= 4.2:
            permits.append("높이 4.0~4.2m → 허가 노선 지정 필요")
        else:
            ok = False
            issues[-1] += " ※ 4.2m 초과 — 운반 불가"
    if l > 16.7:
        issues.append(f"길이 {l:.2f}m > 16.7m — 운반 불가")
        ok = False
    if wt > 40.0:
        issues.append(f"중량 {wt:.1f}ton > 40ton — 운반 불가")
        ok = False
    return ok, issues, permits


def generate_schedule(n_floors: int, n_mod: int, start: date) -> pd.DataFrame:
    tasks = []
    cur = start

    def add(name, days, phase, group):
        nonlocal cur
        end = cur + timedelta(days=days)
        tasks.append(
            {
                "Task": name,
                "Start": pd.Timestamp(cur),
                "Finish": pd.Timestamp(end),
                "Duration": days,
                "Phase": phase,
                "Group": group,
            }
        )
        cur = end

    add("설계·인허가", 30, "사전", "현장")
    add("기초 터파기·기초 시공", 20, "기초", "현장")
    add("코어 골조 시공", 15 + n_floors * 3, "골조", "현장")

    fac_start = start + timedelta(days=30)
    fab_days = int(n_mod * 1.5) + 20
    tasks.append(
        {
            "Task": f"공장 모듈 제작 ({n_mod}유닛)",
            "Start": pd.Timestamp(fac_start),
            "Finish": pd.Timestamp(fac_start + timedelta(days=fab_days)),
            "Duration": fab_days,
            "Phase": "공장제작",
            "Group": "공장",
        }
    )

    add("크레인 반입·설치", 5, "양중준비", "현장")
    days_per_floor = max(3, n_mod_per_floor // 2 + 1)
    for fl in range(1, n_floors + 1):
        add(f"{fl}층 모듈 양중·설치", days_per_floor, "양중설치", "현장")

    add("모듈간 접합부 처리", n_floors * 2, "접합마감", "현장")
    add("복도 MEP 및 마감", 15, "마감", "현장")
    add("외벽 조인트·방수", 10, "마감", "현장")
    add("크레인 해체·반출", 5, "철수", "현장")
    add("준공·검사", 10, "준공", "현장")

    return pd.DataFrame(tasks)


def make_3d_scene(n_floors, n_mod_per_floor, mod_w, mod_h, mod_l, crane_radius, current_floor):
    fig = go.Figure()
    gap = 0.03

    for fl in range(n_floors):
        for m in range(n_mod_per_floor):
            x0 = m * (mod_l + gap); x1 = x0 + mod_l
            y0 = 0.0;               y1 = mod_w
            z0 = fl * (mod_h + gap); z1 = z0 + mod_h

            if fl < current_floor:
                color, opacity = "#4682B4", 0.70
            elif fl == current_floor:
                color, opacity = "#FFA500", 0.92
            else:
                color, opacity = "#AAAAAA", 0.25

            vx = [x0, x1, x1, x0, x0, x1, x1, x0]
            vy = [y0, y0, y1, y1, y0, y0, y1, y1]
            vz = [z0, z0, z0, z0, z1, z1, z1, z1]
            i_i = [0, 0, 0, 1, 1, 2, 4, 4, 4, 5, 5, 6]
            j_i = [1, 2, 4, 2, 5, 3, 5, 6, 0, 6, 1, 7]
            k_i = [2, 3, 5, 3, 6, 7, 6, 7, 1, 7, 2, 3]

            fig.add_trace(
                go.Mesh3d(
                    x=vx, y=vy, z=vz,
                    i=i_i, j=j_i, k=k_i,
                    color=color, opacity=opacity,
                    showscale=False,
                    name=f"{fl+1}F-M{m+1}",
                )
            )

    # 크레인
    cx = n_mod_per_floor * (mod_l + gap) + 6.0
    cy = mod_w / 2
    crane_top = n_floors * (mod_h + gap) + 12.0

    fig.add_trace(
        go.Scatter3d(
            x=[cx, cx], y=[cy, cy], z=[0, crane_top],
            mode="lines", line=dict(color="#FFD700", width=7), name="크레인 마스트",
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=[cx - crane_radius * 0.85, cx], y=[cy, cy], z=[crane_top, crane_top],
            mode="lines", line=dict(color="#FFD700", width=4), name="크레인 붐",
        )
    )

    theta = np.linspace(0, 2 * math.pi, 72)
    fig.add_trace(
        go.Scatter3d(
            x=cx + crane_radius * np.cos(theta),
            y=cy + crane_radius * np.sin(theta),
            z=np.zeros(72),
            mode="lines",
            line=dict(color="red", width=2, dash="dash"),
            name=f"작업반경 {crane_radius}m",
        )
    )

    fig.update_layout(
        scene=dict(
            xaxis_title="길이방향 (m)",
            yaxis_title="폭방향 (m)",
            zaxis_title="높이 (m)",
            aspectmode="data",
            bgcolor="rgb(18,18,28)",
        ),
        paper_bgcolor="rgb(18,18,28)",
        font_color="white",
        height=580,
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(bgcolor="rgba(0,0,0,0.4)"),
    )
    return fig


def calc_safety_qty(n_floors, n_mod, mod_w, mod_l, mod_h):
    perim = 2 * (n_mod * mod_l + mod_w)
    return {
        "안전난간 (m)": round(perim * n_floors, 1),
        "추락방지망 (m²)": round(perim * mod_h * n_floors * 0.5, 1),
        "모듈 상부 안전생명줄 (m)": round(n_mod * mod_l * n_floors, 1),
        "아이볼트 M20 (개)": n_mod * n_floors * 4,
        "밸런스빔 (대)": max(1, n_mod // 6 + 1),
        "크레인 통제구획 펜스 (m)": round(math.pi * 2 * 5, 1),
        "모듈간 Gap 덮개판 (m)": round((n_mod - 1) * mod_w * n_floors, 1),
        "안전표지판 (개)": n_mod * n_floors + 4,
        "모듈 적층 사다리 (대)": n_floors,
        "양중용 러그 세트 (세트)": n_mod * n_floors * 4,
    }


def cpm_analysis(df: pd.DataFrame, delay_task: str, delay_days: int):
    df = df.copy().sort_values("Start").reset_index(drop=True)
    idx_list = df[df["Task"] == delay_task].index.tolist()
    if not idx_list:
        return df, 0
    i = idx_list[0]
    df.loc[i, "Finish"] = df.loc[i, "Finish"] + timedelta(days=delay_days)
    df.loc[i, "Duration"] = (df.loc[i, "Finish"] - df.loc[i, "Start"]).days
    for j in range(i + 1, len(df)):
        if df.loc[j, "Group"] == "현장":
            df.loc[j, "Start"] = df.loc[j - 1, "Finish"]
            df.loc[j, "Finish"] = df.loc[j, "Start"] + timedelta(days=int(df.loc[j, "Duration"]))
    return df, delay_days


# ── PRE-COMPUTE ───────────────────────────────────────────────────────────────
n_total = n_floors * n_mod_per_floor
sched_df = generate_schedule(n_floors, n_total, start_date)
safety_qty = calc_safety_qty(n_floors, n_mod_per_floor, mod_w, mod_l, mod_h)
ok_transport, transport_issues, transport_permits = check_transport(mod_w, mod_h, mod_l, mod_weight)

# ── MAIN UI ───────────────────────────────────────────────────────────────────
st.title("🏗️ 모듈러 건축 현장 시공 시뮬레이터")
st.caption("아주대학교 프리팹 건축 시스템 과목 | 조봉호 교수님")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📐 모듈 설정 검토",
    "📅 공정표",
    "🏗️ 4D 시뮬레이션",
    "🦺 안전 설비",
    "📦 물량 산출",
    "⏱️ 공기 지연 분석",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 : 모듈 설정 검토
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    st.header("모듈 설정 검토")

    col_t, col_f = st.columns(2)

    # ── 운반 제한 검토 ──
    with col_t:
        st.subheader("🚛 운반 제한 검토")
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
        st.markdown("**운반 제한 기준표 (도로법 시행령)**")
        limit_df = pd.DataFrame(
            {
                "항목": ["폭", "높이", "길이", "중량"],
                "일반 제한": ["2.5m", "4.0m", "16.7m", "40ton"],
                "허가 시 최대": ["3.5m", "4.2m", "—", "—"],
            }
        )
        st.table(limit_df)

    # ── 기초 형식 정보 ──
    with col_f:
        st.subheader("🏔️ 기초 형식 정보")
        fnd_info = {
            "줄기초 (Strip)": {
                "설명": "연속된 벽체 하부에 설치하는 기초. 저층 모듈러에 적합.",
                "특징": "경제적, 연약지반 부적합",
                "모듈러 적용": "1~3층 저층",
            },
            "독립기초 (Pad)": {
                "설명": "기둥 하부에 독립적으로 설치하는 기초.",
                "특징": "시공 간단, 지내력 확보 필요",
                "모듈러 적용": "2~5층, 지내력 양호 지반",
            },
            "말뚝기초 (Pile)": {
                "설명": "연약지반에서 지지력을 확보하기 위한 심층 기초.",
                "특징": "공기·비용 증가, 연약지반 필수",
                "모듈러 적용": "연약지반 전층",
            },
            "매트기초 (Mat)": {
                "설명": "건물 전면에 두꺼운 슬래브를 설치하는 기초.",
                "특징": "부동침하 방지, 비용 높음",
                "모듈러 적용": "고층 또는 지하 포함",
            },
        }
        info = fnd_info[foundation_type]
        st.info(f"**{foundation_type}**\n\n{info['설명']}")
        st.markdown(f"- **특징:** {info['특징']}")
        st.markdown(f"- **모듈러 적용 범위:** {info['모듈러 적용']}")

    st.markdown("---")

    # ── 모듈 허용오차 ──
    col_tol, col_conn = st.columns(2)
    with col_tol:
        st.subheader("📏 모듈 허용오차 (KDS 41 기준)")
        tol_len = round(mod_l * 1000 / 500, 1)
        tol_h   = round(mod_h * 1000 / 500, 1)
        tol_bow = round(mod_l * 1000 / 1000, 1)
        tol_df = pd.DataFrame(
            {
                "항목": ["길이방향 허용오차", "폭방향 허용오차", "수직도 허용오차", "휨(Bow) 허용오차"],
                "기준": ["h/500", "h/500", "h/500", "h/1000"],
                "계산값 (mm)": [tol_len, round(mod_w * 1000 / 500, 1), tol_h, tol_bow],
            }
        )
        st.table(tol_df)
        st.caption("h = 해당 방향 치수 (mm) 적용")

    with col_conn:
        st.subheader("🔩 접합 방식 상세")
        conn_info = {
            "수평/수직 플레이트": {
                "원리": "모듈 상·하부 코너에 강판을 용접 또는 볼트로 연결",
                "장점": "시공 간단, 분해 가능",
                "단점": "용접 시 현장 작업 필요",
                "Gap": "수평 30mm / 수직 30mm",
            },
            "관통형 (케이블/강봉)": {
                "원리": "수직 관통봉으로 다수 층을 한 번에 고정",
                "장점": "일체화 거동, 고층 유리",
                "단점": "설치 난이도 높음",
                "Gap": "수평 30mm / 수직 30mm",
            },
            "Locating Pin": {
                "원리": "상하 모듈 코너에 핀-소켓으로 위치 결정",
                "장점": "위치 정밀도 높음, 빠른 설치",
                "단점": "제작 정밀도 요구",
                "Gap": "수평 30mm / 수직 30mm",
            },
        }
        ci = conn_info[connection_type]
        for k, v in ci.items():
            st.markdown(f"- **{k}:** {v}")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 : 공정표
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.header("공정표 (Gantt)")

    color_map = {
        "사전": "#636EFA", "기초": "#EF553B", "골조": "#00CC96",
        "공장제작": "#AB63FA", "양중준비": "#FFA15A", "양중설치": "#19D3F3",
        "접합마감": "#FF6692", "마감": "#B6E880", "철수": "#FF97FF", "준공": "#FECB52",
    }

    gantt = px.timeline(
        sched_df,
        x_start="Start", x_end="Finish",
        y="Task", color="Phase",
        color_discrete_map=color_map,
        hover_data={"Duration": True, "Group": True},
        title="모듈러 건축 전체 공정",
    )
    gantt.update_yaxes(autorange="reversed")
    gantt.update_layout(height=520, paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
                        font_color="white", legend_title_text="공정 단계")
    st.plotly_chart(gantt, use_container_width=True)

    total_days = (sched_df["Finish"].max() - sched_df["Start"].min()).days
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("총 공사 기간", f"{total_days}일")
    m2.metric("총 모듈 수", f"{n_total}유닛")
    m3.metric("층수", f"{n_floors}층")
    m4.metric("준공 예정일", sched_df["Finish"].max().strftime("%Y-%m-%d"))

    st.markdown("---")
    st.subheader("공정 상세 일정")
    display_df = sched_df.copy()
    display_df["Start"] = display_df["Start"].dt.strftime("%Y-%m-%d")
    display_df["Finish"] = display_df["Finish"].dt.strftime("%Y-%m-%d")
    st.dataframe(display_df[["Task", "Start", "Finish", "Duration", "Phase", "Group"]],
                 use_container_width=True, hide_index=True)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 : 4D 시뮬레이션
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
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
            crane_radius, current_floor - 1 if current_floor > 0 else -1,
        )
        st.plotly_chart(fig_3d, use_container_width=True)

    with col_info:
        st.markdown("**범례**")
        st.markdown("🟦 시공 완료")
        st.markdown("🟧 현재 시공 중")
        st.markdown("⬜ 미시공")
        st.markdown("🟡 크레인")
        st.markdown("🔴 크레인 작업반경")

        st.markdown("---")
        st.markdown("**현재 공정 상태**")
        installed = current_floor * n_mod_per_floor
        remaining = n_total - installed
        st.metric("설치 완료 모듈", f"{installed}유닛")
        st.metric("잔여 모듈", f"{remaining}유닛")
        progress = installed / n_total if n_total > 0 else 0
        st.progress(progress)
        st.caption(f"진행률 {progress*100:.1f}%")

    st.markdown("---")
    st.subheader("층별 양중 안전 체크리스트")
    if current_floor > 0:
        checks = [
            f"✅ {current_floor}층 모듈 양중 전 밸런스빔 장착 확인",
            "✅ 아이볼트 M20 4점 체결 확인",
            f"✅ 풍속 10m/s 미만 확인 (크레인: {crane_type})",
            "✅ 안전생명줄 수평 설치 확인",
            "✅ 모듈간 Gap 30mm 유지 확인",
            "✅ 크레인 작업반경 내 작업자 대피 확인",
            f"✅ {current_floor-1}층 접합부 체결 완료 확인",
        ]
        for c in checks:
            st.markdown(c)
    else:
        st.info("층 슬라이더를 1 이상으로 설정하면 안전 체크리스트가 표시됩니다.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 : 안전 설비
# ══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.header("안전 설비 계획")

    st.subheader("🏗️ 양중 작업 안전 설비")
    st.markdown("""
| 설비 | 사양 | 기준 | 비고 |
|------|------|------|------|
| 밸런스빔 | 모듈 길이 이상 | 산업안전보건기준규칙 | 4점 리프팅 균형 유지 |
| 아이볼트 | M20 이상 | KS B 1031 | 모듈 4코너 설치 |
| 와이어로프 | 6×37 이상 | 안전인증 제품 | 안전율 5 이상 |
| 후크 해지장치 | 자동 해지형 | 의무 사항 | 낙하 방지 |
""")

    st.subheader("🧱 모듈 설치 후 안전 설비")
    st.markdown("""
| 설비 | 사양 | 설치 위치 | 비고 |
|------|------|-----------|------|
| 수평 안전생명줄 | Φ16mm 강선 | 모듈 상부 양 측면 | 작업자 이동 시 연결 |
| 안전난간 | H=900~1200mm | 개구부·외측 | 산업안전보건기준 |
| 추락방지망 | #4, 10×10cm | 외주부 전체 | 작업 층 하부 |
| 임시 가새 | H형강 또는 각파이프 | 단부 모듈 | 설치 직후 즉시 설치 |
""")

    st.subheader("🔲 모듈간 Gap 덮개 설비")
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.markdown("""
| 항목 | 기준값 |
|------|--------|
| 수평 모듈간 Gap | 30mm |
| 수직 모듈간 Gap | 30mm |
| 덮개판 재질 | 강판 t=3.2mm 이상 |
| 덮개판 고정 | 볼트 또는 용접 |
""")
    with col_g2:
        st.info("Gap 덮개판은 모듈 설치 즉시 설치하여 작업자 발 끼임 방지")

    st.subheader("🚧 크레인 배타적 구역 (Exclusion Zone)")
    st.markdown(f"""
| 항목 | 내용 |
|------|------|
| 선택 크레인 | {crane_type} |
| 작업 반경 | {crane_radius}m |
| 배타적 구역 반경 | 5m (크레인 주변) |
| 출입 통제 방법 | 이동식 울타리 + 경보장치 |
| 풍속 작업 중지 | 순간 풍속 10m/s 초과 시 |
| 강풍 경보 | 순간 풍속 15m/s — 즉시 작업 중지 |
""")

    st.subheader("🚛 운반·반입 안전 설비")
    st.markdown("""
| 설비 | 내용 |
|------|------|
| 과적 방지 | 축하중 10ton 이하 확인 |
| 고박 장치 | 모듈 4코너 체인블록 고정 |
| 호송차 배치 | 폭 초과 모듈 이송 시 앞·뒤 호송차 |
| 야간 이송 제한 | 도심지 야간(22:00~06:00) 이송 금지 원칙 |
""")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 : 물량 산출
# ══════════════════════════════════════════════════════════════════════════════
with tab5:
    st.header("안전 설비 물량 산출")

    col_bar, col_tbl = st.columns([3, 2])
    with col_bar:
        qty_df = pd.DataFrame(
            list(safety_qty.items()), columns=["항목", "수량"]
        )
        bar = px.bar(
            qty_df, x="수량", y="항목", orientation="h",
            color="수량", color_continuous_scale="Blues",
            title="안전 설비 물량",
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
        st.markdown("---")
        st.subheader("모듈 기본 정보 요약")
        mod_sum = pd.DataFrame(
            {
                "항목": ["폭", "층고", "길이", "중량", "층수", "층당 모듈", "총 모듈"],
                "값": [
                    f"{mod_w}m", f"{mod_h}m", f"{mod_l}m",
                    f"{mod_weight}ton", f"{n_floors}층",
                    f"{n_mod_per_floor}유닛", f"{n_total}유닛",
                ],
            }
        )
        st.dataframe(mod_sum, use_container_width=True, hide_index=True)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 6 : 공기 지연 분석 (CPM)
# ══════════════════════════════════════════════════════════════════════════════
with tab6:
    st.header("공기 지연 분석 (CPM)")

    col_in1, col_in2 = st.columns(2)
    with col_in1:
        delay_task = st.selectbox(
            "지연 발생 공정 선택",
            sched_df["Task"].tolist(),
        )
    with col_in2:
        delay_days = st.number_input(
            "지연 일수 (일)", min_value=0, max_value=120, value=0, step=1
        )

    if delay_days > 0:
        delayed_df, total_delay = cpm_analysis(sched_df, delay_task, delay_days)

        col_orig, col_del = st.columns(2)
        orig_end = sched_df["Finish"].max()
        new_end  = delayed_df["Finish"].max()
        actual_delay = (new_end - orig_end).days

        with col_orig:
            st.metric("원래 준공 예정일", orig_end.strftime("%Y-%m-%d"))
        with col_del:
            st.metric(
                "지연 후 준공 예정일",
                new_end.strftime("%Y-%m-%d"),
                delta=f"+{actual_delay}일",
                delta_color="inverse",
            )

        combined = pd.concat(
            [
                sched_df.assign(구분="원래 계획"),
                delayed_df.assign(구분="지연 후"),
            ]
        )
        fig_cpm = px.timeline(
            combined,
            x_start="Start", x_end="Finish",
            y="Task", color="구분",
            color_discrete_map={"원래 계획": "#636EFA", "지연 후": "#EF553B"},
            title=f"'{delay_task}' {delay_days}일 지연 시 공정 변화",
            barmode="overlay",
        )
        fig_cpm.update_yaxes(autorange="reversed")
        fig_cpm.update_layout(
            height=540, paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
            font_color="white", opacity=0.75,
        )
        st.plotly_chart(fig_cpm, use_container_width=True)

        st.subheader("지연 파급 영향 분석")
        delayed_tasks = []
        for _, row in delayed_df.iterrows():
            orig_row = sched_df[sched_df["Task"] == row["Task"]]
            if not orig_row.empty:
                orig_finish = orig_row.iloc[0]["Finish"]
                diff = (row["Finish"] - orig_finish).days
                if diff > 0:
                    delayed_tasks.append(
                        {"공정": row["Task"], "원래 완료": orig_finish.strftime("%Y-%m-%d"),
                         "지연 완료": row["Finish"].strftime("%Y-%m-%d"),
                         "지연일": diff}
                    )
        if delayed_tasks:
            st.dataframe(
                pd.DataFrame(delayed_tasks), use_container_width=True, hide_index=True
            )

        st.subheader("주요 지연 원인 분류")
        cause_df = pd.DataFrame(
            {
                "원인 유형": ["날씨·풍속 초과", "모듈 품질 불량", "크레인 고장", "운반 지연", "접합부 재시공", "인허가 지연"],
                "해당 공정": [
                    "양중설치 전 공정",
                    "공장 모듈 제작",
                    "크레인 반입·설치, 양중설치",
                    "공장 모듈 제작",
                    "모듈간 접합부 처리",
                    "설계·인허가",
                ],
                "예방 대책": [
                    "기상 예보 모니터링, 풍속 10m/s 기준 작업 중지",
                    "출하 전 공장 검수, 치수·도장 확인",
                    "정기 점검, 예비 크레인 협력업체 확보",
                    "납기 여유분 확보, 복수 물류사 계약",
                    "설치 즉시 접합 품질 검사",
                    "인허가 일정 조기 착수",
                ],
            }
        )
        st.dataframe(cause_df, use_container_width=True, hide_index=True)

    else:
        st.info("지연 일수를 1 이상 입력하면 CPM 지연 분석 결과가 표시됩니다.")

        st.subheader("주요 공정별 리스크 평가")
        risk_df = pd.DataFrame(
            {
                "공정": ["공장 모듈 제작", "기초 시공", "크레인 양중", "모듈간 접합", "외벽 마감"],
                "리스크 수준": ["중", "중", "상", "중", "하"],
                "주요 리스크": [
                    "품질 불량, 납기 지연",
                    "지반 조건, 기후",
                    "강풍, 장비 고장",
                    "치수 오차, 볼트 체결",
                    "방수·기밀 불량",
                ],
                "대응 방안": [
                    "출하 검수 강화",
                    "지반조사 선행",
                    "기상 모니터링",
                    "시공 전 시뮬레이션",
                    "검사 프로토콜 수립",
                ],
            }
        )
        st.dataframe(risk_df, use_container_width=True, hide_index=True)
