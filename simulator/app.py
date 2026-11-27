import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

from spec import SPEC

DAY = 86400
TICK_SECONDS = 5
FAULT_TYPES = ("pressure", "temperature", "lowflow", "stop")

# 센서별 게이지 (타입 간 같은 센서는 공유, equipment+type 라벨로 구분)
sensor_keys = sorted({k for t in SPEC.values() for k in t["sensors"]})
gauges = {k: Gauge(f"equipment_{k}", k, ["equipment", "type"]) for k in sensor_keys}
running = Gauge("equipment_running", "1 = running, 0 = stopped", ["equipment", "type"])
last_maint = Gauge("equipment_last_maintenance_timestamp_seconds", "Unix time of last maintenance", ["equipment", "type"])

# 유닛 구성
units = {}
for tkey, tdef in SPEC.items():
    for i in range(1, tdef["count"] + 1):
        eid = f"{tkey}-{i:02d}"
        units[eid] = {
            "type": tkey,
            "fault": None,
            "drift": 0.0,
            "last_maintenance": time.time() - random.randint(5, 40) * DAY,
            "counters": {k: random.randint(100, 140) for k, s in tdef["sensors"].items() if s.get("counter")},
        }
# 정비 초과 데모용 1대
first = next(iter(units))
units[first]["last_maintenance"] = time.time() - 100 * DAY

lock = threading.Lock()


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
                "fault": u["fault"],
                "days_since_maintenance": round((time.time() - u["last_maintenance"]) / DAY, 1),
            }
            for eid, u in units.items()
        }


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
                    "fault": f"/fault?equipment={sample}&type=pressure|temperature|lowflow|stop",
                    "reset": f"/reset?equipment={sample}",
                    "maintain": f"/maintain?equipment={sample}",
                },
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
