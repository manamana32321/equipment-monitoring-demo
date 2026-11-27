#!/usr/bin/env python3
# 스펙(simulator/spec.py) -> prometheus/rules.yml + grafana 대시보드 생성.
# 값/임계 바꾸려면 spec.py만 고치고 이 스크립트 재실행.
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "simulator"))
from spec import SPEC  # noqa: E402

GRAFANA_UNIT = {"celsius": "celsius"}


def rules():
    out = ["groups:", "  - name: equipment", "    rules:"]

    def rule(name, expr, sev, dur, summary, desc):
        out.extend([
            f"      - alert: {name}",
            f"        expr: {expr}",
            f"        for: {dur}",
            "        labels:",
            f"          severity: {sev}",
            "        annotations:",
            f'          summary: "{summary}"',
            f'          description: "{desc}"',
            "",
        ])

    for tkey, tdef in SPEC.items():
        lbl = tdef["label"]
        for skey, s in tdef["sensors"].items():
            m = f'equipment_{skey}{{type="{tkey}"}}'
            disp = s["disp"]
            unit = s["unit"]
            if s.get("stop"):
                rule(f"{tkey}_{skey}_stopped", f"{m} == 0", "critical", "15s",
                     f"{lbl} {{{{ $labels.equipment }}}} 정지",
                     f"{disp}가 0입니다. 설비가 꺼졌습니다. 즉시 현장 확인이 필요합니다.")
            if "alarm" in s:
                rule(f"{tkey}_{skey}_warn", f"{m} >= {s['warn']} and {m} < {s['alarm']}", "warning", "20s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 경고",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (경고 {s['warn']}, 알람 {s['alarm']}).")
                rule(f"{tkey}_{skey}_alarm", f"{m} >= {s['alarm']}", "critical", "10s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 알람",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (알람 기준 {s['alarm']}). 조치 필요.")
            elif "warn" in s:
                rule(f"{tkey}_{skey}_warn", f"{m} >= {s['warn']}", "warning", "20s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 경고",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (경고 {s['warn']}).")
            if "alarm_low" in s:
                rule(f"{tkey}_{skey}_warnlow", f"{m} <= {s['warn_low']} and {m} > {s['alarm_low']}", "warning", "20s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 저하 경고",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (경고 {s['warn_low']}, 알람 {s['alarm_low']} 이하).")
                rule(f"{tkey}_{skey}_alarmlow", f"{m} <= {s['alarm_low']}", "critical", "10s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 저하 알람",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (알람 기준 {s['alarm_low']} 이하). 조치 필요.")
            elif "warn_low" in s:
                rule(f"{tkey}_{skey}_warnlow", f"{m} <= {s['warn_low']}", "warning", "20s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 저하 경고",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (경고 {s['warn_low']} 이하).")
            if "warn_high" in s:
                rule(f"{tkey}_{skey}_warnhigh", f"{m} >= {s['warn_high']}", "warning", "20s",
                     f"{lbl} {{{{ $labels.equipment }}}} {disp} 상승 경고",
                     f"현재 {disp} {{{{ $value | printf \\\"%.1f\\\" }}}} {unit} (경고 {s['warn_high']} 이상).")

    out.extend([
        "      - alert: MaintenanceOverdue",
        "        expr: (time() - equipment_last_maintenance_timestamp_seconds) / 86400 > 90",
        "        for: 1m",
        "        labels:",
        "          severity: info",
        "        annotations:",
        '          summary: "{{ $labels.equipment }} 정비 주기 초과"',
        '          description: "마지막 정비 후 {{ $value | printf \\"%.0f\\" }}일 경과 (기준 90일)."',
        "",
        "      - alert: DataCollectionDown",
        '        expr: up{job="equipment"} == 0',
        "        for: 30s",
        "        labels:",
        "          severity: critical",
        "        annotations:",
        '          summary: "설비 데이터 수집 끊김"',
        '          description: "{{ $labels.instance }} 에서 데이터를 받지 못하고 있습니다."',
        "",
    ])
    return "\n".join(out)


def dashboard():
    panels = []
    pid = [0]

    def nid():
        pid[0] += 1
        return pid[0]

    panels.append({"id": nid(), "type": "stat", "title": "가동 중 설비",
                   "gridPos": {"x": 0, "y": 0, "w": 8, "h": 5},
                   "datasource": {"type": "prometheus", "uid": "prometheus"},
                   "targets": [{"refId": "A", "expr": "sum(equipment_running)", "instant": True}],
                   "fieldConfig": {"defaults": {"decimals": 0, "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]}}},
                   "options": {"colorMode": "background", "reduceOptions": {"calcs": ["lastNotNull"]}}})
    panels.append({"id": nid(), "type": "stat", "title": "발생 중 경보",
                   "gridPos": {"x": 8, "y": 0, "w": 8, "h": 5},
                   "datasource": {"type": "prometheus", "uid": "prometheus"},
                   "targets": [{"refId": "A", "expr": 'count(ALERTS{alertstate="firing"}) or vector(0)', "instant": True}],
                   "fieldConfig": {"defaults": {"decimals": 0, "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "orange", "value": 1}]}}},
                   "options": {"colorMode": "background", "reduceOptions": {"calcs": ["lastNotNull"]}}})
    panels.append({"id": nid(), "type": "table", "title": "발생 중 경보 목록",
                   "gridPos": {"x": 16, "y": 0, "w": 8, "h": 5},
                   "datasource": {"type": "prometheus", "uid": "prometheus"},
                   "targets": [{"refId": "A", "expr": 'ALERTS{alertstate="firing"}', "format": "table", "instant": True}],
                   "transformations": [{"id": "organize", "options": {
                       "excludeByName": {"Time": True, "Value": True, "__name__": True, "alertstate": True, "instance": True, "job": True},
                       "renameByName": {"alertname": "경보", "equipment": "설비", "type": "타입", "severity": "등급"}}}]})

    y = 5
    for tkey, tdef in SPEC.items():
        panels.append({"id": nid(), "type": "row", "title": tdef["label"],
                       "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}})
        y += 1
        i = 0
        for skey, s in tdef["sensors"].items():
            x = 0 if i % 2 == 0 else 12
            thr = []
            if "alarm" in s:
                thr = [("red", s["alarm"]), ("orange", s["warn"])]
            elif "warn" in s:
                thr = [("orange", s["warn"])]
            fc = {"defaults": {"unit": GRAFANA_UNIT.get(s["unit"], "none"), "decimals": 1}}
            if thr:
                fc["defaults"]["custom"] = {"thresholdsStyle": {"mode": "line"}}
                steps = [{"color": "transparent", "value": None}] + [{"color": c, "value": v} for c, v in sorted(thr, key=lambda z: z[1])]
                fc["defaults"]["thresholds"] = {"mode": "absolute", "steps": steps}
            panels.append({"id": nid(), "type": "timeseries",
                           "title": f'{s["disp"]} ({s["unit"]})',
                           "gridPos": {"x": x, "y": y, "w": 12, "h": 8},
                           "datasource": {"type": "prometheus", "uid": "prometheus"},
                           "targets": [{"refId": "A", "expr": f'equipment_{skey}{{type="{tkey}"}}', "legendFormat": "{{equipment}}"}],
                           "fieldConfig": fc})
            if i % 2 == 1:
                y += 8
            i += 1
        if i % 2 == 1:
            y += 8

    return {"uid": "equipment-overview", "title": "설비 현황판", "timezone": "browser",
            "refresh": "5s", "time": {"from": "now-15m", "to": "now"}, "schemaVersion": 41, "panels": panels}


if __name__ == "__main__":
    with open(os.path.join(ROOT, "prometheus", "rules.yml"), "w") as f:
        f.write(rules())
    with open(os.path.join(ROOT, "grafana", "dashboards", "equipment.json"), "w") as f:
        json.dump(dashboard(), f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("generated prometheus/rules.yml + grafana/dashboards/equipment.json")
