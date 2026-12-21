#!/usr/bin/env python3
"""Deterministic read-only MCP JSON-RPC collector for the robinhood-trading server.

Why this exists: the agent-mode capture cron boots a fresh agent and walks 7
sequential LLM/MCP steps, which cannot reliably land inside the +/-30 s receipt
window.  This script skips the model entirely: it reads the MCP server URL and
OAuth token from the Hermes config/token store, speaks MCP Streamable-HTTP
JSON-RPC directly (initialize -> notifications/initialized -> tools/call) and
writes files in exactly the shape ``collector.py --provider robinhood --ingest``
already accepts.

Read-only by construction: only the five allowlisted read-only tools may ever
be called (``get_option_chains`` / ``get_option_instruments`` /
``get_option_quotes`` / ``get_index_quotes`` / ``get_equity_quotes``);
anything else raises ToolRefused before a byte leaves the machine.

Secrets: token values are registered in an in-memory redaction set and are
never printed, logged or written; diagnostics carry key NAMES and lengths only.

Subcommands
-----------
  --smoke                       live read-only connectivity proof
                                (stdout: ONE json line {ok,n_chains,symbols,
                                session_id_present})
  --resolve --emit <emit.json>  resolve every contract to an instrument UUID,
                                write <name>.map.json {instrument_map,
                                receipt_utc}
  --quotes --map <m> --out <o>  pull quotes for the mapped ids, write the raw
                                response VERBATIM to <o> plus sidecar
                                <o>.map.json {instrument_map, receipt_utc}
  --spot --out <spot.json>      live underlying reference: get_index_quotes
                                (SPX level) + get_equity_quotes (SPY
                                midpoint=(bid+ask)/2) ->
                                {"SPX": {"value", "ts_utc"},
                                 "SPY": {"value", "ts_utc"}}; ts_utc is the
                                PROVIDER's own quote timestamp (never the
                                local clock); exit 4 if a leg has no usable
                                price or timestamp
  --strikes --emit <e> --out <s>  listed strike grid for every distinct
                                (chain_symbol, expiry) in the emit document,
                                via chain-wide get_option_instruments pages
                                (data.next cursor passed back verbatim) ->
                                {"SPXW": [...], "SPY": [...]} ascending;
                                exit 4 when a chain yields no strikes

Exit codes: 0 ok; 2 config/auth problem (key names + error class only);
3 MCP error (JSON-RPC/HTTP/transport, incl. allowlist refusal);
4 empty/invalid result; 1 unexpected.

Phase timings (connect, initialize, each tools/call, write, total) go to
stderr so the +/-30 s capture window can be proven.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

SERVER_NAME = "robinhood-trading"
TOOL_PREFIX = "mcp__robinhood_trading__"
ALLOWED_TOOLS: tuple[str, ...] = (
    "get_option_chains",
    "get_option_instruments",
    "get_option_quotes",
    "get_index_quotes",
    "get_equity_quotes",
)
PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "mcp-direct-collector", "version": "1.0"}
HTTP_TIMEOUT_S = 45.0
STRIKE_MAX_PAGES = 50          # pagination guard for get_option_instruments

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_CONFIG = 2
EXIT_MCP = 3
EXIT_INVALID = 4

# --------------------------------------------------------------------------- #
# secrets                                                                      #
# --------------------------------------------------------------------------- #
_SECRETS: set[str] = set()


def register_secret(value: Any) -> None:
    """Remember a value so it can never appear in output (length >= 8 only,
    so short placeholders stay recognizable and useful)."""
    if isinstance(value, str) and len(value) >= 8:
        _SECRETS.add(value)


def redact(text: Any) -> str:
    """Replace every registered secret with <REDACTED:len=N>; also strip
    query strings from URLs (they carry API keys on some servers)."""
    out = "" if text is None else str(text)
    for secret in sorted(_SECRETS, key=len, reverse=True):
        if secret in out:
            out = out.replace(secret, f"<REDACTED:len={len(secret)}>")
    # mask query/fragment of any http(s) URL that slipped through
    out = re.sub(r"(https?://[^\s\"'<>]+?)(\?[^\s\"'<>]*)",
                 lambda m: m.group(1) + "?<REDACTED>", out)
    return out


def _safe_url(url: str) -> str:
    """Scheme+host+path only (never query/fragment) for diagnostics."""
    try:
        p = urlparse(url)
        return f"{p.scheme}://{p.netloc}{p.path}"
    except Exception:                                                # noqa: BLE001
        return "<unparseable-url>"


# --------------------------------------------------------------------------- #
# errors                                                                       #
# --------------------------------------------------------------------------- #
class McpDirectError(Exception):
    """Base class; carries the process exit code."""

    exit_code = EXIT_UNEXPECTED
    code_name = "ERROR"

    def __str__(self) -> str:                                        # noqa: D102
        return redact(super().__str__())


class ConfigError(McpDirectError):
    """Missing/unreadable Hermes config, missing server entry or key."""

    exit_code = EXIT_CONFIG
    code_name = "CONFIG_ERROR"


class AuthError(McpDirectError):
    """Missing/expired/insufficient OAuth token or HTTP 401/403."""

    exit_code = EXIT_CONFIG
    code_name = "AUTH_ERROR"


class MCPError(McpDirectError):
    """JSON-RPC error, unexpected HTTP status, transport failure."""

    exit_code = EXIT_MCP
    code_name = "MCP_ERROR"


class ToolRefused(MCPError):
    """Tool name outside the read-only allowlist (refused before any I/O)."""

    code_name = "TOOL_REFUSED"


class InvalidResult(McpDirectError):
    """Empty or malformed result that cannot be used."""

    exit_code = EXIT_INVALID
    code_name = "INVALID_RESULT"


def exit_code_for(exc: BaseException) -> int:
    """Map an exception to the documented process exit code."""
    if isinstance(exc, McpDirectError):
        return exc.exit_code
    if isinstance(exc, SystemExit):
        return exc.code if isinstance(exc.code, int) else EXIT_CONFIG
    return EXIT_UNEXPECTED


# --------------------------------------------------------------------------- #
# config / auth (names + lengths only, never values)                           #
# --------------------------------------------------------------------------- #
def hermes_home(env: dict[str, str] | None = None) -> Path:
    env = env if env is not None else dict(os.environ)
    if env.get("HERMES_HOME"):
        return Path(env["HERMES_HOME"])
    local = env.get("LOCALAPPDATA")
    if local:
        return Path(local) / "hermes"
    return Path.home() / "AppData" / "Local" / "hermes"


def config_candidates(env: dict[str, str] | None = None) -> list[Path]:
    env = env if env is not None else dict(os.environ)
    out: list[Path] = []
    if env.get("HERMES_CONFIG"):
        out.append(Path(env["HERMES_CONFIG"]))
    out.append(hermes_home(env) / "config.yaml")
    out.append(Path.home() / ".hermes" / "config.yaml")
    seen: set[str] = set()
    uniq = []
    for p in out:
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    return uniq


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    if s in ("null", "~", ""):
        return None
    return s


def parse_server_block_fallback(text: str, server: str) -> dict[str, Any] | None:
    """Minimal indentation parser for ``mcp_servers:`` -> ``  <server>:``.

    Used when PyYAML is unavailable (the plain system Python has no yaml).
    Blank lines and col-0 comments do NOT end the mcp_servers block (the real
    config has both inside it); the next col-0 key does.
    """
    lines = text.splitlines()
    i = 0
    while i < len(lines) and not re.match(r"^mcp_servers:\s*(#.*)?$", lines[i]):
        i += 1
    if i >= len(lines):
        return None
    i += 1
    block_start = i
    while i < len(lines):
        ln = lines[i]
        if ln.strip() and not ln[0].isspace() and not ln.lstrip().startswith("#"):
            break
        i += 1
    block = lines[block_start:i]
    # locate the server entry (indent 2, bare key)
    j = 0
    while j < len(block) and not re.match(rf"^  {re.escape(server)}:\s*(#.*)?$", block[j]):
        j += 1
    if j >= len(block):
        return None
    j += 1
    entry: list[str] = []
    while j < len(block):
        ln = block[j]
        if re.match(r"^  \S", ln):          # next sibling server entry
            break
        entry.append(ln)
        j += 1
    # nest entries by indentation
    cfg: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(0, cfg)]
    for ln in entry:
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("- "):
            continue
        indent = len(ln) - len(ln.lstrip(" "))
        if ":" not in s:
            continue
        key, _, val = s.partition(":")
        key = key.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if val.strip() == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _parse_scalar(val)
    return cfg


def parse_server_entry(text: str, server: str) -> dict[str, Any] | None:
    """Parse ``mcp_servers.<server>`` from a YAML document, PyYAML if present."""
    try:
        import yaml  # type: ignore
    except Exception:                                                # noqa: BLE001
        return parse_server_block_fallback(text, server)
    try:
        doc = yaml.safe_load(text)
    except Exception:                                                # noqa: BLE001
        return parse_server_block_fallback(text, server)
    if not isinstance(doc, dict):
        return None
    servers = doc.get("mcp_servers")
    if not isinstance(servers, dict):
        return None
    entry = servers.get(server)
    return entry if isinstance(entry, dict) else None


def load_server_config(server: str = SERVER_NAME,
                       config_path: str | Path | None = None,
                       env: dict[str, str] | None = None) -> dict[str, Any]:
    """Locate the Hermes config and return the server's (secret-free) config.

    Returns {path, server, url, auth, headers, keys}.  Only key NAMES are
    reported; header VALUES are registered for redaction, never printed.
    """
    env = env if env is not None else dict(os.environ)
    paths = [Path(config_path)] if config_path else config_candidates(env)
    path = next((p for p in paths if p.is_file()), None)
    if path is None:
        raise ConfigError(
            "no Hermes config file found (looked at key "
            f"'mcp_servers.{server}'; checked: "
            + ", ".join(redact(str(p)) for p in paths) + ")")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config {path} ({type(exc).__name__})") from exc
    entry = parse_server_entry(text, server)
    if entry is None:
        raise ConfigError(f"key 'mcp_servers.{server}' missing in {path}")
    url = entry.get("url")
    if not isinstance(url, str) or not url.strip():
        raise ConfigError(f"key 'mcp_servers.{server}.url' missing/empty in {path}")
    headers = entry.get("headers") or {}
    if not isinstance(headers, dict):
        raise ConfigError(f"key 'mcp_servers.{server}.headers' must be a mapping in {path}")
    for k, v in headers.items():
        register_secret(str(v))
        # ${ENV_VAR} expansion for header values
        if isinstance(v, str):
            m = re.fullmatch(r"\$\{([A-Za-z0-9_]+)\}", v.strip())
            if m:
                expanded = env.get(m.group(1))
                if not expanded:
                    raise ConfigError(f"header '{k}' references unset env var '{m.group(1)}'")
                headers[k] = expanded
                register_secret(expanded)
    auth = str(entry.get("auth") or "oauth").strip().lower()
    return {
        "path": str(path),
        "server": server,
        "url": url.strip(),
        "auth": auth,
        "headers": dict(headers),
        "keys": sorted(str(k) for k in entry),
    }


def load_oauth_token(server: str = SERVER_NAME,
                     token_file: str | Path | None = None,
                     env: dict[str, str] | None = None) -> tuple[str, dict[str, Any]]:
    """Return (access_token, meta).  meta carries key names/lengths only.

    Sources, in order: env ``RH_MCP_TOKEN``, env ``RH_MCP_TOKEN_FILE``,
    ``<hermes_home>/mcp-tokens/<server>.json`` (the store Hermes' OAuth
    connector writes; key ``access_token``).
    """
    env = env if env is not None else dict(os.environ)
    if env.get("RH_MCP_TOKEN"):
        token = env["RH_MCP_TOKEN"]
        register_secret(token)
        return token, {"source": "env:RH_MCP_TOKEN", "token_key": "RH_MCP_TOKEN",
                       "token_len": len(token), "expires_at": None}
    if token_file:
        path = Path(token_file)
    elif env.get("RH_MCP_TOKEN_FILE"):
        path = Path(env["RH_MCP_TOKEN_FILE"])
    else:
        path = hermes_home(env) / "mcp-tokens" / f"{server}.json"
    if not path.is_file():
        raise ConfigError(
            f"OAuth token file not found (server '{server}', key 'access_token'; "
            f"path: {path})")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError(f"cannot parse token file {path} ({type(exc).__name__})") from exc
    if not isinstance(doc, dict) or not doc.get("access_token"):
        raise ConfigError(f"key 'access_token' missing in {path}")
    token = str(doc["access_token"])
    register_secret(token)
    for k in ("refresh_token", "client_secret", "id_token"):
        if isinstance(doc.get(k), str):
            register_secret(doc[k])
    meta = {
        "source": str(path),
        "token_key": "access_token",
        "token_len": len(token),
        "expires_at": doc.get("expires_at"),
        "keys": sorted(str(k) for k in doc),
    }
    raw_exp = doc.get("expires_at")
    if raw_exp is not None:
        try:
            expires = float(raw_exp)
        except (TypeError, ValueError):
            raise ConfigError(f"key 'expires_at' not numeric in {path}") from None
        if time.time() >= expires:
            age = int(time.time() - expires)
            raise AuthError(
                f"OAuth token expired ({age} s ago): key 'expires_at' in {path}; "
                "refresh it through the Hermes robinhood-trading connector")
        meta["expires_in_s"] = int(expires - time.time())
    return token, meta


# --------------------------------------------------------------------------- #
# phase timings (stderr)                                                       #
# --------------------------------------------------------------------------- #
class PhaseTimer:
    """Prints one line per phase: elapsed wall-clock seconds."""

    def __init__(self, stream: Any = None, enabled: bool = True) -> None:
        self.stream = stream if stream is not None else sys.stderr
        self.enabled = enabled
        self.t0 = time.perf_counter()
        self._last = self.t0
        self.phases: list[tuple[str, float, float]] = []

    def phase(self, name: str) -> float:
        now = time.perf_counter()
        elapsed = now - self._last
        total = now - self.t0
        self._last = now
        self.phases.append((name, elapsed, total))
        if self.enabled:
            print(f"[mcp_direct] phase={name} elapsed_s={elapsed:.3f} "
                  f"total_s={total:.3f}", file=self.stream, flush=True)
        return elapsed

    def total(self) -> float:
        return time.perf_counter() - self.t0


# --------------------------------------------------------------------------- #
# JSON-RPC over Streamable HTTP                                                #
# --------------------------------------------------------------------------- #
def normalize_tool_name(name: str) -> str:
    """Strip an optional ``mcp__<server>__`` prefix from a tool name."""
    name = str(name).strip()
    if "__" in name:
        name = name.rsplit("__", 1)[-1]
    return name


class MCPClient:
    """Minimal MCP Streamable-HTTP client (stateless servers supported).

    Tests subclass this and override ``connect()``/``_http_post()`` so no
    network is ever touched offline.
    """

    def __init__(self, url: str, token: str, *,
                 extra_headers: dict[str, str] | None = None,
                 timeout: float = HTTP_TIMEOUT_S,
                 timer: PhaseTimer | None = None,
                 protocol_version: str = PROTOCOL_VERSION) -> None:
        self.url = url
        self.token = token
        self.extra_headers = dict(extra_headers or {})
        self.timeout = timeout
        self.timer = timer
        self.protocol_version = protocol_version
        self.session_id: str | None = None
        self.server_info: dict[str, Any] | None = None
        self._id = 0
        register_secret(token)
        for v in self.extra_headers.values():
            register_secret(str(v))

    # -- plumbing ---------------------------------------------------------- #
    def _next_id(self) -> int:
        self._id += 1
        return self._id

    def connect(self) -> None:
        """TCP (+TLS) handshake only, timed as the 'connect' phase."""
        p = urlparse(self.url)
        host = p.hostname
        if not host:
            raise ConfigError(f"config key 'url' has no host: {_safe_url(self.url)}")
        port = p.port or (443 if p.scheme == "https" else 80)
        try:
            with socket.create_connection((host, port), timeout=self.timeout) as sock:
                if p.scheme == "https":
                    ctx = ssl.create_default_context()
                    with ctx.wrap_socket(sock, server_hostname=host):
                        pass
        except (OSError, ssl.SSLError) as exc:
            raise MCPError(f"connect to {_safe_url(self.url)} failed "
                           f"({type(exc).__name__})") from exc

    def _http_post(self, payload: dict[str, Any]) -> tuple[Any, str]:
        """One HTTP POST; returns (parsed_json_or_None, content_type)."""
        headers = {
            "Authorization": "Bearer " + self.token,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        headers.update(self.extra_headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if payload.get("method") != "initialize":
            headers["MCP-Protocol-Version"] = self.protocol_version
        req = urllib.request.Request(
            self.url, data=json.dumps(payload).encode("utf-8"),
            headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                ctype = resp.headers.get("Content-Type", "")
                sid = resp.headers.get("Mcp-Session-Id")
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:                                         # noqa: BLE001
                body = ""
            msg = f"HTTP {exc.code} from {_safe_url(self.url)}: {redact(body)}"
            if exc.code in (401, 403):
                raise AuthError(msg) from exc
            raise MCPError(msg) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise MCPError(f"transport error ({type(exc).__name__}: "
                           f"{type(reason).__name__}) to {_safe_url(self.url)}") from exc
        if sid:
            self.session_id = sid
        if not raw.strip():
            return None, ctype
        if "text/event-stream" in ctype:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    try:
                        return json.loads(line[5:].strip()), ctype
                    except ValueError as exc:
                        raise MCPError("SSE data frame is not JSON") from exc
            raise MCPError("text/event-stream response carries no data frame")
        try:
            return json.loads(raw), ctype
        except ValueError as exc:
            raise MCPError(f"non-JSON response ({ctype or 'no content-type'})") from exc

    def post(self, payload: dict[str, Any]) -> Any:
        """Send one JSON-RPC message; returns the parsed response (None for
        notifications that get an empty body)."""
        return self._http_post(payload)[0]

    # -- protocol ---------------------------------------------------------- #
    def initialize(self) -> dict[str, Any]:
        """initialize + notifications/initialized (timed as 'initialize')."""
        res = self.post({
            "jsonrpc": "2.0", "id": self._next_id(), "method": "initialize",
            "params": {"protocolVersion": self.protocol_version,
                       "capabilities": {},
                       "clientInfo": dict(CLIENT_INFO)},
        })
        if not isinstance(res, dict):
            raise MCPError("initialize returned an empty/non-object response")
        if "error" in res:
            err = res["error"] or {}
            raise MCPError(f"initialize JSON-RPC error {err.get('code')}: "
                           f"{redact(err.get('message'))}")
        result = res.get("result") or {}
        if not isinstance(result, dict):
            raise MCPError("initialize result is not an object")
        negotiated = result.get("protocolVersion")
        if isinstance(negotiated, str) and negotiated:
            self.protocol_version = negotiated
        info = result.get("serverInfo")
        self.server_info = info if isinstance(info, dict) else None
        ack = self.post({"jsonrpc": "2.0",
                         "method": "notifications/initialized", "params": {}})
        if isinstance(ack, dict) and "error" in ack:
            err = ack["error"] or {}
            raise MCPError(f"notifications/initialized error {err.get('code')}: "
                           f"{redact(err.get('message'))}")
        return result

    def call_tool(self, name: str, args: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
        """Allowlisted tools/call.  Returns (parsed_payload, raw_text).

        Raises ToolRefused BEFORE any network I/O for non-allowlisted names.
        """
        original = str(name)
        tool = normalize_tool_name(name)
        if tool not in ALLOWED_TOOLS:
            raise ToolRefused(
                f"tool {original!r} refused: not in the read-only allowlist "
                f"{list(ALLOWED_TOOLS)}")
        res = self.post({
            "jsonrpc": "2.0", "id": self._next_id(), "method": "tools/call",
            "params": {"name": tool, "arguments": dict(args or {})},
        })
        if res is None:
            raise MCPError(f"{tool}: empty response to tools/call")
        if not isinstance(res, dict):
            raise MCPError(f"{tool}: response is not a JSON object")
        if "error" in res:
            err = res["error"] or {}
            raise MCPError(f"{tool}: JSON-RPC error {err.get('code')}: "
                           f"{redact(err.get('message'))}")
        result = res.get("result")
        if not isinstance(result, dict):
            raise MCPError(f"{tool}: missing 'result' in JSON-RPC response")
        content = result.get("content")
        text: str | None = None
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text = part.get("text")
                    break
        if text is None and isinstance(result.get("structuredContent"), (dict, list)):
            text = json.dumps(result["structuredContent"])
        if result.get("isError"):
            raise MCPError(f"{tool} reported isError: {redact(text or 'no detail')}")
        if not isinstance(text, str) or not text.strip():
            raise InvalidResult(f"{tool}: response carries no text payload")
        try:
            payload = json.loads(text)
        except ValueError as exc:
            raise InvalidResult(f"{tool}: payload is not JSON") from exc
        if not isinstance(payload, dict):
            raise InvalidResult(f"{tool}: payload is not a JSON object")
        return payload, text


# --------------------------------------------------------------------------- #
# payload helpers                                                              #
# --------------------------------------------------------------------------- #
def _results_list(payload: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """``data.<key>`` (vendor shape) with a couple of tolerant fallbacks."""
    data = payload.get("data", payload)
    if isinstance(data, dict):
        for candidate in (key, "results", "chains", "instruments"):
            v = data.get(candidate)
            if isinstance(v, list):
                return [r for r in v if isinstance(r, dict)]
    if isinstance(payload.get(key), list):
        return [r for r in payload[key] if isinstance(r, dict)]
    if isinstance(payload.get("results"), list):
        return [r for r in payload["results"] if isinstance(r, dict)]
    return []


def chain_symbols(payload: dict[str, Any]) -> list[str]:
    """Unique chain symbols from a get_option_chains payload."""
    symbols: set[str] = set()
    for chain in _results_list(payload, "chains"):
        for field in ("symbol", "chain_symbol", "underlying_symbol", "root"):
            v = chain.get(field)
            if isinstance(v, str) and v:
                symbols.add(v)
                break
    data = payload.get("data")
    if isinstance(data, dict):
        for field in ("symbol", "underlying_symbol"):
            v = data.get(field)
            if isinstance(v, str) and v:
                symbols.add(v)
    return sorted(symbols)


def pick_instrument(payload: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Choose the instrument matching an emit-contracts entry.

    Exact match on chain_symbol / expiration_date / strike_price / type;
    a single-result response is accepted as-is (the resolve args are already
    precise).  Ambiguity or emptiness is an error - never a guess.
    """
    instruments = _results_list(payload, "instruments")
    if not instruments:
        raise InvalidResult(
            f"get_option_instruments returned no instruments for "
            f"{entry.get('contract_id', '<unknown contract>')}")
    if len(instruments) == 1:
        return instruments[0]
    want_symbol = entry.get("chain_symbol")
    want_expiry = entry.get("expiry")
    want_strike = entry.get("strike")
    want_type = "call" if entry.get("right") == "C" else "put"
    matches = []
    for inst in instruments:
        ok = True
        if want_symbol and inst.get("chain_symbol") not in (None, want_symbol):
            ok = False
        if want_expiry and inst.get("expiration_date") not in (None, want_expiry):
            ok = False
        if want_type and inst.get("type") not in (None, want_type):
            ok = False
        if want_strike is not None and inst.get("strike_price") is not None:
            try:
                if abs(float(inst["strike_price"]) - float(want_strike)) > 1e-6:
                    ok = False
            except (TypeError, ValueError):
                ok = False
        if ok:
            matches.append(inst)
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise InvalidResult(
            f"no instrument matches contract {entry.get('contract_id', '<unknown>')} "
            f"among {len(instruments)} result(s)")
    raise InvalidResult(
        f"ambiguous instrument match for {entry.get('contract_id', '<unknown>')} "
        f"({len(matches)} candidates)")


