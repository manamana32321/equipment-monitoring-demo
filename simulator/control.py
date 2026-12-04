"""모바일 시연 조작 페이지.

발표 중 휴대폰으로 고장 주입 / 원래대로 / 즉시 테스트 알림을 누르기 위한 작은 웹 앱.
시뮬레이터와 같은 이미지에서 `python control.py`로 실행되며, 버튼은 시뮬레이터 API로 그대로 전달(프록시)한다.
모든 경로는 /control 아래 (기존 대시보드 주소에 경로로 붙이기 위함).
"""
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

from spec import SPEC

SIMULATOR_URL = os.environ.get("SIMULATOR_URL", "http://simulator:8000").rstrip("/")
PORT = int(os.environ.get("PORT", "8080"))
PREFIX = "/control"

KIND_LABEL = {"pressure": "압력 이상", "temperature": "온도 이상", "lowflow": "유량 저하",
              "stop": "정지", "comm": "연락 끊김"}


def kinds_for(tdef):
    """설비 종류별로 쓸 수 있는 고장 종류 (spec.py에서 계산)."""
    sensors = tdef["sensors"].values()
    kinds = [k for k in ("pressure", "temperature", "lowflow") if any(s.get("fault") == k for s in sensors)]
    if any(s.get("stop") for s in sensors):
        kinds.append("stop")
    kinds.append("comm")
    return kinds


TYPES = {
    tkey: {"label": tdef["label"], "kinds": kinds_for(tdef)}
    for tkey, tdef in SPEC.items()
}

# 시뮬레이터로 넘길 수 있는 동작과 허용 파라미터
ACTIONS = {
    "status": ("/", ()),
    "fault": ("/fault", ("equipment", "type")),
    "reset": ("/reset", ("equipment",)),
    "testalert": ("/testalert", ("equipment", "kind")),
}

