"""Local HTTP dashboard, live mint inspection API, and Solana Actions v2 server (stdlib only).

Endpoints:
  GET  /                         -> Live/fallback TailScout HTML dashboard
  GET  /index.html               -> Same HTML dashboard
  GET  /api/inspect?mint=<MINT>  -> Live JSON audit (RPC + Token-2022 + GT + Jupiter + RugCheck + Blink)
  GET  /actions.json             -> Solana Actions v2 routing manifest (with CORS headers)
  GET  /api/actions/attest       -> Solana Actions v2 GET metadata (?mint=<MINT>)
  POST /api/actions/attest       -> Unsigned Memo v2 transaction JSON ({"account": "<pubkey>"})
  GET  /health                   -> JSON health check
"""

from __future__ import annotations

import concurrent.futures
import json
import re
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import agent as agent_mod
from . import archive as archive_mod
from . import blinks, checks as checks_mod, dashboard as dashboard_mod
from . import demo as demo_mod, mcp_server, model as model_mod
from . import reportcard, scoring as scoring_mod, solana

_LOCAL_HOST_RE = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$", re.I)

ACTIONS_CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,Accept-Encoding",
    "X-Action-Version": "2.1",
    "X-Blockchain-Ids": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",
}


class _TailScoutHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, RequestHandlerClass, rt: Path):
        self.rt = rt
        self._audit_cache: dict[str, dict] = {}
        super().__init__(server_address, RequestHandlerClass)


def _fallback_demo_dashboard_data(rt: Path) -> dict:
    """Build in-memory demo dashboard data when the runtime archive is empty."""
    now = datetime.now(timezone.utc)
    client = demo_mod.DemoClient()
    trending, _ = client.trending_pools()
    new, _ = client.new_pools()
    markets, _ = client.solana_markets()
    sol, _ = client.sol_price()

    candidates = model_mod.normalize(trending, new, markets)
    ranked = scoring_mod.score_all(candidates)
    if ranked:
        checks_mod.run_checks(
            client, ranked, mint_checks_fn=demo_mod.demo_mint_checks(client.fixture)
        )
        for c in ranked:
            if c.checks:
                scoring_mod.apply_additional_flags(c, checks_mod.chain_flags(c.checks))
        ranked.sort(key=lambda c: c.score, reverse=True)

    scan_id = now.strftime("%Y%m%dT%H%M%SZ")
    sol_usd = (sol or {}).get("usd")
    latest = [
        archive_mod.candidate_record(c, scan_id, now, sol_usd)
        for c in ranked
    ]
    for rec in latest:
        rec["demo"] = True
    ctx = agent_mod.ToolContext(ranked, client, rt=rt if rt.exists() else None)
    det_notes = agent_mod.deterministic_notes(ranked, ctx=ctx)
    notes = {
        "mode": f"{agent_mod.MODE_TEMPLATE} (demo fixture fallback)",
        "generated_at": now.isoformat(),
        "notes": det_notes,
        "trace": ctx.trace,
    }
    return {
        "generated_at": now.isoformat(),
        "latest": latest,
        "snapshots_total": len(latest),
        "rounds": 1 if latest else 0,
        "first_snapshot_at": now.isoformat() if latest else None,
        "first_24h_maturity": None,
        "report": reportcard.build_report_data(rt) if rt.exists() else {"evaluations_total": 0},
        "replay": None,
        "notes": notes,
        "demo_fallback": True,
    }


def _snapshot_for_mint(rt: Path, mint: str) -> dict | None:
    if not rt or not rt.exists():
        return None
    latest = dashboard_mod.latest_scan(archive_mod.load_snapshots(rt))
    for rec in latest:
        if rec.get("token_address") == mint:
            return rec
    return None


def _demo_fixture_inspect(mint: str, base_url: str = "") -> dict:
    """Inspect a mint offline against demo_fixture.json when ?demo=1 is requested."""
    client = demo_mod.DemoClient()
    return mcp_server.inspect_mint(
        mint,
        client=client,
        base_url=base_url,
        mint_checks_fn=demo_mod.demo_mint_checks(client.fixture),
        exit_checks_fn=lambda _m: {"exit_checked": False, "exit_routable": None, "exit_error": "demo mode"},
        rugcheck_fn=lambda _m: {"rugcheck_score": None, "lp_locked_pct": None, "rugcheck_risks": []},
    )


class TailScoutHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return  # keep stdout/stderr clean during CLI & test runs

    def _base_url(self) -> str:
        host_hdr = (self.headers.get("Host") or "").strip()
        if host_hdr and _LOCAL_HOST_RE.match(host_hdr):
            return f"http://{host_hdr}"
        bound_host, bound_port = self.server.server_address[:2]
        safe_host = "127.0.0.1" if bound_host in ("0.0.0.0", "::", "") else bound_host
        return f"http://{safe_host}:{bound_port}"

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for k, v in ACTIONS_CORS_HEADERS.items():
            self.send_header(k, v)
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8")

    def _send_html(self, status: int, html_text: str) -> None:
        self._send_bytes(status, html_text.encode("utf-8"), "text/html; charset=utf-8")

    def do_OPTIONS(self) -> None:
        self._send_bytes(204, b"", "text/plain; charset=utf-8")

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        rt: Path = self.server.rt  # type: ignore[attr-defined]

        if path in ("/", "/index.html"):
            data = dashboard_mod.build_dashboard_data(rt)
            if not data.get("latest"):
                data = _fallback_demo_dashboard_data(rt)
            self._send_html(200, dashboard_mod.render_dashboard(data))
            return

        if path == "/health":
            self._send_json(200, {"status": "ok", "service": "tailscout"})
            return

        if path == "/actions.json":
            self._send_json(200, blinks.build_actions_json())
            return

        if path == "/api/inspect":
            mint = (qs.get("mint") or [""])[0].strip()
            if not mint:
                self._send_json(400, {"error": "missing required query parameter: mint"})
                return
            is_demo = (qs.get("demo") or [""])[0] in ("1", "true", "yes")
            try:
                if is_demo:
                    audit = _demo_fixture_inspect(mint, base_url=self._base_url())
                else:
                    audit = mcp_server.inspect_mint(mint, base_url=self._base_url())
                self._send_json(200, audit)
            except Exception as e:
                self._send_json(500, {"error": str(e), "mint_address": mint})
            return

        if path in ("/api/actions/attest", "/actions/attest"):
            mint = (qs.get("mint") or [""])[0].strip()
            if not mint:
                self._send_json(400, {"error": "missing required query parameter: mint"})
                return
            is_demo = (qs.get("demo") or [""])[0] in ("1", "true", "yes")
            snap = _snapshot_for_mint(rt, mint)
            if is_demo:
                fx_checks = demo_mod.demo_mint_checks()(mint)
                c_flags = [c for c, _ in checks_mod.chain_flags(fx_checks)]
                name = mint
                score = None
                flags = c_flags
                slot = fx_checks.get("slot")
            elif snap is not None:
                name = snap.get("name") or mint
                score = snap.get("score")
                flags = list(snap.get("flags") or [])
                slot = (snap.get("checks") or {}).get("slot")
            else:
                valid_pubkey = False
                try:
                    valid_pubkey = len(blinks.b58decode(mint)) == 32
                except ValueError:
                    valid_pubkey = False
                if valid_pubkey:
                    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                    fut = pool.submit(solana.get_mint_checks, mint, True)
                    try:
                        rpc_checks = fut.result(timeout=3.5)
                    except (concurrent.futures.TimeoutError, Exception):
                        rpc_checks = {"errors": ["solana RPC timed out"], "transport_error": True}
                    finally:
                        pool.shutdown(wait=False)
                else:
                    rpc_checks = {"errors": ["not a 32-byte Solana pubkey"]}
                c_flags = [c for c, _ in checks_mod.chain_flags(rpc_checks)]
                name = mint
                score = None
                flags = c_flags
                slot = rpc_checks.get("slot")
                cache = getattr(self.server, "_audit_cache", None)
                if isinstance(cache, dict):
                    cached_flags = list(c_flags)
                    if not rpc_checks.get("valid_mint") and "UNVERIFIED" not in cached_flags:
                        cached_flags.append("UNVERIFIED")
                    cache[mint] = {"score": None, "flags": cached_flags, "slot": slot}
            action = blinks.build_action_get(
                mint, name, score, flags, slot=slot, base_url=self._base_url()
            )
            self._send_json(200, action)
            return

        self._send_json(404, {"error": f"not found: {path}"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        rt: Path = self.server.rt  # type: ignore[attr-defined]

        if path not in ("/api/actions/attest", "/actions/attest"):
            self._send_json(404, {"error": f"not found: {path}"})
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw_body = self.rfile.read(max(0, min(length, 1024 * 64))) if length > 0 else b"{}"
        try:
            body = json.loads(raw_body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "invalid JSON request body"})
            return
        if not isinstance(body, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return

        raw_mint = (qs.get("mint") or [body.get("mint")])[0]
        if not isinstance(raw_mint, str) or not raw_mint.strip():
            self._send_json(400, {"error": "missing required query parameter: mint"})
            return
        mint = raw_mint.strip()

        raw_account = body.get("account")
        if not isinstance(raw_account, str) or not raw_account.strip():
            self._send_json(400, {"error": "missing required JSON field: account (string)"})
            return
        account = raw_account.strip()
        try:
            if len(blinks.b58decode(account)) != 32:
                self._send_json(400, {"error": "account must be a 32-byte base58 Solana pubkey"})
                return
        except ValueError as e:
            self._send_json(400, {"error": f"invalid account pubkey: {e}"})
            return

        # Never trust client-supplied score, flags, or slot in POST body.
        snap = _snapshot_for_mint(rt, mint)
        if snap is not None:
            score = snap.get("score")
            flags = list(snap.get("flags") or [])
            slot = (snap.get("checks") or {}).get("slot")
        else:
            cache = getattr(self.server, "_audit_cache", {})
            cached = cache.get(mint) if isinstance(cache, dict) else None
            if cached is not None:
                score = cached.get("score")
                flags = list(cached.get("flags") or [])
                slot = cached.get("slot")
            elif (qs.get("live") or [""])[0] in ("1", "true", "yes"):
                try:
                    audit = mcp_server.inspect_mint(mint, base_url=self._base_url())
                    score = audit.get("score")
                    flags = list(audit.get("flag_codes") or [])
                    slot = audit.get("slot")
                except Exception:
                    score = None
                    flags = ["UNVERIFIED"]
                    slot = None
            else:
                score = None
                flags = ["UNVERIFIED"]
                slot = None

        blockhash = solana.get_latest_blockhash()
        if not blockhash:
            self._send_json(502, {"error": "failed to fetch latest blockhash from Solana RPC"})
            return

        memo = blinks.build_memo_text(mint, score, flags, slot=slot)
        try:
            tx_b64 = blinks.build_unsigned_memo_tx(account, memo, blockhash)
        except ValueError as e:
            self._send_json(400, {"error": str(e)})
            return

        self._send_json(
            200,
            {
                "type": "transaction",
                "transaction": tx_b64,
                "message": f"TailScout v5 Memo v2 attestation ready for {mint} ({memo})",
            },
        )


def create_server(host: str = "127.0.0.1", port: int = 8787, rt: Path | str | None = None) -> ThreadingHTTPServer:
    """Create and bind the TailScout HTTP server (supports port=0 for tests)."""
    runtime = archive_mod.runtime_dir(str(rt) if rt is not None else None)
    return _TailScoutHTTPServer((host, int(port)), TailScoutHandler, runtime)


def serve(host: str = "127.0.0.1", port: int = 8787, rt: Path | str | None = None) -> None:
    """Start the TailScout HTTP server and serve until KeyboardInterrupt."""
    srv = create_server(host=host, port=port, rt=rt)
    bound_host, bound_port = srv.server_address[:2]
    print(f"TailScout server listening on http://{bound_host}:{bound_port} (runtime: {srv.rt})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
