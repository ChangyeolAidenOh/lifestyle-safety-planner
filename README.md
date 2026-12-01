# Lifestyle Safety & Reward Planner

> 공공데이터 기반 생활권 안전 정보 + AI 맞춤 예방 가이드 + 리워드 미션 연동 서비스 프로토타입

**Independent Project**

---

## 목표

보험사 모바일 앱 고객이 **자신의 생활 동선(거주지, 직장, 출퇴근)에 대한 안전 정보를 쉽게 확인**하고, **예방 행동 -> 리워드 미션 -> 보장 점검**으로 이어지도록 설계한 서비스 프로토타입.

설계 원칙:
- **예방 중심**: 예방 행동 안내에만 사용하고, 보험료 산정이나 인수심사에는 쓰지 않는다.
- **안전 정보 표현**: 수치 순위 대신 양호 / 주의 / 경고 3단계로 안내한다.
- **위치 정보 미저장**: 입력값은 실시간 계산에만 쓰고 저장하지 않는다.

---

## 아키텍처

```
[사용자 입력]
거주지 / 직장 (서울 25개 자치구) / 이동수단 / 연령대 / 가구 유형
(서버 미저장, 실시간 계산 후 폐기)
         |
         v
[Layer 1: 공공데이터 수집 및 적재]
|-- 교통사고 다발지점 (도로교통공단 TAAS API)
|-- 대기질 (에어코리아 API)
|-- 범죄 / 화재 / 침수 이력 / 의료기관 (CSV 파서)
|-- PostgreSQL raw -> staging -> mart (Streamlit Cloud는 CSV fallback)
         |
         v
[Layer 2: 안전 수준 산출]
|-- 주소 문자열에서 자치구 추출, 서울 25개 구로 한정
|-- 서울시 25개 구 분포 대비 백분위 (건수 0인 구 포함)
|-- 거주지와 직장을 5:3으로 가중 평균
|-- XGBoost + SHAP 카테고리별 기여도
         |
         v
[Layer 3: 3갈래 출력]
|-- (A) 안전 & 예방 가이드
|       |-- Rule-based 기본 가이드
|       |-- LLM 맞춤 가이드 (Ollama Qwen 2.5 / Anthropic Haiku fallback)
|       |-- A/B 비교 평가 패널
|-- (B) 리워드 미션
|       |-- 카테고리 트리거 미션 (8개)
|       |-- 포인트 적립 + 레벨 시스템 (입문자 -> 실천러 -> 매니저 -> 마스터)
|-- (C) 보장 점검 체크리스트
         |
         v
[Layer 4: 생활권 안전 맵]
Folium + V-World 배경지도, 동선 오버레이, 히트맵, 레이어 전환
```

---

## 주요 기능

### 1. 생활권 안전 지도 (Tab 1)
거주지와 직장 마커, 출퇴근 동선 오버레이, 교통사고 다발지 클러스터, 응급의료기관 레이어.

<p align="center">
  <img src="figures/tab1_safety_map.png" width="700" />
</p>

### 2. 안전 요약 + XGBoost/SHAP 분석 (Tab 2)
6개 카테고리 레이더 차트, 양호 / 주의 / 경고 카드, 구별 카테고리 기여도를 SHAP으로 분해한 차트.

<p align="center">
  <img src="figures/tab2_safety_summary.png" width="700" />
</p>
<p align="center">
  <img src="figures/tab2_shap_analysis.png" width="700" />
</p>

### 3. AI 맞춤 예방 가이드 + 리워드 미션 (Tab 3)
Rule-based 기본 가이드와 **LLM(Ollama Qwen 2.5 7B) 맞춤 가이드를 A/B 비교**. 카테고리별 리워드 미션과 4단계 레벨 시스템.

<p align="center">
  <img src="figures/tab3_action_guide.png" width="700" />
</p>

### 4. 지역 탐색 (Tab 4)
교통사고 히트맵, 의료기관 분포, 침수 이력, 대기질 측정소 등 **4개 데이터 레이어를 전환**하며 서울시 전체를 탐색.

<p align="center">
  <img src="figures/tab4_safety_explorer.png" width="700" />
</p>

### 5. 데이터 & 트렌드 (Tab 5)
데이터 출처와 갱신 주기 표, 연도별 / 월별 트렌드 차트, WHO 및 환경부 기준선, 산출 방법 설명.

