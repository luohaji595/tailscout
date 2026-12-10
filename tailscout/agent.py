"""Analyst layer (v3) — judgement on top of the deterministic engine.

Three tiers, in priority order, all producing the same note shape
({name, key, text, citations}) so the brief and dashboard render any
of them identically:

  1. EXTERNAL notes — if the runtime dir contains `analyst_notes.json`
     (written by any external analyst process, e.g. a scheduled LLM
     research run), those notes are used verbatim. The engine is
     deliberately model-agnostic: analysis is an injectable input.
  2. LLM tool-calling — when LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
     are configured (OpenAI-compatible endpoint), an LLM reviews the
     engine's shortlist through the tool registry below
     (get_pool_metrics / get_token_info / get_holders /
     get_solana_checks) and writes cited verdicts. Any failure —
     network, auth, malformed output — degrades to tier 3, never
     blocks the pipeline.
  3. DETERMINISTIC template — no LLM configured (or --no-llm): notes
     are generated from the engine's own numbers by template and are
     LABELLED as such everywhere they appear. No fake "AI said" text.

`--no-llm` forces tier 3 (external notes still win — they are an
explicit human/agent decision, not an accident of configuration).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import checks as checks_mod
from . import solana
from .envload import load_dotenv

MAX_TOOL_ROUNDS = 6
LLM_TIMEOUT = 60

MODE_EXTERNAL = "external analyst notes (analyst_notes.json)"
MODE_LLM = "LLM tool-calling analysis"
MODE_TEMPLATE = "deterministic template (no LLM configured)"


# -- tool registry ---------------------------------------------------------
# Each tool is a plain local function over the scan context. The same
# registry backs the LLM's function-calling AND is unit-testable
# without any model.

class ToolContext:
    """Everything the tools may look at: this scan's candidates, the
    CoinGecko client, and a cache for on-chain checks."""

    def __init__(self, ranked: list, client=None):
        self.by_key = {c.key: c for c in ranked}
        self.by_token = {c.token_address: c for c in ranked if c.token_address}
        self.client = client
        self._mint_cache: dict[str, dict] = {}

    def mint_checks(self, token_address: str) -> dict:
        if token_address not in self._mint_cache:
            self._mint_cache[token_address] = solana.get_mint_checks(token_address)
        return self._mint_cache[token_address]


def _tool_get_pool_metrics(ctx: ToolContext, key: str) -> dict:
    c = ctx.by_key.get(key)
    if c is None:
        return {"error": f"unknown candidate key {key}"}
    return {
        "name": c.name, "score": c.score, "raw_score": c.raw_score,
        "breakdown": c.breakdown,
        "flags": [code for code, _ in c.flags],
        "price_usd": c.price_usd, "change_h1": c.change_h1,
        "change_h24": c.change_h24, "volume_h24": c.volume_h24,
        "liquidity_usd": c.liquidity_usd,
        "vol_liq_ratio": c.vol_liq_ratio,
        "age_hours": c.age_hours,
        "sell_share_h24": c.sell_share_h24,
        "source": "CoinGecko onchain pools / markets payload, this scan",
    }


def _tool_get_token_info(ctx: ToolContext, token_address: str) -> dict:
    c = ctx.by_token.get(token_address)
    if c is not None and c.checks:
        return {"token_address": token_address,
                "gt_score": c.checks.get("gt_score"),
                "holders_count": c.checks.get("holders_count"),
                "source": "CoinGecko /onchain/networks/solana/tokens/{addr}/info"}
    if ctx.client is None:
        return {"error": "no CoinGecko client in this context"}
    attrs, err = ctx.client.token_info(token_address)
    if attrs is None:
        return {"error": err or "token info unavailable"}
    return {"token_address": token_address,
            "gt_score": attrs.get("gt_score"),
            "name": attrs.get("name"), "symbol": attrs.get("symbol"),
            "source": "CoinGecko /onchain/networks/solana/tokens/{addr}/info"}


def _tool_get_holders(ctx: ToolContext, token_address: str) -> dict:
    c = ctx.by_token.get(token_address)
    if c is not None and c.checks and c.checks.get("top10_share") is not None:
        return {"token_address": token_address,
                "top10_share": c.checks.get("top10_share"),
                "source": "Solana RPC getTokenLargestAccounts"}
    checks = ctx.mint_checks(token_address)
    return {"token_address": token_address,
            "top10_share": checks.get("top10_share"),
            "errors": checks.get("errors"),
            "source": "Solana RPC getTokenLargestAccounts"}


def _tool_get_solana_checks(ctx: ToolContext, token_address: str) -> dict:
    c = ctx.by_token.get(token_address)
    if c is not None and c.checks:
        src = dict(c.checks)
    else:
        src = ctx.mint_checks(token_address)
    return {
        "token_address": token_address,
        "mint_authority_active": src.get("mint_authority_active"),
        "freeze_authority_active": src.get("freeze_authority_active"),
        "top10_share": src.get("top10_share"),
        "token2022": src.get("token2022"),
        "extensions": src.get("extensions"),
        "errors": src.get("errors"),
        "source": "Solana JSON-RPC getAccountInfo (api.mainnet-beta.solana.com)",
    }


TOOLS = {
    "get_pool_metrics": {
        "fn": _tool_get_pool_metrics,
        "description": "Deterministic engine metrics (score, breakdown, flags, market numbers) for one candidate by its key.",
        "parameters": {"type": "object",
                       "properties": {"key": {"type": "string"}},
                       "required": ["key"]},
    },
    "get_token_info": {
        "fn": _tool_get_token_info,
        "description": "CoinGecko token info (GT score, holder count) for a Solana mint address.",
        "parameters": {"type": "object",
                       "properties": {"token_address": {"type": "string"}},
                       "required": ["token_address"]},
    },
    "get_holders": {
        "fn": _tool_get_holders,
        "description": "Top-10 holder concentration (share of supply) for a Solana mint, from Solana RPC.",
        "parameters": {"type": "object",
                       "properties": {"token_address": {"type": "string"}},
                       "required": ["token_address"]},
    },
    "get_solana_checks": {
        "fn": _tool_get_solana_checks,
        "description": "On-chain mint checks: mint/freeze authority, Token-2022 extensions, holder concentration.",
        "parameters": {"type": "object",
                       "properties": {"token_address": {"type": "string"}},
                       "required": ["token_address"]},
    },
}


def call_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    spec = TOOLS.get(name)
    if spec is None:
        return {"error": f"unknown tool {name}"}
    try:
        return spec["fn"](ctx, **(args or {}))
    except TypeError as e:
        return {"error": f"bad tool arguments: {e}"}
    except Exception as e:  # a tool must never crash the analyst layer
        return {"error": f"tool failed: {e}"}


def openai_tool_schemas() -> list[dict]:
    return [{"type": "function",
             "function": {"name": name, "description": spec["description"],
                          "parameters": spec["parameters"]}}
            for name, spec in TOOLS.items()]


# -- LLM transport ----------------------------------------------------------

def llm_config() -> dict | None:
    load_dotenv()
    base = os.environ.get("LLM_BASE_URL", "").rstrip("/")
    key = os.environ.get("LLM_API_KEY", "")
    model = os.environ.get("LLM_MODEL", "")
    if not (base and key and model):
        return None
    return {"base_url": base, "api_key": key, "model": model}


def _chat_completion(cfg: dict, messages: list, tools: list | None):
    """One OpenAI-compatible chat completion round. Isolated so tests
    can monkeypatch the transport."""
    body = {"model": cfg["model"], "messages": messages, "temperature": 0.2}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    req = urllib.request.Request(
        cfg["base_url"] + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json",
                 "authorization": f"Bearer {cfg['api_key']}",
                 "user-agent": "tailscout/0.3 (hackathon research agent)"},
    )
    with urllib.request.urlopen(req, timeout=LLM_TIMEOUT) as resp:
        return json.load(resp)


def run_llm_analysis(ctx: ToolContext, shortlist: list) -> list[dict] | None:
    """Tool-calling loop over the shortlist. Returns notes or None on
    ANY failure (caller degrades to the deterministic template)."""
    cfg = llm_config()
    if cfg is None or not shortlist:
        return None
    summaries = []
    for c in shortlist:
        summaries.append({
            "key": c.key, "name": c.name, "score": c.score,
            "flags": [code for code, _ in c.flags],
            "token_address": c.token_address,
            "pool_address": c.address,
        })
    messages = [
        {"role": "system", "content":
         "You are TailScout's analyst. The deterministic engine has "
         "scored these Solana long-tail candidates. Use the tools to "
         "verify contradictory signals (e.g. high score but active mint "
         "authority; flagged but renounced and dispersed). Then write "
         "one short verdict per candidate. EVERY factual claim must "
         "cite its source inline like [source: Solana RPC "
         "getAccountInfo] or [source: CoinGecko token info gt_score]. "
         "If a tool errors, say the check is unavailable — never guess. "
         "Output plain paragraphs, one per candidate, starting with "
         "the candidate name."},
        {"role": "user", "content":
         "Candidates (JSON): " + json.dumps(summaries)},
    ]
    try:
        for _round in range(MAX_TOOL_ROUNDS):
            resp = _chat_completion(cfg, messages, openai_tool_schemas())
            msg = (resp.get("choices") or [{}])[0].get("message") or {}
            calls = msg.get("tool_calls") or []
            if not calls:
                text = (msg.get("content") or "").strip()
                if not text:
                    return None
                return [{"name": c.name, "key": c.key,
                         "text": _extract_paragraph(text, c.name),
                         "citations": ["LLM tool-calling session; "
                                       "per-claim sources inline"]}
                        for c in shortlist]
            messages.append(msg)
            for call in calls:
                fn = (call.get("function") or {})
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = call_tool(ctx, fn.get("name", ""), args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": json.dumps(result, default=str)[:4000],
                })
        return None  # tool loop did not converge
    except (urllib.error.URLError, TimeoutError, ConnectionError,
            json.JSONDecodeError, KeyError, IndexError, TypeError,
            ValueError):
        return None


def _extract_paragraph(text: str, name: str) -> str:
    """Best-effort: the paragraph mentioning this candidate, else the
    whole text (honest fallback, the note still renders)."""
    for para in text.split("\n\n"):
        if name.split(" / ")[0].split(" (")[0] in para:
            return para.strip()
    return text


# -- deterministic template notes ------------------------------------------

def deterministic_notes(ranked: list, limit: int = 5) -> list[dict]:
    """Template verdicts built ONLY from numbers the engine already
    published, each with explicit data citations. Labelled as template
    output by the caller (mode), never dressed up as model insight."""
    notes = []
    clean = [c for c in ranked if not c.flags]
    flagged = [c for c in ranked if c.flags]
    for c in clean[:3]:
        cites = [f"CoinGecko pool payload: score {c.score}/100 "
                 f"(momentum {c.breakdown.get('momentum')}, volume "
                 f"{c.breakdown.get('volume')}, liquidity "
                 f"{c.breakdown.get('liquidity')}, age "
                 f"{c.breakdown.get('age')})"]
        text = (f"{c.name} is the cleanest profile in this scan at "
                f"{c.score}/100 with no risk flags: "
                + "; ".join(c.reasons[:3]) + ".")
        if c.checks:
            cites.append("Solana RPC getAccountInfo: mint authority "
                         f"{c.checks.get('mint_authority_active')}, freeze "
                         f"authority {c.checks.get('freeze_authority_active')}, "
                         f"top-10 share {c.checks.get('top10_share')}")
            text += (" On-chain: mint authority "
                     f"{'ACTIVE' if c.checks.get('mint_authority_active') else 'renounced/not detected'}, "
                     f"top-10 holder share {c.checks.get('top10_share')}.")
        notes.append({"name": c.name, "key": c.key, "text": text,
                      "citations": cites})
    for c in flagged[: max(0, limit - len(notes))]:
        codes = ", ".join(code for code, _ in c.flags)
        cap_txt = (f"capped at 59 (raw {c.raw_score})"
                   if c.raw_score > 59 else f"scored {c.score}/100")
        text = (f"{c.name} is flagged ({codes}) and {cap_txt}: "
                + ". ".join(reason.rstrip(".")
                            for _, reason in c.flags[:2]) + ".")
        notes.append({"name": c.name, "key": c.key, "text": text,
                      "citations": ["CoinGecko pool payload + scoring "
                                    "thresholds in tailscout/scoring.py; "
                                    "on-chain checks in tailscout/checks.py"]})
    return notes


# -- notes assembly / persistence ------------------------------------------

def external_notes_path(rt: Path) -> Path:
    return rt / "analyst_notes.json"


def agent_notes_path(rt: Path) -> Path:
    return rt / "agent-notes.json"


def _load_external(rt: Path) -> list[dict] | None:
    path = external_notes_path(rt)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    notes = raw.get("notes") if isinstance(raw, dict) else raw
    if not isinstance(notes, list):
        return None
    out = []
    for n in notes:
        if isinstance(n, dict) and n.get("text"):
            out.append({"name": n.get("name", "—"), "key": n.get("key", ""),
                        "text": str(n["text"]),
                        "citations": [str(x) for x in (n.get("citations") or [])]})
    return out or None


def build_notes(ranked: list, rt: Path, client=None,
                use_llm: bool = True) -> dict:
    """Assemble the analyst section for this scan (see module docstring
    for the three tiers)."""
    external = _load_external(rt)
    if external is not None:
        return {"mode": MODE_EXTERNAL,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "notes": external}
    if use_llm and llm_config() is not None:
        ctx = ToolContext(ranked, client)
        shortlist = ranked[:6]
        notes = run_llm_analysis(ctx, shortlist)
        if notes:
            return {"mode": MODE_LLM,
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "notes": notes}
    return {"mode": MODE_TEMPLATE,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "notes": deterministic_notes(ranked)}


def write_notes(rt: Path, payload: dict) -> Path:
    rt.mkdir(parents=True, exist_ok=True)
    path = agent_notes_path(rt)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(path)
    return path


def load_notes(rt: Path) -> dict | None:
    """What the dashboard renders: fresh external notes win; otherwise
    the notes the last scan generated."""
    external = _load_external(rt)
    if external is not None:
        return {"mode": MODE_EXTERNAL, "notes": external,
                "generated_at": None}
    path = agent_notes_path(rt)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("notes"):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return None