def instrument_id_of(inst: dict[str, Any], contract_id: str) -> str:
    value = inst.get("id") or inst.get("instrument_id")
    if not isinstance(value, str) or not value:
        raise InvalidResult(f"instrument for {contract_id} carries no id field")
    return value


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def write_map_file(path: Path, instrument_map: dict[str, str],
                   receipt_utc: str) -> None:
    """``<name>.map.json`` schema used by collector.py --ingest."""
    doc = {"instrument_map": dict(instrument_map), "receipt_utc": receipt_utc}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def sidecar_for(out_path: Path) -> Path:
    """``<out>.map.json`` sidecar (literal concatenation, as specified)."""
    return Path(str(out_path) + ".map.json")


# --------------------------------------------------------------------------- #
# subcommands                                                                  #
# --------------------------------------------------------------------------- #
def cmd_smoke(client: MCPClient, timer: PhaseTimer, args: argparse.Namespace,
              out: Any = sys.stdout) -> int:
    payload, _ = client.call_tool("get_option_chains", {"underlying_symbol": args.smoke_symbol})
    timer.phase("tools_call:get_option_chains")
    chains = _results_list(payload, "chains")
    if not chains:
        raise InvalidResult("get_option_chains returned no chains")
    result = {
        "ok": True,
        "n_chains": len(chains),
        "symbols": chain_symbols(payload),
        "session_id_present": bool(client.session_id),
    }
    print(json.dumps(result, sort_keys=True), file=out, flush=True)
    return EXIT_OK


