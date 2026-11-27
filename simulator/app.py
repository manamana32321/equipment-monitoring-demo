import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

DAY = 86400
TICK_SECONDS = 5
EQUIPMENT = [f"burnwet-{i:02d}" for i in range(1, 6)]
FAULT_TYPES = ("pressure", "temperature", "stop")

BASE = {
    "inlet_pressure": (757.0, 2.5),
    "chamber_pressure": (753.5, 1.5),
    "wettank_temp": (35.0, 8.0),
    "exhaust_temp": (22.0, 4.0),
    "lng_flow": (120.0, 2.0),
}

inlet_pressure = Gauge("equipment_inlet_pressure_torr", "Inlet pressure (torr)", ["equipment"])
chamber_pressure = Gauge("equipment_chamber_pressure_torr", "Chamber pressure (torr)", ["equipment"])
wettank_temp = Gauge("equipment_wettank_temp_celsius", "Wet tank temperature (C)", ["equipment"])
exhaust_temp = Gauge("equipment_exhaust_temp_celsius", "Exhaust temperature (C)", ["equipment"])
lng_flow = Gauge("equipment_lng_flow_m3h", "LNG flow (m3/h)", ["equipment"])
running = Gauge("equipment_running", "1 = running, 0 = stopped", ["equipment"])
last_maintenance = Gauge(
    "equipment_last_maintenance_timestamp_seconds", "Unix time of last maintenance", ["equipment"]
)

lock = threading.Lock()
state = {
    e: {"fault": None, "drift": 0.0, "last_maintenance": time.time() - random.randint(5, 40) * DAY}
    for e in EQUIPMENT
}
state["burnwet-04"]["last_maintenance"] = time.time() - 100 * DAY


def noisy(key):
    mean, sd = BASE[key]
    return random.gauss(mean, sd)


def tick():
    with lock:
        for e, s in state.items():
            fault = s["fault"]
            if fault in ("pressure", "temperature"):
                s["drift"] += 3.0

            if fault == "stop":
                running.labels(e).set(0)
                lng_flow.labels(e).set(0)
                inlet_pressure.labels(e).set(noisy("inlet_pressure"))
                chamber_pressure.labels(e).set(noisy("chamber_pressure"))
                wettank_temp.labels(e).set(noisy("wettank_temp"))
                exhaust_temp.labels(e).set(noisy("exhaust_temp"))
            else:
                running.labels(e).set(1)
                inlet_pressure.labels(e).set(noisy("inlet_pressure") + (s["drift"] if fault == "pressure" else 0))
                chamber_pressure.labels(e).set(noisy("chamber_pressure"))
                wettank_temp.labels(e).set(noisy("wettank_temp") + (s["drift"] if fault == "temperature" else 0))
                exhaust_temp.labels(e).set(noisy("exhaust_temp"))
                lng_flow.labels(e).set(noisy("lng_flow"))

            last_maintenance.labels(e).set(s["last_maintenance"])


def loop():
    while True:
        tick()
        time.sleep(TICK_SECONDS)


def snapshot():
    with lock:
        return {
            e: {
                "fault": s["fault"],
                "days_since_maintenance": round((time.time() - s["last_maintenance"]) / DAY, 1),
            }
            for e, s in state.items()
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
            return self.send(200, {
                "equipment": snapshot(),
                "usage": {
                    "fault": "/fault?equipment=burnwet-01&type=pressure|temperature|stop",
                    "reset": "/reset?equipment=burnwet-01",
                    "maintain": "/maintain?equipment=burnwet-04",
                },
            })

        if url.path in ("/fault", "/reset", "/maintain"):
            if equipment not in state:
                return self.send(400, {"error": f"equipment must be one of {EQUIPMENT}"})
            with lock:
                s = state[equipment]
                if url.path == "/fault":
                    fault_type = query.get("type")
                    if fault_type not in FAULT_TYPES:
                        return self.send(400, {"error": f"type must be one of {FAULT_TYPES}"})
                    s["fault"], s["drift"] = fault_type, 0.0
                else:
                    s["fault"], s["drift"] = None, 0.0
                    if url.path == "/maintain":
                        s["last_maintenance"] = time.time()
            tick()
            return self.send(200, snapshot()[equipment])

        return self.send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    tick()
    threading.Thread(target=loop, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
