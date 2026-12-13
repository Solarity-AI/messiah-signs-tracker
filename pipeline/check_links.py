# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Test every evidence and passage URL in data/signs/ and write reports/link-report.json.

Usage: python pipeline/check_links.py [--out reports/link-report.json] [--delay 1.0] [--timeout 20] [--strict]
       python pipeline/check_links.py --selftest      (offline: a local test server, no internet)

Each URL is fetched once (HEAD, then GET when HEAD is refused), redirects are followed by hand so every hop is
recorded; a URL whose site refuses Python's client (many sites block it by its TLS fingerprint) gets 1 more GET
with curl, when curl is installed, and its note says so. Requests to 1 host wait --delay seconds between them
(hosts run in parallel, 1 request at a time each).
Results, 1 class per URL:
  ok         2xx at the URL itself
  redirected 2xx after 1 or more redirects (final URL recorded; "suspect" when it lands on the site root)
  dead       404 or 410, or the host does not resolve or refuses the connection, on 2 tries
  blocked    401, 403, 429, 5xx, timeouts or TLS errors: the site answered but not with the page; check by hand
Exit code 0 when the report is written; with --strict, 1 when any URL is dead.
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
G, Y, R, X = "\x1b[32m", "\x1b[33m", "\x1b[31m", "\x1b[0m"
# A generic client name only: no project name or contact address in outgoing requests.
USER_AGENT = "Mozilla/5.0 (compatible; link-checker/1.0)"
MAX_HOPS = 10
DEAD_CODES = {404, 410}
GET_FALLBACK = {400, 403, 405, 406, 429, 501}


def collect_urls(signs_dir: Path) -> dict[str, dict]:
    """Map every evidence and passage URL to its kinds and the places that use it ("CHR-001 evidence[0]")."""
    urls: dict[str, dict] = {}
    for f in sorted(signs_dir.glob("*.json")):
        for group in json.loads(f.read_text(encoding="utf-8")):
            # The canonical record contains the union. Historical member IDs still
            # identify their original evidence on the public sign page.
            aliases = [member for member in group.get("related_signs", []) if member["id"] != group["id"]]
            for rec in (group, *aliases):
                for kind, field in (("passage", "quotes"), ("evidence", "evidence")):
                    for i, item in enumerate(rec.get(field, [])):
                        url = (item.get("url") or "").strip()
                        if not url:
                            continue
                        entry = urls.setdefault(url, {"kinds": set(), "used_by": []})
                        entry["kinds"].add(kind)
                        entry["used_by"].append(f"{rec['id']} {field}[{i}]")
    return urls


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D102 - redirects are followed by hand in fetch()
        return None


def _tls_context() -> ssl.SSLContext:
    """Use certifi's current root list when installed: some Windows root stores hold expired roots."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


_OPENER = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=_tls_context()))


def to_ascii(url: str) -> str:
    """Percent-encode a URL with non-ASCII letters (an IRI) and punycode its host, as a browser does."""
    p = urllib.parse.urlsplit(url)
    host = p.hostname.encode("idna").decode("ascii") if p.hostname else ""
    netloc = host + (f":{p.port}" if p.port else "")
    if p.username:
        netloc = f"{p.username}{':' + p.password if p.password else ''}@{netloc}"
    safe = "/%:@!$&'()*+,;=-._~"
    return urllib.parse.urlunsplit((p.scheme, netloc, urllib.parse.quote(p.path, safe=safe),
                                    urllib.parse.quote(p.query, safe=safe + "?"), ""))


def _request(url: str, method: str, timeout: float) -> tuple[int, str | None, str | None]:
    """1 request, no redirects followed. Returns (status, Location header, Retry-After header)."""
    req = urllib.request.Request(to_ascii(url), method=method, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            if method == "GET":
                resp.read(1024)
            return resp.status, resp.headers.get("Location"), resp.headers.get("Retry-After")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.headers.get("Retry-After")


def _error_class(exc: BaseException) -> tuple[str, str]:
    """(class, message) for a request that got no HTTP status."""
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, socket.gaierror):
        return "dead", f"host not found ({reason})"
    if isinstance(reason, ConnectionRefusedError):
        return "dead", "connection refused"
    if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason):
        return "blocked", "timed out"
    if isinstance(reason, ssl.SSLError):
        return "blocked", f"TLS error ({reason})"
    return "blocked", f"{type(reason).__name__}: {reason}"


class HostGate:
    """At most 1 request at a time per host, with --delay seconds between them."""

    def __init__(self, delay: float):
        self.delay = delay
        self.locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self.last: dict[str, float] = {}
        self.guard = threading.Lock()

    def wait(self, host: str, extra: float = 0.0) -> None:
        with self.guard:
            lock = self.locks[host]
        with lock:
            pause = self.last.get(host, 0) + self.delay + extra - time.monotonic()
            if pause > 0:
                time.sleep(pause)
            self.last[host] = time.monotonic()


def fetch(url: str, gate: HostGate, timeout: float) -> dict:
    """Check 1 URL with Python; when a site refuses Python's client, ask curl once as a 2nd opinion."""
    first = _fetch_urllib(url, gate, timeout)
    if first["class"] != "blocked" or not shutil.which("curl"):
        return first
    second = _fetch_curl(url, gate, timeout)
    if second is None or second["class"] == "blocked":
        return first
    why = f"HTTP {first['status']}" if first["status"] else first.get("note", "error")
    second["note"] = f"checked with curl; Python's client got {why}"
    return second