def cmd_resolve(client: MCPClient, timer: PhaseTimer, args: argparse.Namespace,
                out: Any = sys.stdout) -> int:
    emit_path = Path(args.emit)
    try:
        emit = json.loads(emit_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"--emit file not found: {emit_path}") from None
    except (OSError, ValueError) as exc:
        raise InvalidResult(f"cannot parse --emit file {emit_path} "
                            f"({type(exc).__name__})") from exc
    contracts = emit.get("contracts") if isinstance(emit, dict) else None
    if not isinstance(contracts, list) or not contracts:
        raise InvalidResult(f"--emit file {emit_path} has no 'contracts' entries")
    n = len(contracts)
    instrument_map: dict[str, str] = {}
    for i, entry in enumerate(contracts, start=1):
        if not isinstance(entry, dict):
            raise InvalidResult(f"contract entry #{i} is not an object")
        contract_id = entry.get("contract_id")
        resolve = entry.get("resolve")
        if not isinstance(resolve, dict) or not resolve.get("tool"):
            raise InvalidResult(f"contract {contract_id!r} has no resolve.tool")
        args_ = resolve.get("args")
        if not isinstance(args_, dict):
            raise InvalidResult(f"contract {contract_id!r} has no resolve.args")
        payload, _ = client.call_tool(resolve["tool"], args_)
        timer.phase(f"tools_call:get_option_instruments[{i}/{n}]")
        inst = pick_instrument(payload, entry)
        instrument_map[str(contract_id)] = instrument_id_of(inst, str(contract_id))
    receipt = utc_now_iso()
    out_path = Path(args.out) if args.out else default_map_path(emit_path)
    write_map_file(out_path, instrument_map, receipt)
    timer.phase("write")
    print(json.dumps({"ok": True, "n_contracts": n, "n_mapped": len(instrument_map),
                      "map": str(out_path), "receipt_utc": receipt}, sort_keys=True),
          file=out, flush=True)
    return EXIT_OK


