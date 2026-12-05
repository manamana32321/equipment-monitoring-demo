# equipment-monitoring-demo

반도체 Scrubber 계열 설비 모니터링·경보 전달 데모. **모의(가짜) 데이터만** 사용 — 실제 설비/사내 데이터 없음.

```
simulator(가짜 설비 9대) --5초마다 값--> Prometheus --쿼리--> Grafana(대시보드)
                                           └ rules.yml(경보 규칙) --> Alertmanager --> Discord 채널
```

| 구성 | 하는 일 |
|---|---|
| simulator | 가짜 설비가 센서 값을 계속 만들어 냄. 고장 주입 가능 |
| Prometheus | 값을 5초마다 받아 저장, 기준을 넘으면 경보(warning/critical) |
| Grafana | 설비 종류별 그래프 화면 |
| Alertmanager | 경보를 Discord 채널로 보냄 (해제되면 해제 알림도) |

## 로컬 실행

필요: Docker Desktop (Windows면 WSL2 포함)

```bash
git clone https://github.com/manamana32321/equipment-monitoring-demo.git
cd equipment-monitoring-demo
docker compose up -d --build
```

| 화면 | 주소 |
|---|---|
| Grafana 대시보드 | http://localhost:3000 |
| Prometheus (경보 상태: Alerts 탭) | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |
| simulator (설비 목록·사용법) | http://localhost:8000 |
| 시연 조작 페이지 (휴대폰용 버튼) | http://localhost:8080/control |

종료: `docker compose down`

### Discord 알림 받기 (선택)

`alertmanager/secret/webhook-url` 파일에 Discord 웹훅 주소 한 줄을 넣는다 (형식은 `webhook-url.example`).
이 파일은 git에 올라가지 않는다(`.gitignore`). 없으면 경보는 Prometheus·Alertmanager 화면에만 뜬다.

## 설비

| 종류(type) | 설비 이름 | 주요 센서 |
|---|---|---|
| 번(BURNWET) `burnwet` | `burnwet-01` ~ `burnwet-03` | 인렛/챔버 압력(torr), 웻탱크/이그저스트 온도(℃), LNG 유량(lpm) |
| 번-아이포레스트 `iforest` | `iforest-01` | 챔버 압력, 순환수 압력(kPa), 퀜처수·CW 유량(lpm), LNG 유량 |
| 번-헤스티아 `hestia` | `hestia-01` | 챔버 압력, BCW 수량(L), 드레인 횟수, LNG 유량 |
| 드라이-DP `dry_dp` | `dry_dp-01` ~ `dry_dp-02` | IN.P/EX.P(torr), IN.T/OU.T/Heater(℃), OUT.Gas(ppm) |
| 드라이 `dry` | `dry-01` ~ `dry-02` | IN.P/EX.P(torr), IN.T/OU.T(℃) |

위치(가짜)와 정상 범위·경고·알람 기준은 전부 [simulator/spec.py](simulator/spec.py) 한 파일에 있다.

## 고장 주입 (경보 확인용)

브라우저 주소창에 넣거나 `curl`로 호출한다.

```bash
curl "http://localhost:8000/testalert?equipment=burnwet-01&kind=pressure"  # 시연용: 즉시 테스트 알림 발송(해당 알림 1분 뒤 자동 해제)
curl "http://localhost:8000/fault?equipment=burnwet-01&type=pressure"     # 압력 상승 → 경고 → 알람
curl "http://localhost:8000/fault?equipment=burnwet-02&type=temperature"  # 온도 상승 (burnwet, dry_dp, dry)
curl "http://localhost:8000/fault?equipment=iforest-01&type=lowflow"      # 순환수 압력 저하 (iforest)
curl "http://localhost:8000/fault?equipment=burnwet-03&type=stop"         # 정지: LNG 유량 0 (burnwet, iforest, hestia)
curl "http://localhost:8000/fault?equipment=burnwet-02&type=comm"         # 통신 끊김: 이 설비 데이터가 아예 안 들어옴 → 30초 뒤 "연락 끊김"
curl "http://localhost:8000/reset?equipment=burnwet-01"                   # 원래대로
curl "http://localhost:8000/maintain?equipment=burnwet-01"                # 정비 완료 처리(정비일 갱신)
```

압력·온도·유량 고장은 값이 5초마다 조금씩 밀려나서, 잠시 뒤 경고(warning)가 먼저 뜨고 이어서 알람(critical)이 뜬다.