def _fetch_curl(url: str, gate: HostGate, timeout: float) -> dict | None:
    """1 GET with curl, following redirects. None when curl itself fails to run."""
    target = to_ascii(url)
    gate.wait(urllib.parse.urlsplit(target).netloc.lower())
    cmd = ["curl", "-s", "-o", os.devnull, "-L", "--max-redirs", str(MAX_HOPS), "-m", str(int(timeout)),
           "-A", USER_AGENT, "-H", "Accept: */*", "-w", "%{http_code} %{num_redirects} %{url_effective}", target]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10).stdout.split(" ", 2)
        status, redirects, final = int(out[0]), int(out[1]), out[2].strip()
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None
    if status == 0:
        return None
    hops = [{"status": None, "to": final}] if redirects else []
    cls = ("redirected" if hops else "ok") if 200 <= status < 300 else "dead" if status in DEAD_CODES else "blocked"
    return _result(url, status, final, hops, cls, None)


def _fetch_urllib(url: str, gate: HostGate, timeout: float) -> dict:
    """Follow url by hand, 1 hop at a time. Returns status, final_url, hops, class and note."""
    current, hops, note = url.split("#", 1)[0], [], None
    for attempt in range(2):
        current, hops = url.split("#", 1)[0], []
        try:
            for _ in range(MAX_HOPS + 1):
                host = urllib.parse.urlsplit(current).netloc.lower()
                gate.wait(host)
                status, location, retry_after = _request(current, "HEAD", timeout)
                if status in GET_FALLBACK:
                    gate.wait(host)
                    status, location, retry_after = _request(current, "GET", timeout)
                if 300 <= status < 400 and location:
                    nxt = urllib.parse.urljoin(current, location)
                    hops.append({"status": status, "to": nxt})
                    current = nxt
                    continue
                break
            else:
                return _result(url, None, current, hops, "blocked", f"more than {MAX_HOPS} redirects")
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            cls, note = _error_class(e)
            if attempt == 0:
                time.sleep(min(gate.delay * 2, 5))
                continue
            return _result(url, None, current, hops, cls, note)
        if status in DEAD_CODES or status == 429 or status >= 500:
            if attempt == 0:  # a second try before calling a URL dead or blocked
                wait = _retry_after(retry_after) if status == 429 else gate.delay * 2
                time.sleep(min(wait, 30))
                continue
        break
    if 200 <= status < 300:
        cls = "redirected" if hops else "ok"
    elif status in DEAD_CODES:
        cls = "dead"
    else:
        cls = "blocked"
    return _result(url, status, current, hops, cls, None)


def _retry_after(value: str | None) -> float:
    try:
        return float(value) if value else 5.0
    except ValueError:
        return 5.0


def _result(url: str, status: int | None, final: str, hops: list, cls: str, note: str | None) -> dict:
    out = {"status": status, "class": cls, "dead": cls == "dead"}
    if hops:
        out["final_url"] = final
        out["redirects"] = hops
        src, dst = urllib.parse.urlsplit(url.split("#", 1)[0]), urllib.parse.urlsplit(final)
        if cls == "redirected" and dst.path in ("", "/") and src.path not in ("", "/"):
            out["suspect"] = "redirects to the site's home page; the cited page may be gone"
    if note:
        out["note"] = note
    return out


def run(urls: dict[str, dict], delay: float, timeout: float) -> dict[str, dict]:
    """Check every URL: hosts in parallel, 1 request at a time per host."""
    gate = HostGate(delay)
    by_host: dict[str, list[str]] = defaultdict(list)
    for u in urls:
        by_host[urllib.parse.urlsplit(u).netloc.lower()].append(u)
    results: dict[str, dict] = {}

    def work(host_urls: list[str]) -> None:
        for u in host_urls:
            results[u] = fetch(u, gate, timeout)

    with ThreadPoolExecutor(max_workers=min(16, max(1, len(by_host)))) as pool:
        list(pool.map(work, by_host.values()))
    return results


def build_report(urls: dict[str, dict], results: dict[str, dict]) -> dict:
    entries = []
    for u in sorted(urls):
        entries.append({"url": u, "kinds": sorted(urls[u]["kinds"]), "used_by": urls[u]["used_by"], **results[u]})
    counts = {c: sum(1 for e in entries if e["class"] == c) for c in ("ok", "redirected", "blocked", "dead")}
    return {
        "checked_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total": len(entries),
        "counts": counts,
        "suspect": sum(1 for e in entries if "suspect" in e),
        "classes": {
            "ok": "2xx at the URL itself",
            "redirected": "2xx after redirects; final_url shows where; suspect when it lands on the home page",
            "dead": "404 or 410, or the host is gone or refuses connections, on 2 tries",
            "blocked": "401, 403, 429, 5xx, timeout or TLS error: the site did not serve the page to a script; check by hand",
        },
        "urls": entries,
    }