def default_map_path(emit_path: Path) -> Path:
    """<emit>.json -> <emit>.map.json next to the emit document."""
    if emit_path.suffix == ".json":
        return emit_path.with_name(emit_path.stem + ".map.json")
    return Path(str(emit_path) + ".map.json")


def cmd_quotes(client: MCPClient, timer: PhaseTimer, args: argparse.Namespace,
               out: Any = sys.stdout) -> int:
    map_path = Path(args.map)
    out_path = Path(args.out)
    try:
        map_doc = json.loads(map_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"--map file not found: {map_path}") from None
    except (OSError, ValueError) as exc:
        raise InvalidResult(f"cannot parse --map file {map_path} "
                            f"({type(exc).__name__})") from exc
    if not isinstance(map_doc, dict):
        raise InvalidResult(f"--map file {map_path} is not a JSON object")
    instrument_map = map_doc.get("instrument_map")
    if not isinstance(instrument_map, dict) or not instrument_map:
        raise InvalidResult(f"--map file {map_path} has no 'instrument_map' entries")
    ids: list[str] = []
    for contract_id, instrument_id in instrument_map.items():
        if not isinstance(instrument_id, str) or not instrument_id:
            raise InvalidResult(f"instrument_map[{contract_id!r}] is not an id string")
        if instrument_id not in ids:
            ids.append(instrument_id)
    payload, raw_text = client.call_tool("get_option_quotes", {"instrument_ids": ids})
    timer.phase(f"tools_call:get_option_quotes[1/1]")
    results = _results_list(payload, "results")
    if not results:
        raise InvalidResult("get_option_quotes returned no results "
                            f"for {len(ids)} instrument id(s)")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # VERBATIM: exact bytes of the tool's text payload, no re-serialization
    out_path.write_bytes(raw_text.encode("utf-8"))
    timer.phase("write")
    receipt = utc_now_iso()          # captured immediately after the response write
    sidecar = sidecar_for(out_path)
    write_map_file(sidecar, {str(k): str(v) for k, v in instrument_map.items()}, receipt)
    timer.phase("write_sidecar")
    print(json.dumps({"ok": True, "n_results": len(results), "n_ids": len(ids),
                      "out": str(out_path), "map": str(sidecar),
                      "receipt_utc": receipt}, sort_keys=True),
          file=out, flush=True)
    return EXIT_OK


