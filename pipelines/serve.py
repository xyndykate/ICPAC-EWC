"""Read-only API over the last published products: liveness, readiness, metrics.

Readiness only requires that a good product exists. Staleness is a metric to alert on, not a reason
to drop the pod, so the portal keeps serving last-known-good data during upstream outages.
"""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OUT = Path(os.environ.get("EWS_OUT_DIR", "out"))
FILES = {
    "/v1/risk": ("district_risk.geojson", "application/geo+json"),
    "/v1/bulletin": ("bulletin.json", "application/json"),
    "/v1/stac/item": ("stac/item.json", "application/json"),
}


def _report():
    try:
        return json.loads((OUT / "run_report.json").read_text())
    except (OSError, ValueError):
        return None


def metrics_text():
    rep, lines = _report(), []
    if rep:
        lines += [
            f"ews_data_age_seconds {time.time() - rep['finished_at']:.0f}",
            f"ews_qc_rows {rep['qc_rows']}",
            f"ews_brier_skill_score {rep['verification']['bss']}",
            f"ews_run_duration_seconds {rep['duration_s']}",
        ]
        lines += [f'ews_districts_in_alert{{level="{k}"}} {v}' for k, v in rep["alerts"].items()]
    lines.append(f"ews_last_run_failed {int((OUT / 'last_failure.json').exists())}")
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/plain", extra=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":
            self._send(200, "ok")
        elif path == "/readyz":
            ready = _report() is not None
            self._send(200 if ready else 503, "ready" if ready else "no published product yet")
        elif path == "/metrics":
            self._send(200, metrics_text(), "text/plain; version=0.0.4")
        elif path in FILES:
            name, ctype = FILES[path]
            try:
                body = (OUT / name).read_bytes()
            except OSError:
                return self._send(503, "no published product yet")
            rep = _report() or {}
            age = int(time.time() - rep.get("finished_at", time.time()))
            self._send(200, body, ctype, {"X-Data-Age-Seconds": str(age)})
        else:
            self._send(404, "not found")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"serving {OUT} on :{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