---

## 데이터 소스

| 카테고리 | 출처 | 수집 방식 | 현재 데이터 | 범위 |
|---|---|---|---|---|
| 교통사고 다발지점 | 도로교통공단 (TAAS) | API (data.go.kr) | 실데이터 | 2022~2023년 전국 1,242지점 중 서울 150지점 사용 |
| 대기질 | 에어코리아 | API (data.go.kr) | 실데이터 | 종로구, 강남구, 마포구 측정소 시간별 PM2.5 / PM10 |
| 범죄 발생 | 경찰청 | CSV 파서 | 샘플 | 서울 25개 구 |
| 화재 | 소방청 | CSV 파서 | 샘플 | 서울 25개 구 |
| 침수 이력 | 서울시 열린데이터광장 | CSV 파서 | 샘플 | 서울 10개 구 |
| 의료기관 | 건강보험심사평가원 | CSV 파서 | 샘플 | 서울 25개 구 |

샘플 데이터는 `scripts/generate_sample_data.py`로 생성한 값이며, 실데이터로 교체하는 작업을 진행하고 있다.

---

## 기술 스택

```
Python 3.10 | PostgreSQL 16 (Docker) | CSV Fallback (Streamlit Cloud 배포용)
XGBoost + SHAP (카테고리 기여도 분석)
Ollama (Qwen 2.5 7B) + Anthropic Haiku (LLM 맞춤 가이드)
Folium + V-World 배경지도 (국토교통부)
Plotly + Streamlit (대시보드)
공공데이터포털 API + CSV
```

---

## LLM 통합: Rule-based vs AI 맞춤 A/B 비교

| 항목 | 기본 가이드 (Rule-based) | AI 맞춤 가이드 (LLM) |
|---|---|---|
| 생성 방식 | 카테고리 x 안전 수준 템플릿 매칭 | 프로필 + 안전 데이터 -> LLM 자연어 생성 |
| 구체성 | 범용 ("교통사고 다발지역 주의") | 지역 특정 ("강남구 퇴근 시간대 사고 다발") |
| 백엔드 | 없음 (즉시) | 1차: Ollama 로컬 / 2차: Anthropic Haiku |
| 평가 | A/B 비교 패널에서 사용자가 직접 평가 | 구체성, 실행 가능성, 톤 3개 기준 |

---

## 리워드 미션 Gamification

### 미션 구조

| 안전 카테고리 | 미션 | 포인트 |
|---|---|---|
| 교통 안전 | 안전운전 주간 체크리스트 완료 | 100P |
| 교통 안전 | 야간 안전경로 공유 인증 | 50P |
| 교통 안전 | 대중교통 이용 5회 인증 | 200P |
| 건강 환경 | 건강검진 예약 인증 | 500P |
| 건강 환경 | 미세먼지 나쁨 시 실내 운동 인증 | 30P |
| 의료 접근성 | 가까운 병원/응급실 즐겨찾기 등록 | 50P |
| 가족 활동 | 가족 생활안전 체크리스트 완료 | 100P |
| 가족 활동 | 가족 응급 연락처 등록 | 50P |

### 레벨 시스템

| 레벨 | 누적 포인트 |
|---|---|
| 안전 입문자 | 0P 이상 |
| 안전 실천러 | 200P 이상 |
| 안전 매니저 | 500P 이상 |
| 안전 마스터 | 1,000P 이상 |

---

## RPA: 공공데이터 자동 갱신

```bash
# 대기질만 갱신 (시간 단위 가능)
python scripts/auto_refresh.py --air-only

# 전체 갱신 (CSV 재파싱 + API)
python scripts/auto_refresh.py

# 교통사고 포함 전체 (주간)
python scripts/auto_refresh.py --full

# Cron 예시: 매일 06시 대기질 갱신
0 6 * * * cd /path/to/project && .venv/bin/python scripts/auto_refresh.py --air-only >> logs/refresh.log 2>&1

# Cron 예시: 매주 월요일 전체 갱신
0 6 * * 1 cd /path/to/project && .venv/bin/python scripts/auto_refresh.py --full >> logs/refresh.log 2>&1
```

갱신 결과는 `data/raw/refresh_status.json`에 기록.

---

## Quick Start

### CSV 모드 (기본)

`data/sample/`의 CSV를 그대로 읽는다.