# --------------------------------------------------------------------------- #
# --spot: live underlying reference (provider timestamps only)                 #
# --------------------------------------------------------------------------- #
def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_source_ts(value: str) -> datetime | None:
    """Parse a provider timestamp for COMPARISON only (output stays verbatim)."""
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def spot_spx(payload: dict[str, Any]) -> tuple[float, str]:
    """(level, source timestamp) for SPX from a get_index_quotes payload."""
    rows = _results_list(payload, "quotes")
    row = next((r for r in rows if str(r.get("symbol", "")).upper() == "SPX"), None)
    if row is None:
        raise InvalidResult("get_index_quotes returned no SPX quote")
    value = _as_float(row.get("value"))
    if value is None or value <= 0:
        raise InvalidResult(
            f"SPX index quote has no usable value ({row.get('value')!r})")
    for key in ("updated_at", "venue_timestamp"):
        v = row.get(key)
        if isinstance(v, str) and v.strip():
            return value, v.strip()
    raise InvalidResult(
        "SPX index quote carries no source timestamp (updated_at/venue_timestamp)")


def _equity_source_ts(quote: dict[str, Any]) -> str | None:
    """The provider's own quote timestamp: ``updated_at`` when present, else
    the most recent ``venue_*_time`` (verbatim string, never reconstructed)."""
    direct = quote.get("updated_at")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    best_str: str | None = None
    best_dt: datetime | None = None
    for key, val in quote.items():
        if key != "updated_at" and not str(key).startswith("venue_"):
            continue
        if not isinstance(val, str) or not val.strip():
            continue
        dt = parse_source_ts(val)
        if dt is not None and (best_dt is None or dt > best_dt):
            best_dt, best_str = dt, val.strip()
    return best_str


