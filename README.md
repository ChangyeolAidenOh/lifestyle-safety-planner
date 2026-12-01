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
|-- 화재 원인별 (KOSIS API)
|-- 범죄 / 침수 이력 / 의료기관 (CSV 파서)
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
|       |-- 같은 기준으로 고른 최대 3개 항목
|       |-- Rule-based 기본 가이드
|       |-- LLM 맞춤 가이드 (Anthropic Claude Sonnet 5.5)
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
Rule-based 기본 가이드와 **LLM(Claude Sonnet 5.5) 맞춤 가이드를 A/B 비교**. 카테고리별 리워드 미션과 4단계 레벨 시스템.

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
| 화재 | 서울특별시 소방재난본부 (KOSIS) | API (kosis.kr) | 실데이터 | 2020~2024년 서울 25개 구, 원인별 |
| 침수 이력 | 서울시 열린데이터광장 | CSV 파서 | 샘플 | 서울 10개 구 |
| 의료기관 | 건강보험심사평가원 | CSV 파서 | 샘플 | 서울 25개 구 |

샘플 데이터는 `scripts/generate_sample_data.py`로 생성한 값이며, 실데이터로 교체하는 작업을 진행하고 있다.

---

## 기술 스택

```
Python 3.10 | PostgreSQL 16 (Docker) | CSV Fallback (Streamlit Cloud 배포용)
XGBoost + SHAP (카테고리 기여도 분석)
Anthropic Claude Sonnet 5.5 (LLM 맞춤 가이드)
Folium + V-World 배경지도 (국토교통부)
Plotly + Streamlit (대시보드)
공공데이터포털 API + KOSIS API + CSV
```

---

## LLM 통합: Rule-based vs AI 맞춤 A/B 비교

| 항목 | 기본 가이드 (Rule-based) | AI 맞춤 가이드 (LLM) |
|---|---|---|
| 다루는 항목 | 경고 우선, 최대 3개 | 기본 가이드와 같은 3개 |
| 생성 방식 | 카테고리 x 안전 수준 템플릿 매칭 | 프로필 + 안전 데이터 -> LLM 자연어 생성 |
| 구체성 | 범용 ("교통사고 다발지역 주의") | 지역과 수치 인용 ("강남구 교통사고 다발지점 사고 318건 (서울 25개 구 중 가장 많음)") |
| 엔진 | 없음 (즉시) | Anthropic Claude Sonnet 5.5 |
| 클릭당 비용 | 없음 | 약 $0.005 (호출 1회, 프로필 5개 평균 실측) |
| 평가 | A/B 비교 패널에서 사용자가 직접 평가 | 구체성, 실행 가능성, 톤 3개 기준 |

### 엔진 변경 과정

초기 개발 단계에서는 API 비용 없이 프롬프트를 반복 실험하기 위해 로컬 Ollama(Qwen 2.5 7B)를 1차 엔진으로, Anthropic을 대체 엔진으로 두었다. 배포 환경에서 맞춤 가이드를 실제로 동작시키는 단계에서 엔진을 Anthropic Claude 하나로 통일했다. 배포 환경에서는 로컬 모델을 쓸 수 없고, 같은 입력에 두 엔진이 서로 다른 답을 내면 A/B 비교 기준이 흔들리며, 자동 대체가 일어나면 어떤 엔진이 답했는지 알기 어려웠기 때문이다. 지금은 API 키가 없거나 호출이 실패하면 다른 모델로 넘어가지 않고 상태를 표시하며, 화면에 생성 모델 ID를 함께 보여 준다.

### 모델 선택

같은 프롬프트와 프로필 5개(거주지, 직장, 이동수단, 가구 유형이 서로 다름)로 Claude 세 모델을 비교했다 (`scripts/llm_model_compare.py`). 자동 검사는 5개다: 전달한 항목만 다뤘는지, 수치가 그대로인지, 순위가 그대로인지, 금지 표현이 없는지, 응답이 잘리지 않았는지.

| 모델 | 자동 검사 통과 | 지시 준수 (형식, 라벨, 톤) | 클릭당 비용 | 응답 시간 |
|---|---|---|---|---|
| Claude Haiku 5.5 | 25 / 25 | 5개 중 2개에서 위치 라벨 또는 어미가 지시와 다름 | $0.0003 | 2.9초 |
| Claude Sonnet 5.5 | 25 / 25 | 5개 모두 준수 | $0.0051 | 3.4초 |
| Claude Opus 5.5 | 25 / 25 | 5개 모두 준수 (thinking을 끌 수 없어 출력 토큰 2배) | $0.0171 | 7.0초 |

수치와 순위를 코드에서 계산해 넘기는 구조에서는 세 모델 모두 사실을 틀리지 않았다. Sonnet 5.5는 형식과 톤 지시를 가장 안정적으로 지켰고, Opus 5.5는 그보다 나은 점이 없이 대기 시간과 비용만 늘었다. Sonnet 5.5를 기본 모델로 둔다. 비용이 우선이면 `ANTHROPIC_MODEL=claude-haiku-5-5`로 바꾸면 되고, 정확성 검사 결과는 같다.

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

# 교통사고, 화재 포함 전체 (주간)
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

`.env`에 `ANTHROPIC_API_KEY`를 넣으면 Tab 3의 AI 맞춤 가이드가 활성화된다. 키가 없으면 기본 가이드만 표시된다. 버튼 한 번에 드는 토큰과 비용은 아래 스크립트로 확인할 수 있다 (API 호출 1회).