def write_report(report: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")


def selftest() -> list[str]:
    """Offline check of every class against a local server (no internet)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        routes = {"/ok": (200, None), "/gone": (404, None), "/moved": (301, "/ok"), "/home": (302, "/"),
                  "/": (200, None), "/forbidden": (403, None), "/nohead": (405, None), "/loop": (302, "/loop"),
                  "/%C3%BC": (200, None)}

        def _answer(self, body: bool) -> None:
            path = self.path
            if path == "/nohead" and self.command == "GET":
                code, loc = 200, None
            else:
                code, loc = self.routes.get(path, (404, None))
            self.send_response(code)
            if loc:
                self.send_header("Location", loc)
            self.send_header("Content-Length", "2")
            self.end_headers()
            if body:
                self.wfile.write(b"ok")

        def do_HEAD(self):  # noqa: N802
            self._answer(False)

        def do_GET(self):  # noqa: N802
            self._answer(True)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    with socket.socket() as s:  # a port with nothing listening: connection refused
        s.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{s.getsockname()[1]}/x"
    expect = {f"{base}/ok#frag": "ok", f"{base}/gone": "dead", f"{base}/moved": "redirected",
              f"{base}/home": "redirected", f"{base}/forbidden": "blocked", f"{base}/nohead": "ok",
              f"{base}/loop": "blocked", f"{base}/\u00fc": "ok", closed: "dead"}
    urls = {u: {"kinds": {"evidence"}, "used_by": ["TST-001 evidence[0]"]} for u in expect}
    try:
        report = build_report(urls, run(urls, delay=0.0, timeout=5))
    finally:
        server.shutdown()
    errs = []
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as scratch:
        signs = Path(scratch)
        passage = {"url": base + "/ok"}
        evidence = {"url": base + "/moved"}
        original = {"id": "TST-001", "quotes": [passage]}
        alias = {"id": "TST-002", "evidence": [evidence]}
        group = {**original, "evidence": [evidence], "related_signs": [original, alias]}
        (signs / "TST.json").write_text(json.dumps([group]), encoding="utf-8")
        usages = collect_urls(signs)
        if (usages[base + "/moved"]["used_by"] != ["TST-001 evidence[0]", "TST-002 evidence[0]"]
                or usages[base + "/ok"]["used_by"] != ["TST-001 quotes[0]"]):
            errs.append("selftest: merged-record URLs must list canonical and historical citations once")
    got = {e["url"]: e for e in report["urls"]}
    for u, cls in expect.items():
        if got[u]["class"] != cls:
            errs.append(f"selftest: {u} is {got[u]['class']}, expected {cls}")
    if "suspect" not in got[f"{base}/home"]:
        errs.append("selftest: a redirect to the home page was not marked suspect")
    if got[f"{base}/moved"].get("final_url") != f"{base}/ok":
        errs.append("selftest: the final URL of a redirect was not recorded")
    if set(got) != set(expect) or report["counts"]["dead"] != 2:
        errs.append("selftest: the report does not list every URL once with the right dead count")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "link-report.json")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests to 1 host (default 1)")
    ap.add_argument("--timeout", type=float, default=20.0, help="seconds per request (default 20)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when any URL is dead")
    ap.add_argument("--selftest", action="store_true", help="offline test against a local server, then exit")
    args = ap.parse_args()
    if args.selftest:
        errs = selftest()
        for e in errs:
            print(f"{R}❌ {e}{X}")
        print(f"{R}❌ link check selftest failed{X}" if errs else f"{G}✅ link check selftest passed{X}")
        return 1 if errs else 0
    urls = collect_urls(ROOT / "data" / "signs")
    started = time.monotonic()
    report = build_report(urls, run(urls, args.delay, args.timeout))
    if {e["url"] for e in report["urls"]} != set(urls):
        print(f"{R}❌ the report does not list every URL{X}")
        return 1
    write_report(report, args.out)
    c = report["counts"]
    for e in report["urls"]:
        if e["dead"]:
            print(f"{R}❌ dead {e['status'] or e.get('note')}: {e['url']} ({', '.join(e['used_by'])}){X}")
    print(f"{Y}⚠ {c['blocked']} blocked (check by hand), {report['suspect']} suspect redirects{X}")
    mark = f"{R}❌" if c["dead"] else f"{G}✅"
    print(f"{mark} {report['total']} URLs in {time.monotonic() - started:.0f} s: {c['ok']} ok, "
          f"{c['redirected']} redirected, {c['blocked']} blocked, {c['dead']} dead → {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}{X}")
    return 1 if args.strict and c["dead"] else 0


if __name__ == "__main__":
    sys.exit(main())