def spot_spy(payload: dict[str, Any]) -> tuple[float, str]:
    """(midpoint, source timestamp) for SPY from a get_equity_quotes payload."""
    rows = _results_list(payload, "results")
    row = next((r for r in rows if str(r.get("symbol", "")).upper() == "SPY"), None)
    if row is None:
        raise InvalidResult("get_equity_quotes returned no SPY quote")
    quote = row.get("quote")
    if not isinstance(quote, dict):
        raise InvalidResult("SPY equity quote entry carries no 'quote' object")
    bid = _as_float(quote.get("bid_price"))
    ask = _as_float(quote.get("ask_price"))
    if bid is None or ask is None or bid <= 0 or ask <= 0:
        raise InvalidResult(
            "SPY equity quote has no usable bid/ask "
            f"(bid={quote.get('bid_price')!r}, ask={quote.get('ask_price')!r})")
    ts = _equity_source_ts(quote)
    if ts is None:
        raise InvalidResult(
            "SPY equity quote carries no source timestamp (updated_at/venue_*_time)")
    return round((bid + ask) / 2.0, 6), ts


def cmd_spot(client: MCPClient, timer: PhaseTimer, args: argparse.Namespace,
             out: Any = sys.stdout) -> int:
    """``--spot``: SPX level + SPY midpoint, timestamps straight from the
    provider (the local receipt time never enters the file)."""
    idx_payload, _ = client.call_tool("get_index_quotes", {"symbols": ["SPX"]})
    timer.phase("tools_call:get_index_quotes[SPX]")
    spx_value, spx_ts = spot_spx(idx_payload)
    eq_payload, _ = client.call_tool("get_equity_quotes", {"symbols": ["SPY"]})
    timer.phase("tools_call:get_equity_quotes[SPY]")
    spy_value, spy_ts = spot_spy(eq_payload)
    doc = {"SPX": {"value": spx_value, "ts_utc": spx_ts},
           "SPY": {"value": spy_value, "ts_utc": spy_ts}}
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
    timer.phase("write")
    print(json.dumps({"ok": True, "out": str(out_path),
                      "SPX": doc["SPX"], "SPY": doc["SPY"]}, sort_keys=True),
          file=out, flush=True)
    return EXIT_OK