```bash
git clone https://github.com/ChangyeolAidenOh/lifestyle-safety-planner.git
cd lifestyle-safety-planner
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m streamlit run dashboard/app.py
```

### PostgreSQL 모드

`.env`에 `POSTGRES_PASSWORD`를 채우고 `USE_CSV_FALLBACK=false`로 바꾼 뒤 실행한다. 적재 스크립트는 매번 대상 테이블을 비우고 한 트랜잭션 안에서 다시 채우므로 여러 번 실행해도 결과가 같다.

```bash
docker compose up -d
python -m scripts.load_to_postgres
python -m streamlit run dashboard/app.py
```

### LLM 맞춤 가이드 (선택)

```bash
ollama pull qwen2.5:7b
```

배경지도는 `.env`의 `VWORLD_API_KEY`가 있으면 V-World, 없으면 OpenStreetMap으로 표시된다.

---

## 프로젝트 구조

```
lifestyle-safety-planner/
|-- config.py                              # 중앙 설정 (DB, LLM, 가중치, 임계값)
|-- collectors/
|   |-- traffic.py                         # 교통사고 API 수집기 (data.go.kr)
|   |-- air_quality.py                     # 대기질 API 수집기 (AirKorea)
|   |-- crime.py                           # 범죄 통계 CSV 파서
|   |-- flood.py                           # 침수 이력 CSV 파서
|   |-- medical.py                         # 의료기관 CSV 파서
|   |-- fire.py                            # 화재 통계 CSV 파서
|-- pipeline/
|   |-- db.py                              # PostgreSQL 조회 + CSV fallback
|   |-- safety_scorer.py                   # 자치구 정규화 + 백분위 안전 수준
|   |-- xgb_explainer.py                   # XGBoost 학습 + SHAP 기여도 분석
|-- llm/
|   |-- backend.py                         # Ollama + Anthropic Haiku 라우터
|   |-- prompts.py                         # 한국어 프롬프트 (wellness 톤)
|   |-- guide_generator.py                 # Rule-based + LLM A/B 가이드 생성
|-- dashboard/
|   |-- app.py                             # Streamlit 메인 (5탭)
|   |-- tabs/
|       |-- tab1_safety_map.py             # Folium 안전 지도 (V-World 배경지도)
|       |-- tab2_safety_summary.py         # 레이더 차트 + SHAP 분석
|       |-- tab3_action_guide.py           # 예방 가이드 + 리워드 + 레벨
|       |-- tab4_safety_explorer.py        # 히트맵 자유 탐색
|       |-- tab5_data_trend.py             # 트렌드 + 산출 방법
|-- scripts/
|   |-- init_db.sql                        # PostgreSQL 3-tier 스키마
|   |-- load_to_postgres.py                # CSV -> raw -> staging -> mart 적재
|   |-- auto_refresh.py                    # RPA 자동 갱신 (cron 연동)
|   |-- generate_sample_data.py            # 샘플 데이터 생성
|-- data/
|   |-- raw/                               # 수집 원본 데이터
|   |-- sample/                            # 대시보드용 데이터 (CSV fallback, 적재 원본)
|-- figures/                               # 대시보드 스크린샷
|-- .streamlit/config.toml                 # Streamlit 테마
|-- .env.example                           # 환경 변수 템플릿
|-- docker-compose.yml                     # PostgreSQL 16 (port 5439)
|-- requirements.txt
```

---

## 산출 방법

### 안전 수준 산출
1. 각 데이터의 주소 문자열에서 자치구명을 추출하고, 서울 25개 구에 해당하는 행만 남긴다.
2. 사용자가 선택한 구의 카테고리별 수치를 **서울시 25개 구 분포 대비 백분위**로 환산한다. 건수형 지표는 기록이 없는 구를 0건으로 포함하고, 평균형 지표(대기질)는 측정값이 있는 구만 비교한다.
3. 거주지와 직장의 결과를 **5:3으로 가중 평균**한다 (거주지 62.5%, 직장 37.5%).
4. 수준 판정: 양호 (하위 33%), 주의 (33~66%), 경고 (상위 33%).