```bash
python -m scripts.llm_cost_dryrun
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
|   |-- fire.py                            # 화재 통계 API 수집기 (KOSIS)
|   |-- kosis.py                           # KOSIS Open API 클라이언트
|-- pipeline/
|   |-- db.py                              # PostgreSQL 조회 + CSV fallback
|   |-- safety_scorer.py                   # 자치구 정규화 + 백분위 안전 수준
|   |-- xgb_explainer.py                   # XGBoost 학습 + SHAP 기여도 분석
|-- llm/
|   |-- backend.py                         # Anthropic Claude 백엔드 + 토큰 사용량 집계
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
|   |-- llm_cost_dryrun.py                 # 맞춤 가이드 1회 생성의 토큰과 비용 측정
|   |-- llm_model_compare.py               # 프로필 5개로 Claude 모델 비교 (자동 검사 + 비용)
|   |-- kosis_probe.py                     # KOSIS 통계표 검색과 구조 확인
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
- 기본 가이드와 같은 선택 함수로 항목을 고른다: 카테고리별로 더 나쁜 위치를 남기고, 경고를 먼저, 최대 3개.
- 수치와 순위 문구("서울 25개 구 중 가장 많음")는 코드에서 계산해 넘기고, 모델에는 그대로 인용하라고 지시한다.
- 프로필은 사이드바에 보이는 한글 그대로(연령대, 가구 유형, 이동수단) 전달한다.
- System prompt에 PM2.5 기준값과 wellness 톤 규칙을 포함한다.

---

## 기술적 도전 과제와 해결

| 과제 | 해결 |
|---|---|
| 공공데이터 해상도 불일치 (지점 / 관할 / 측정소) | 모든 지표를 자치구 단위로 집계해 비교 |
| 주소 표기 차이로 구 매칭 오류 ("중구"가 다른 시의 중구까지 포함, 전국 지점 단위 집계로 백분위가 한쪽으로 쏠림) | 정규식으로 자치구명을 추출해 서울 25개 구로 한정하고, 0건 구까지 포함한 25개 구 분포로 백분위 계산 |
| 에어코리아가 자정을 전날 "24:00"으로 표기해 시각 파싱 실패 | 다음 날 00:00으로 변환, 키 값이 비어 있는 행은 적재 단계에서 건너뛰고 건수를 출력 |
| KOSIS API가 키에 따옴표가 없는 비표준 JSON을 반환해 파싱 실패 | 키를 따옴표로 감싼 뒤 파싱하는 클라이언트로 통일, 연도별 호출로 요청당 셀 제한 회피 |
| 배경지도 제공처의 정책 변경으로 지도에 워터마크 표시 | 국토교통부 V-World WMTS로 교체, 키가 없으면 OpenStreetMap으로 대체 |
| XGBoost 2.0 + SHAP 호환 오류 | 3단계 fallback (TreeExplainer -> callable -> feature_importances_) |
| LLM이 백분위를 "상위 N%"로 바꾸면서 일부 항목을 반대로 변환 | 순위 문구를 코드에서 계산해 넘기고, 모델은 그대로 인용만 하도록 지시 |
| LLM이 길이 지시를 무시하고 7개 항목을 쓰다가 응답 한도에서 문장 중간에 잘림 | 길이를 프롬프트에 맡기지 않고, 기본 가이드와 같은 선택 함수로 최대 3개 항목만 전달 |
| 같은 프롬프트인데 호출마다 제목이 붙거나 문단 형식이 바뀜 | 출력 형식을 프롬프트에 명시 (`- **카테고리 (위치)**: ` 한 줄, 제목과 맺음말 없음) |
| 내부 코드값(air_quality, work, 30s)이 그대로 프롬프트에 들어가 모델이 라벨을 임의로 만듦 | 카테고리, 위치, 프로필을 화면과 같은 한글 이름으로 변환해 전달 |
| 화면에 쓰이지 않는 두 번째 LLM 호출(리워드 설명)이 클릭마다 실행 | 기본값에서 제외해 클릭당 호출 1회 |
| 로컬 엔진이 꺼져 있을 때 대체 엔진으로 조용히 넘어가 어떤 모델이 답했는지 불분명 | 엔진을 하나로 통일, 키가 없거나 호출이 실패하면 상태를 표시, 화면에 모델 ID 표시 |
| Claude 5.5 세대 API 변경 (temperature 미지원, thinking 기본 활성, thinking을 끄는 값이 모델마다 다르고 Opus 5.5는 끌 수 없음) | temperature 제거, 모델별 값으로 thinking 끄기 (Sonnet 5.5 `between_tools`, Haiku 5.5 `disabled`, Opus 5.5는 필드 생략 + max_tokens 여유분), 응답에서 text 블록만 추출 |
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
| 명시적 LLM 설정 + 화면에 모델 표시 | consumer-signal-agentic-platform | 단일 엔진, 대체 없이 상태 표시 |
| CSV Fallback 배포 | sportswear-brand-monitor | Streamlit Cloud 배포 |

---

## 향후 로드맵

- [ ] 범죄, 침수 이력, 의료기관 실데이터 교체
- [ ] 대기질 서울 25개 구 측정소 전체 수집
- [ ] 출퇴근 경로가 지나는 구를 가중 평균에 반영
- [ ] XGBoost 타깃을 외부 결과 지표로 교체
- [ ] 배포 환경에 LLM 맞춤 가이드 연결
- [ ] 서울 외 수도권 (경기 / 인천) 확장
- [ ] 리워드 미션 완료 인증 UI (카메라 / GPS 연동)
- [ ] SHAP Waterfall 차트 추가 (개별 지표 상세)

---

*Independent Project | Changyeol Oh | [GitHub](https://github.com/ChangyeolAidenOh)*