# --------------------------------------------------------------------------- #
# --strikes: actual listed strike grid from the emit document                  #
# --------------------------------------------------------------------------- #
def _next_cursor(payload: dict[str, Any]) -> str | None:
    """``data.next`` (vendor shape) with tolerant fallbacks."""
    data = payload.get("data")
    sources = [payload] + ([data] if isinstance(data, dict) else [])
    for source in sources:
        for key in ("next", "next_cursor"):
            v = source.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return None


def cmd_strikes(client: MCPClient, timer: PhaseTimer, args: argparse.Namespace,
                out: Any = sys.stdout) -> int:
    """``--strikes``: for every distinct (chain_symbol, expiry) in the emit
    document, page through chain-wide ``get_option_instruments`` results and
    write the actual listed strikes, ascending.  A chain with zero strikes is
    refused (exit 4) - an empty grid is never invented."""
    emit_path = Path(args.emit)
    try:
        emit = json.loads(emit_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"--emit file not found: {emit_path}") from None
    except (OSError, ValueError) as exc:
        raise InvalidResult(f"cannot parse --emit file {emit_path} "
                            f"({type(exc).__name__})") from exc
    contracts = emit.get("contracts") if isinstance(emit, dict) else None
    if not isinstance(contracts, list) or not contracts:
        raise InvalidResult(f"--emit file {emit_path} has no 'contracts' entries")
    pairs: list[tuple[str, str]] = []
    for i, entry in enumerate(contracts, start=1):
        if not isinstance(entry, dict):
            raise InvalidResult(f"contract entry #{i} is not an object")
        sym, exp = entry.get("chain_symbol"), entry.get("expiry")
        if not isinstance(sym, str) or not sym.strip() \
                or not isinstance(exp, str) or not exp.strip():
            raise InvalidResult(
                f"contract entry #{i} has no chain_symbol/expiry "
                f"(chain_symbol={sym!r}, expiry={exp!r})")
        pair = (sym.strip(), exp.strip())
        if pair not in pairs:
            pairs.append(pair)
    grids: dict[str, set[float]] = {}
    n_calls = 0
    for sym, exp in pairs:
        grid = grids.setdefault(sym, set())
        cursor: str | None = None
        seen: set[str] = set()
        for page in range(1, STRIKE_MAX_PAGES + 1):
            call_args: dict[str, Any] = {"chain_symbol": sym,
                                         "expiration_dates": exp}
            if cursor is not None:
                call_args["cursor"] = cursor
            payload, _ = client.call_tool("get_option_instruments", call_args)
            n_calls += 1
            timer.phase(f"tools_call:get_option_instruments[{sym}:page{page}]")
            for inst in _results_list(payload, "instruments"):
                strike = _as_float(inst.get("strike_price"))
                if strike is not None and strike > 0:
                    grid.add(strike)
            nxt = _next_cursor(payload)
            if not nxt:
                break
            if nxt in seen:
                raise MCPError(f"{sym}/{exp}: get_option_instruments cursor "
                               f"loop at {nxt!r}")
            seen.add(nxt)
            cursor = nxt
        else:
            raise MCPError(f"{sym}/{exp}: get_option_instruments exceeded "
                           f"{STRIKE_MAX_PAGES} pages")
    doc: dict[str, list[float]] = {}
    for sym, exp in pairs:
        grid = grids.get(sym) or set()
        if not grid:
            raise InvalidResult(
                f"get_option_instruments returned no listed strikes for {sym} "
                f"(expiry {exp})")
        doc[sym] = sorted(grid)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
    timer.phase("write")
    print(json.dumps({"ok": True, "out": str(out_path),
                      "chains": {k: len(v) for k, v in sorted(doc.items())},
                      "n_tool_calls": n_calls}, sort_keys=True),
          file=out, flush=True)
    return EXIT_OK