### XGBoost + SHAP 기여도 분석
- 25개 구 x 7개 지표로 XGBoost Regressor를 학습한다. 타깃은 7개 지표를 min-max 정규화해 평균한 종합 점수다.
- SHAP TreeExplainer로 각 구의 종합 점수에 어떤 카테고리가 얼마나 기여했는지 분해한다.
- XGBoost 2.0+ / SHAP 호환을 위한 3단계 fallback: TreeExplainer -> Explainer(callable) -> feature_importances_.

### LLM 개인화
- System prompt에 PM2.5 기준값과 wellness 톤 규칙을 포함한다.
- 로컬 Ollama (Qwen 2.5 7B)를 먼저 호출하고, 연결되지 않으면 Anthropic Haiku로 넘어간다.
- "양호" 카테고리는 LLM에 전달하지 않아 입력 토큰을 줄인다.

---

## 기술적 도전 과제와 해결

| 과제 | 해결 |
|---|---|
| 공공데이터 해상도 불일치 (지점 / 관할 / 측정소) | 모든 지표를 자치구 단위로 집계해 비교 |
| 주소 표기 차이로 구 매칭 오류 ("중구"가 다른 시의 중구까지 포함, 전국 지점 단위 집계로 백분위가 한쪽으로 쏠림) | 정규식으로 자치구명을 추출해 서울 25개 구로 한정하고, 0건 구까지 포함한 25개 구 분포로 백분위 계산 |
| 에어코리아가 자정을 전날 "24:00"으로 표기해 시각 파싱 실패 | 다음 날 00:00으로 변환, 키 값이 비어 있는 행은 적재 단계에서 건너뛰고 건수를 출력 |
| 배경지도 제공처의 정책 변경으로 지도에 워터마크 표시 | 국토교통부 V-World WMTS로 교체, 키가 없으면 OpenStreetMap으로 대체 |
| XGBoost 2.0 + SHAP 호환 오류 | 3단계 fallback (TreeExplainer -> callable -> feature_importances_) |
| LLM 응답 길이 / 품질 불안정 | max_tokens 제한 + "양호 제외" 입력 압축 + 기준값 가이드 |
| Streamlit Cloud에서 Ollama 불가 | LLMRouter 자동 fallback (로컬 -> 클라우드) |
| CSV fallback과 PostgreSQL 이중 구조 | `USE_CSV_FALLBACK` 플래그로 전환, DB 조회 실패 시 CSV로 자동 대체 |

---

## 설계 포인트

1. **장비 없는 생활권 안전 정보**: 텔레매틱스 센서 없이 공공데이터만으로 안전 정보와 리워드 미션을 연결
2. **Rule-based vs LLM A/B 비교**: 같은 입력에서 두 가이드를 나란히 보여 주고 사용자가 직접 평가
3. **재방문 동기**: 이사, 이직, 통근 변경 시 재생성 + 주간 미션
4. **공공데이터 자동 갱신**: cron 연동 스크립트로 API 데이터를 주기적으로 갱신

---

## 재사용한 설계 패턴

| 패턴 | 출처 프로젝트 | 이 프로젝트에서의 적용 |
|---|---|---|
| 공공데이터 리스크 스코어링 | cnp-voc-pipeline | 위치 -> 안전 카테고리 |
| XGBoost + SHAP | sensor-governance-platform | 카테고리 기여도 분해 |
| PostgreSQL 3-tier ETL | sportswear-brand-monitor | 공공데이터 파이프라인 (raw -> staging -> mart) |
| 멀티 백엔드 LLM 라우터 | consumer-signal-agentic-platform | LLMRouter (로컬 -> 클라우드 fallback) |
| CSV Fallback 배포 | sportswear-brand-monitor | Streamlit Cloud 배포 |

---

## 향후 로드맵

- [ ] 범죄, 화재, 침수 이력, 의료기관 실데이터 교체
- [ ] 대기질 서울 25개 구 측정소 전체 수집
- [ ] 출퇴근 경로가 지나는 구를 가중 평균에 반영
- [ ] XGBoost 타깃을 외부 결과 지표로 교체
- [ ] 배포 환경에 LLM 맞춤 가이드 연결
- [ ] 서울 외 수도권 (경기 / 인천) 확장
- [ ] 리워드 미션 완료 인증 UI (카메라 / GPS 연동)
- [ ] SHAP Waterfall 차트 추가 (개별 지표 상세)

---

*Independent Project | Changyeol Oh | [GitHub](https://github.com/ChangyeolAidenOh)*