### 시연용 즉시 알림 (`/testalert`)

발표 중 알람을 기다리지 않도록, `/testalert`는 Alertmanager로 알림을 **바로** 보낸다(Prometheus의 경보 대기 시간 없이, 약 10초 뒤 Discord 도착 — group_wait). 실제 값은 바꾸지 않으며 알림은 약 1분 뒤 자동 해제된다. `kind`는 압력/온도/유량/정지/연락 끊김 중 하나. 설비를 "지금 장애가 났다고 가정"하고 알림이 어떻게 오는지 보여줄 때 쓴다.

### 휴대폰 조작 페이지 (`/control`)

위 주소들을 외우지 않아도 되게, 설비마다 버튼이 있는 페이지. 홈랩에서는 대시보드와 같은 주소 뒤에 `/control`을 붙여 들어간다(같은 로그인).

- 보라 버튼: 시연 알림 바로 보내기 (`/testalert`)
- 주황 버튼: 고장 흉내 시작 (`/fault`)
- 초록 버튼: 원래대로 (`/reset`)

시뮬레이터와 같은 이미지로 `control.py`를 따로 띄우고, 버튼을 누르면 시뮬레이터로 그대로 전달한다. 설비 종류별 버튼은 spec.py에서 자동으로 정해진다.

## 경보 종류

| 경보 | 언제 |
|---|---|
| 센서별 경고/알람 | 값이 spec.py의 경고·알람 기준을 넘음 (예: `burnwet_inlet_pressure_torr_alarm`) |
| 정지 | LNG 유량이 0 |
| `EquipmentCommLost` 연락 끊김 | 설비 대장(`equipment_info`)에는 있는데 30초 넘게 데이터가 안 들어옴 — **알람이 못 오는 상태 자체를 감지** |
| `DataCollectionDown` 수집 끊김 | 수집 대상(simulator) 전체가 응답 없음 |
| `MaintenanceOverdue` 정비 주기 초과 | 마지막 정비 후 90일 초과 (데모용으로 `burnwet-01`은 처음부터 초과) |

모든 설비 경보 문구 앞에는 위치(층·베이·챔버, 가짜)가 붙는다. 예: `2층 10베이 A챔버 번(BURNWET) burnwet-01 인렛 압력 알람`.

## 대시보드 맨 위

- 가동 중 설비 수 / 연락 끊김 설비 수 / 발생 중 경보 수·목록(위치 포함)
- 설비 상태 타일: 설비마다 가동(초록) · 정지(빨강) · 연락 끊김(보라)과 위치
- 가동률: 설비별 최근 1시간·24시간 동안 가동 상태였던 비율(%)

## 메트릭

`equipment_<센서>{equipment="burnwet-01", type="burnwet"}` 형태. 예: `equipment_inlet_pressure_torr`, `equipment_lng_flow_lpm`.
그 밖에 `equipment_running`(1=가동, 0=정지), `equipment_last_maintenance_timestamp_seconds`(마지막 정비 시각),
`equipment_info{equipment, type, location}`(설비 대장. 통신이 끊겨도 계속 나옴 → 연락 끊김 판단 기준).

## 값·기준 바꾸기

1. [simulator/spec.py](simulator/spec.py)만 고친다.
2. `python3 scripts/generate.py` 실행 → [prometheus/rules.yml](prometheus/rules.yml)(경보 규칙)과 [grafana/dashboards/equipment.json](grafana/dashboards/equipment.json)(대시보드)이 자동 생성된다.
3. `docker compose up -d --build`로 다시 띄운다.

rules.yml·대시보드 JSON은 생성물이라 직접 고치지 않는다.

## 구조

```
simulator/            가짜 설비 (Python). spec.py = 설비·센서·기준의 단일 원천, control.py = 휴대폰 조작 페이지, discord_relay.py = 디스코드 글 → 봇 깨우기(홈랩 전용)
scripts/generate.py   spec.py → 경보 규칙 + 대시보드 생성
prometheus/           수집 설정(prometheus.yml), 경보 규칙(rules.yml)
alertmanager/         경보 전달 설정 (Discord), secret/ = 웹훅 주소(git 제외)
grafana/              데이터소스·대시보드 자동 설정
k8s/                  Kubernetes 매니페스트 (ArgoCD 배포용)
kustomization.yaml    k8s 빌드 진입점
```

로컬(`docker compose`)과 클러스터(`k8s/`)가 `prometheus/`·`grafana/`·`alertmanager/` 설정을 공유한다.