# --------------------------------------------------------------------------- #
# CLI                                                                          #
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="mcp_direct.py",
        description="Deterministic read-only MCP JSON-RPC collector "
                    "(robinhood-trading; allowlisted tools only).")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--smoke", action="store_true",
                       help="read-only connectivity proof via get_option_chains")
    group.add_argument("--resolve", action="store_true",
                       help="resolve --emit contracts to instrument UUIDs")
    group.add_argument("--quotes", action="store_true",
                       help="fetch quotes for --map ids, write raw response")
    group.add_argument("--spot", action="store_true",
                       help="fetch the live SPX/SPY reference (get_index_quotes + "
                            "get_equity_quotes), write --out spot.json")
    group.add_argument("--strikes", action="store_true",
                       help="list the ACTUAL strikes for every (chain_symbol, "
                            "expiry) in --emit, write --out strikes.json")
    ap.add_argument("--emit", default=None,
                    help="--resolve: emit-contracts document; --strikes: emit "
                         "document supplying the (chain_symbol, expiry) pairs")
    ap.add_argument("--map", default=None, help="--quotes: <name>.map.json input")
    ap.add_argument("--out", default=None,
                    help="--quotes: raw response path (sidecar <out>.map.json); "
                         "--resolve: optional map path (default <emit>.map.json); "
                         "--spot: spot.json path; --strikes: strikes.json path")
    ap.add_argument("--config", default=None, help="Hermes config.yaml path override")
    ap.add_argument("--token-file", default=None, help="OAuth token JSON override")
    ap.add_argument("--smoke-symbol", default="SPX",
                    help="--smoke: underlying symbol (default SPX)")
    return ap


ClientFactory = Callable[..., MCPClient]


def main(argv: list[str] | None = None, *,
         client_factory: ClientFactory | None = None,
         env: dict[str, str] | None = None,
         stdout: Any = None,
         stderr: Any = None) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    timer = PhaseTimer(stream=err)
    try:
        args = build_parser().parse_args(argv)
        if args.resolve and not args.emit:
            raise ConfigError("--resolve requires --emit <emit.json>")
        if args.quotes and not (args.map and args.out):
            raise ConfigError("--quotes requires --map <map.json> and --out <path>")
        if args.spot and not args.out:
            raise ConfigError("--spot requires --out <spot.json>")
        if args.strikes and not (args.emit and args.out):
            raise ConfigError("--strikes requires --emit <emit.json> and --out <strikes.json>")

        cfg = load_server_config(config_path=args.config, env=env)
        token, meta = load_oauth_token(token_file=args.token_file, env=env)
        print(f"[mcp_direct] config={cfg['path']} server={cfg['server']} "
              f"keys={cfg['keys']} auth={cfg['auth']} "
              f"token_key={meta['token_key']} token_len={meta['token_len']} "
              f"url={_safe_url(cfg['url'])}", file=err, flush=True)

        if client_factory is not None:
            client = client_factory(cfg["url"], token,
                                    extra_headers=cfg["headers"], timer=timer)
        else:
            client = MCPClient(cfg["url"], token, extra_headers=cfg["headers"],
                               timer=timer)

        client.connect()
        timer.phase("connect")
        client.initialize()
        timer.phase("initialize")

        if args.smoke:
            rc = cmd_smoke(client, timer, args, out)
        elif args.resolve:
            rc = cmd_resolve(client, timer, args, out)
        elif args.spot:
            rc = cmd_spot(client, timer, args, out)
        elif args.strikes:
            rc = cmd_strikes(client, timer, args, out)
        else:
            rc = cmd_quotes(client, timer, args, out)
        timer.phase("total")
        return rc
    except McpDirectError as exc:
        print(f"{exc.code_name} ({type(exc).__name__}): {redact(exc)}",
              file=err, flush=True)
        return exc.exit_code
    except SystemExit as exc:                     # argparse usage errors
        return exc.code if isinstance(exc.code, int) else EXIT_CONFIG
    except Exception as exc:                      # noqa: BLE001 - last resort
        print(f"UNEXPECTED_ERROR ({type(exc).__name__}): {redact(exc)}",
              file=err, flush=True)
        return EXIT_UNEXPECTED


if __name__ == "__main__":
    raise SystemExit(main())
