import json
import os
import random
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

from spec import SPEC

DAY = 86400
TICK_SECONDS = 5
FAULT_TYPES = ("pressure", "temperature", "lowflow", "stop", "comm")  # comm = 통신 끊김(데이터 안 보냄)
# 시연용: Alertmanager로 즉시 테스트 알림을 쏜다 (Prometheus의 for 대기 없이 바로 디스코드로).
ALERTMANAGER_URL = os.environ.get("ALERTMANAGER_URL", "http://alertmanager:9093")
KIND_LABEL = {"pressure": "압력 이상", "temperature": "온도 이상", "lowflow": "유량 저하",
              "stop": "정지", "comm": "연락 끊김"}

# 센서별 게이지 (타입 간 같은 센서는 공유, equipment+type 라벨로 구분)
sensor_keys = sorted({k for t in SPEC.values() for k in t["sensors"]})
gauges = {k: Gauge(f"equipment_{k}", k, ["equipment", "type"]) for k in sensor_keys}
running = Gauge("equipment_running", "1 = running, 0 = stopped", ["equipment", "type"])
last_maint = Gauge("equipment_last_maintenance_timestamp_seconds", "Unix time of last maintenance", ["equipment", "type"])
# 설비 대장(자산 목록): 통신이 끊겨도 계속 노출 -> "목록엔 있는데 데이터가 없다" = 연락 끊김 감지 기준
info = Gauge("equipment_info", "Registered equipment (asset list)", ["equipment", "type", "location"])

# 유닛 구성
units = {}
for tkey, tdef in SPEC.items():
    for i in range(1, tdef["count"] + 1):
        eid = f"{tkey}-{i:02d}"
        units[eid] = {
            "type": tkey,
            "location": tdef["locations"][i - 1],
            "fault": None,
            "drift": 0.0,
            "last_maintenance": time.time() - random.randint(5, 40) * DAY,
            "counters": {k: random.randint(100, 140) for k, s in tdef["sensors"].items() if s.get("counter")},
        }
# 정비 초과 데모용 1대
first = next(iter(units))
units[first]["last_maintenance"] = time.time() - 100 * DAY

lock = threading.Lock()

for eid, u in units.items():
    info.labels(eid, u["type"], u["location"]).set(1)


def drop_series(eid, tkey):
    """통신 끊김: 이 설비의 측정값을 내보내지 않음 (Prometheus에서 사라짐)."""
    for g in list(gauges.values()) + [running, last_maint]:
        try:
            g.remove(eid, tkey)
        except KeyError:
            pass


def gen(sdef, fault_active, drift):
    if sdef.get("counter"):
        return None
    lo, hi = sdef["normal"]
    mean, sd = (lo + hi) / 2, max((hi - lo) / 6, 0.01)
    v = random.gauss(mean, sd)
    if fault_active:
        low_side = "warn_low" in sdef or "alarm_low" in sdef
        v += -drift if low_side else drift
    return v


def tick():
    with lock:
        for eid, u in units.items():
            tkey = u["type"]
            sensors = SPEC[tkey]["sensors"]
            fault = u["fault"]
            if fault == "comm":
                drop_series(eid, tkey)
                continue
            if fault in ("pressure", "temperature", "lowflow"):
                u["drift"] += 3.0
            stopped = fault == "stop"
            running.labels(eid, tkey).set(0 if stopped else 1)

            for skey, sdef in sensors.items():
                if sdef.get("stop") and stopped:
                    gauges[skey].labels(eid, tkey).set(0)
                    continue
                if sdef.get("counter"):
                    if not stopped and random.random() < 0.5:
                        u["counters"][skey] += 1
                    gauges[skey].labels(eid, tkey).set(u["counters"][skey])
                    continue
                fault_active = (not stopped) and sdef.get("fault") == fault and fault is not None
                gauges[skey].labels(eid, tkey).set(gen(sdef, fault_active, u["drift"]))

            last_maint.labels(eid, tkey).set(u["last_maintenance"])


def loop():
    while True:
        tick()
        time.sleep(TICK_SECONDS)


def snapshot():
    with lock:
        return {
            eid: {
                "type": u["type"],
                "location": u["location"],
                "fault": u["fault"],
                "days_since_maintenance": round((time.time() - u["last_maintenance"]) / DAY, 1),
            }
            for eid, u in units.items()
        }


def send_test_alert(eid, tkey, location, kind):
    """Alertmanager v2 API로 즉시 알림을 발송. 약 1분 뒤 자동 해제(endsAt)."""
    now = datetime.now(timezone.utc)
    what = KIND_LABEL.get(kind, kind)
    label = SPEC.get(tkey, {}).get("label", tkey)
    payload = [{
        "labels": {
            "alertname": "DemoTestAlert", "equipment": eid, "type": tkey,
            "location": location, "severity": "critical", "demo": "true",
        },
        "annotations": {
            "summary": f"[시연] {location} {label} {eid} {what}",
            "description": f"시연용 테스트 알림입니다. '{eid}'에 {what} 상황을 가정했습니다. (실제 고장 아님)",
        },
        "startsAt": now.isoformat(),
        "endsAt": (now + timedelta(seconds=60)).isoformat(),
    }]
    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"{ALERTMANAGER_URL}/api/v2/alerts", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return (200 <= r.status < 300), f"alertmanager status {r.status}"
    except Exception as e:
        return False, str(e)


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        equipment = query.get("equipment")

        if url.path == "/metrics":
            return self.send(200, generate_latest(), CONTENT_TYPE_LATEST)

        if url.path == "/":
            sample = next(iter(units))
            return self.send(200, {
                "equipment": snapshot(),
                "usage": {
                    "testalert": f"/testalert?equipment={sample}&kind=pressure|temperature|lowflow|stop|comm  (시연용: 즉시 알림 발송)",
                    "fault": f"/fault?equipment={sample}&type=pressure|temperature|lowflow|stop|comm",
                    "reset": f"/reset?equipment={sample}",
                    "maintain": f"/maintain?equipment={sample}",
                },
            })

        if url.path == "/testalert":
            if equipment not in units:
                return self.send(400, {"error": f"equipment must be one of {sorted(units)}"})
            kind = query.get("kind", "pressure")
            u = units[equipment]
            ok, detail = send_test_alert(equipment, u["type"], u["location"], kind)
            return self.send(200 if ok else 502, {
                "sent": ok, "equipment": equipment, "location": u["location"],
                "kind": kind, "detail": detail,
                "note": "디스코드로 즉시 발송됨. 약 1분 뒤 자동 해제됩니다." if ok else "Alertmanager 연결 실패",
            })

        if url.path in ("/fault", "/reset", "/maintain"):
            if equipment not in units:
                return self.send(400, {"error": f"equipment must be one of {sorted(units)}"})
            with lock:
                u = units[equipment]
                if url.path == "/fault":
                    kind = query.get("type")
                    if kind not in FAULT_TYPES:
                        return self.send(400, {"error": f"type must be one of {FAULT_TYPES}"})
                    u["fault"], u["drift"] = kind, 0.0
                else:
                    u["fault"], u["drift"] = None, 0.0
                    if url.path == "/maintain":
                        u["last_maintenance"] = time.time()
            tick()
            return self.send(200, snapshot()[equipment])

        return self.send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    tick()
    threading.Thread(target=loop, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
