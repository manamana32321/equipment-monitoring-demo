# equipment-monitoring-demo

반도체 설비(Scrubber 계열) 모니터링·경보 파이프라인 데모. **모의 데이터만** 사용 — 실제 설비/사내 데이터 없음.

```
simulator(모의 설비 5대) --/metrics--> Prometheus --쿼리--> Grafana(대시보드)
                                          └ rules.yml(경보 규칙) --> firing 표시
```

## 로컬 실행

```bash
docker compose up -d --build
```

| 화면 | 주소 |
|---|---|
| Grafana 대시보드 | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| simulator metrics | http://localhost:8000/metrics |

종료: `docker compose down`

## 고장 주입 (경보 확인용)

```bash
curl "http://localhost:8000/fault?equipment=scrubber-01&type=pressure"   # 압력 경보
curl "http://localhost:8000/fault?equipment=scrubber-02&type=temperature" # 온도 경보
curl "http://localhost:8000/fault?equipment=scrubber-03&type=stop"        # 정지 경보
curl "http://localhost:8000/reset"                                        # 원복
```

## 메트릭

| 메트릭 | 단위 | 경보 |
|---|---|---|
| `equipment_pressure_kpa` | kPa | > 5 |
| `equipment_temperature_celsius` | °C | > 850 |
| `equipment_lng_flow_m3h` | m³/h | - |
| `equipment_cooling_water_flow_lpm` | LPM | - |
| `equipment_running` | 0/1 | 0 지속 |
| `equipment_last_maintenance_timestamp_seconds` | epoch | 90일 초과 |

## 구조

```
simulator/            모의 설비 exporter (Python)
prometheus/           스크랩·경보 규칙 (prometheus.yml, rules.yml)
grafana/              데이터소스·대시보드 프로비저닝
k8s/                  Kubernetes 매니페스트 (ArgoCD 배포용)
kustomization.yaml    k8s 빌드 진입점
```

로컬(`docker compose`)과 클러스터(`k8s/`)가 `prometheus/`·`grafana/` 설정을 공유한다.