PAGE = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>설비 시연 조작</title>
<style>
:root{color-scheme:light dark;--bg:#f4f5f7;--card:#fff;--fg:#1d2330;--mute:#6b7280;--line:#e3e6eb;
--warn:#c2410c;--ok:#15803d;--alert:#7c3aed}
@media(prefers-color-scheme:dark){:root{--bg:#111318;--card:#1b1f27;--fg:#e8eaee;--mute:#9aa3b2;--line:#2b313c}}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;
background:var(--bg);color:var(--fg);font-size:16px}
header{position:sticky;top:0;background:var(--bg);padding:14px 16px 10px;border-bottom:1px solid var(--line);z-index:1}
h1{font-size:19px;margin:0}header p{margin:4px 0 0;color:var(--mute);font-size:13px}
main{padding:12px 12px 90px;max-width:640px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;margin-bottom:10px}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.name{font-weight:700}.loc{color:var(--mute);font-size:13px}
.state{font-size:13px;font-weight:600;color:var(--ok);white-space:nowrap}.state.bad{color:var(--warn)}
.row{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.lbl{width:100%;font-size:12px;color:var(--mute);margin-top:4px}
button{font:inherit;font-size:14px;border-radius:8px;border:1px solid var(--line);background:transparent;color:var(--fg);
padding:9px 12px;min-height:40px;cursor:pointer}
button.alert{border-color:var(--alert);color:var(--alert)}button.fault{border-color:var(--warn);color:var(--warn)}
button.reset{border-color:var(--ok);color:var(--ok)}button:disabled{opacity:.5}
#toast{position:fixed;left:12px;right:12px;bottom:14px;max-width:616px;margin:0 auto;background:#1d2330;color:#fff;
border-radius:10px;padding:12px 14px;font-size:14px;opacity:0;transition:opacity .2s;pointer-events:none}
#toast.show{opacity:1}
</style></head><body>
<header><h1>설비 시연 조작</h1>
<p>보라 = 디스코드로 바로 가는 시연 알림(1분 뒤 자동 해제) · 주황 = 실제 고장 흉내(값이 서서히 나빠짐) · 초록 = 원래대로</p></header>
<main id="list">불러오는 중…</main>
<div id="toast" role="status" aria-live="polite"></div>
<script>
const TYPES = __TYPES__, KIND = __KIND__;
const api = (a, q={}) => fetch("__PREFIX__/api/" + a + "?" + new URLSearchParams(q)).then(r => r.json().then(j => [r.ok, j]));
const toast = (msg) => { const t = document.getElementById("toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 3500); };
function btn(text, cls, fn){ const b = document.createElement("button"); b.textContent = text; b.className = cls;
  b.onclick = async () => { b.disabled = true; try { await fn(); } finally { b.disabled = false; } }; return b; }
async function act(a, q, okMsg){
  try { const [ok, j] = await api(a, q); toast(ok ? okMsg : ("실패: " + (j.error || j.note || "알 수 없음"))); }
  catch(e){ toast("연결 실패"); }
  load();
}
function render(eq){
  const list = document.getElementById("list"); list.innerHTML = "";
  for (const [id, u] of Object.entries(eq)) {
    const t = TYPES[u.type] || {label: u.type, kinds: []};
    const c = document.createElement("div"); c.className = "card";
    const bad = !!u.fault;
    c.innerHTML = `<div class="top"><div><div class="name">${t.label} ${id}</div><div class="loc">${u.location}</div></div>
      <div class="state ${bad ? "bad" : ""}">${bad ? "고장 중: " + (KIND[u.fault] || u.fault) : "정상"}</div></div>`;
    const r1 = document.createElement("div"); r1.className = "row";
    r1.innerHTML = '<div class="lbl">시연 알림 바로 보내기</div>';
    for (const k of t.kinds) r1.append(btn(KIND[k], "alert", () => act("testalert", {equipment: id, kind: k}, `${id} ${KIND[k]} 알림 보냄 (10초쯤 뒤 디스코드)`)));
    const r2 = document.createElement("div"); r2.className = "row";
    r2.innerHTML = '<div class="lbl">고장 흉내 / 되돌리기</div>';
    for (const k of t.kinds) r2.append(btn(KIND[k], "fault", () => act("fault", {equipment: id, type: k}, `${id} ${KIND[k]} 시작`)));
    r2.append(btn("원래대로", "reset", () => act("reset", {equipment: id}, `${id} 원래대로`)));
    c.append(r1, r2); list.append(c);
  }
}
async function load(){
  try { const [ok, j] = await api("status"); if (ok) render(j.equipment); else toast("시뮬레이터 응답 없음"); }
  catch(e){ toast("연결 실패"); }
}
load(); setInterval(load, 10000);
</script></body></html>"""


def render_page():
    return (PAGE.replace("__TYPES__", json.dumps(TYPES, ensure_ascii=False))
                .replace("__KIND__", json.dumps(KIND_LABEL, ensure_ascii=False))
                .replace("__PREFIX__", PREFIX))


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/healthz":
            return self.send(200, {"ok": True})
        if url.path in (PREFIX, PREFIX + "/"):
            return self.send(200, render_page(), "text/html; charset=utf-8")
        if url.path.startswith(PREFIX + "/api/"):
            action = url.path[len(PREFIX + "/api/"):]
            if action not in ACTIONS:
                return self.send(404, {"error": "unknown action"})
            path, allowed = ACTIONS[action]
            query = {k: v[0] for k, v in parse_qs(url.query).items() if k in allowed}
            target = SIMULATOR_URL + path + ("?" + urlencode(query) if query else "")
            try:
                with urllib.request.urlopen(target, timeout=5) as r:
                    return self.send(r.status, r.read())
            except urllib.error.HTTPError as e:
                return self.send(e.code, e.read())
            except Exception as e:  # simulator unreachable
                return self.send(502, {"error": f"simulator unreachable: {e}"})
        return self.send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
