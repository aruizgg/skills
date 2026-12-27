#!/usr/bin/env python3
"""Consulta cuotas y ventanas de reset de OpenCode (Token Pass), Antigravity y Claude.

Solo usa la biblioteca estandar de Python (3.8+). Nunca imprime API keys.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.request


VERCEL_CREDITS_URL = "https://ai-gateway.vercel.sh/v1/credits"
MIN_VALID_RESET_YEAR = 1971
UNAVAILABLE_FALLBACK_SCORE = 30.0


def configure_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def parse_iso(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def format_duration(hours: Optional[float]) -> str:
    if hours is None:
        return "n/a"
    if hours < 0:
        return "expirado"
    total_minutes = int(round(hours * 60))
    if total_minutes < 60:
        return f"{total_minutes}m"
    days, rem_min = divmod(total_minutes, 1440)
    hrs, mins = divmod(rem_min, 60)
    if days > 0:
        return f"{days}d {hrs}h"
    return f"{hrs}h {mins}m"


def score_provider(
    *,
    lt_rem_pct: float,
    lt_hours_left: Optional[float],
    lt_period_hours: float,
    w5_active: bool,
    w5_rem_pct: float,
    w5_hours_left: Optional[float],
) -> Dict[str, Any]:
    """Calcula puntuacion 'usala o pierdela' para 5h protegiendo cuota semanal/mensual."""
    lt_rem = clamp(float(lt_rem_pct), 0.0, 100.0)
    w5_rem = clamp(float(w5_rem_pct), 0.0, 100.0)

    if lt_rem <= 5.0 or (w5_active and w5_rem <= 5.0):
        reasons = []
        if lt_rem <= 5.0:
            reasons.append(f"cuota largo plazo agotada ({lt_rem:.1f}%)")
        if w5_active and w5_rem <= 5.0:
            reasons.append(f"ventana 5h agotada ({w5_rem:.1f}%)")
        return {
            "status": "blocked",
            "score": -1000.0,
            "base_score": 0.0,
            "expiring_bonus": 0.0,
            "pace_margin": 0.0,
            "reason": "; ".join(reasons),
        }

    if lt_hours_left is not None and lt_period_hours > 0:
        expected_lt_rem = 100.0 * clamp(lt_hours_left / lt_period_hours, 0.0, 1.0)
        pace_margin = lt_rem - expected_lt_rem
    else:
        pace_margin = 0.0

    base_score = 0.55 * lt_rem + 0.45 * w5_rem
    score = base_score
    conserve = False
    notes: List[str] = []

    if lt_rem < 15.0:
        conserve = True
        score -= 45.0
        notes.append(f"cuota largo plazo baja ({lt_rem:.1f}%)")
    elif pace_margin < -15.0:
        conserve = True
        score -= min(35.0, abs(pace_margin))
        notes.append(f"consumo por encima del ritmo sostenible ({pace_margin:+.1f} pts)")

    if w5_active and w5_rem < 15.0:
        conserve = True
        penalty = 15.0 if (w5_hours_left is not None and w5_hours_left <= 0.34) else 30.0
        score -= penalty
        notes.append(f"ventana 5h baja ({w5_rem:.1f}%)")

    expiring_bonus = 0.0
    status = "normal"

    if not conserve and lt_rem >= 20.0 and pace_margin >= -10.0:
        if w5_active and w5_hours_left is not None and w5_rem >= 15.0:
            elapsed_frac = clamp(1.0 - (clamp(w5_hours_left, 0.05, 5.0) / 5.0), 0.0, 1.0)
            expiring_bonus = (w5_rem / 100.0) * (elapsed_frac ** 1.3) * 55.0
            score += expiring_bonus
            if expiring_bonus >= 20.0:
                status = "use_first"
                notes.append(
                    f"ventana 5h con {w5_rem:.0f}% libre y reset en {format_duration(w5_hours_left)}"
                )
            elif expiring_bonus >= 5.0:
                notes.append(f"ventana 5h activa ({format_duration(w5_hours_left)} para reset)")
            else:
                notes.append("ventana 5h recien iniciada")
        elif not w5_active:
            score -= 8.0
            notes.append("sin ventana 5h activa (penalizacion -8 para no abrir reloj innecesario)")
    elif conserve:
        status = "conserve"

    if not notes:
        notes.append("cuota saludable")

    return {
        "status": status,
        "score": round(score, 2),
        "base_score": round(base_score, 2),
        "expiring_bonus": round(expiring_bonus, 2),
        "pace_margin": round(pace_margin, 2),
        "reason": "; ".join(notes),
    }


def load_opencode_api_key() -> Tuple[Optional[str], Optional[str]]:
    env_key = os.environ.get("OPENCODE_VERCEL_API_KEY", "").strip()
    if env_key:
        return env_key, "env:OPENCODE_VERCEL_API_KEY"
    cfg_path = Path.home() / ".config" / "opencode" / "opencode.json"
    if not cfg_path.exists():
        return None, None
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        api_key = (
            data.get("provider", {})
            .get("vercel", {})
            .get("options", {})
            .get("apiKey", "")
        )
        if isinstance(api_key, str) and api_key.strip():
            return api_key.strip(), str(cfg_path)
    except Exception:
        return None, None
    return None, None


def fetch_opencode_quota(now: datetime) -> Dict[str, Any]:
    api_key, source = load_opencode_api_key()
    if not api_key:
        return {
            "provider": "opencode",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "Sin API key de Vercel en opencode.json ni OPENCODE_VERCEL_API_KEY",
        }

    req = urllib.request.Request(
        VERCEL_CREDITS_URL,
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {
            "provider": "opencode",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": f"Error HTTP {exc.code} consultando Vercel Token Pass",
        }
    except Exception as exc:
        return {
            "provider": "opencode",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": f"No se pudo consultar Vercel Token Pass ({type(exc).__name__})",
        }

    tp = payload.get("token_pass")
    if not isinstance(tp, dict):
        return {
            "provider": "opencode",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "La respuesta de Vercel no incluye bloque token_pass",
        }

    granted = float(tp.get("granted") or 0.0)
    remaining = float(tp.get("remaining") or 0.0)
    lt_rem_pct = (remaining / granted * 100.0) if granted > 0 else 0.0
    lt_resets_at = parse_iso(tp.get("resets_at"))
    lt_hours_left = (
        (lt_resets_at - now).total_seconds() / 3600.0 if lt_resets_at is not None else None
    )

    window = tp.get("window")
    w5_used_usd: Optional[float] = None
    w5_limit_usd: Optional[float] = None
    w5_resets_at: Optional[datetime] = None
    w5_hours_left: Optional[float] = None
    w5_active = False
    w5_rem_pct = 100.0

    if isinstance(window, dict):
        w5_limit_usd = float(window.get("limit") or 0.0)
        w5_used_usd = float(window.get("used") or 0.0)
        w5_resets_at = parse_iso(window.get("resets_at"))
        if w5_resets_at is not None and w5_resets_at > now:
            w5_active = True
            w5_hours_left = (w5_resets_at - now).total_seconds() / 3600.0
            if w5_limit_usd > 0:
                w5_rem_pct = clamp((1.0 - w5_used_usd / w5_limit_usd) * 100.0, 0.0, 100.0)
            else:
                w5_rem_pct = 100.0
        else:
            w5_active = False
            w5_rem_pct = 100.0

    scoring = score_provider(
        lt_rem_pct=lt_rem_pct,
        lt_hours_left=lt_hours_left,
        lt_period_hours=720.0,
        w5_active=w5_active,
        w5_rem_pct=w5_rem_pct,
        w5_hours_left=w5_hours_left,
    )

    return {
        "provider": "opencode",
        "available": True,
        "source": "vercel_token_pass_api" if source else None,
        "status": scoring["status"],
        "score": scoring["score"],
        "sort_score": scoring["score"],
        "base_score": scoring["base_score"],
        "expiring_bonus": scoring["expiring_bonus"],
        "pace_margin": scoring["pace_margin"],
        "reason": scoring["reason"],
        "long_term": {
            "window": "monthly",
            "remaining_pct": round(lt_rem_pct, 2),
            "resets_at": format_iso(lt_resets_at),
            "hours_left": round(lt_hours_left, 2) if lt_hours_left is not None else None,
            "monthly_remaining_usd": round(remaining, 4),
            "monthly_granted_usd": round(granted, 4),
        },
        "short_term": {
            "window": "5h",
            "active": w5_active,
            "remaining_pct": round(w5_rem_pct, 2),
            "resets_at": format_iso(w5_resets_at),
            "hours_left": round(w5_hours_left, 2) if w5_hours_left is not None else None,
            "window_used_usd": round(w5_used_usd, 4) if w5_used_usd is not None else None,
            "window_limit_usd": round(w5_limit_usd, 4) if w5_limit_usd is not None else None,
        },
    }


def _extract_remaining_pct(bucket: Dict[str, Any]) -> Optional[float]:
    if bucket.get("remaining_fraction") is not None:
        return clamp(float(bucket["remaining_fraction"]) * 100.0, 0.0, 100.0)
    if bucket.get("remainingFraction") is not None:
        return clamp(float(bucket["remainingFraction"]) * 100.0, 0.0, 100.0)
    if bucket.get("remaining_percentage") is not None:
        return clamp(float(bucket["remaining_percentage"]), 0.0, 100.0)
    if bucket.get("remainingPercentage") is not None:
        return clamp(float(bucket["remainingPercentage"]), 0.0, 100.0)
    return None


def parse_antigravity_usage_payload(data: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    """Parsea la salida JSON de 'agy usage --json'."""
    groups = (
        data.get("command", {}).get("data", {}).get("groups")
        or data.get("data", {}).get("groups")
        or data.get("groups")
    )
    if not isinstance(groups, list) or not groups:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "La salida de 'agy usage --json' no contiene grupos de cuota",
        }

    selected = None
    for grp in groups:
        if not isinstance(grp, dict):
            continue
        haystack = f"{grp.get('id', '')} {grp.get('name', '')} {grp.get('description', '')}".lower()
        if "gemini" in haystack:
            selected = grp
            break
    if selected is None:
        selected = groups[0] if isinstance(groups[0], dict) else None
    if selected is None:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "No se encontro un grupo valido en 'agy usage --json'",
        }

    buckets = selected.get("buckets") or []
    b5 = None
    b7 = None
    for b in buckets:
        if not isinstance(b, dict):
            continue
        bwindow = str(b.get("window", "")).lower()
        bid = str(b.get("id", "")).lower()
        bname = str(b.get("name", "")).lower()
        wsec = b.get("window_seconds") or b.get("windowSeconds")
        if (
            bwindow == "5h"
            or bid == "5h"
            or bid.endswith("-5h")
            or "five hour" in bname
            or "5-hour" in bname
            or wsec == 18000
        ):
            b5 = b
        elif (
            bwindow in ("weekly", "7d")
            or bid in ("7d", "weekly")
            or bid.endswith("-weekly")
            or bid.endswith("-7d")
            or "weekly" in bname
            or wsec == 604800
        ):
            b7 = b

    if b5 is None and b7 is None:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "No se reconocieron los buckets de cuota en 'agy usage --json'",
        }

    w5_active = False
    w5_rem_pct = 100.0
    w5_resets_at: Optional[datetime] = None
    w5_hours_left: Optional[float] = None
    if b5 is not None:
        rem = _extract_remaining_pct(b5)
        if rem is not None:
            w5_rem_pct = rem
        raw_reset = b5.get("reset_time") or b5.get("resetTime")
        parsed_reset = parse_iso(raw_reset)
        if parsed_reset is not None and parsed_reset.year >= MIN_VALID_RESET_YEAR and parsed_reset > now:
            w5_active = True
            w5_resets_at = parsed_reset
            w5_hours_left = (parsed_reset - now).total_seconds() / 3600.0

    lt_rem_pct = 100.0
    lt_resets_at: Optional[datetime] = None
    lt_hours_left: Optional[float] = None
    if b7 is not None:
        rem = _extract_remaining_pct(b7)
        if rem is not None:
            lt_rem_pct = rem
        raw_reset = b7.get("reset_time") or b7.get("resetTime")
        parsed_reset = parse_iso(raw_reset)
        if parsed_reset is not None and parsed_reset.year >= MIN_VALID_RESET_YEAR:
            lt_resets_at = parsed_reset
            lt_hours_left = (parsed_reset - now).total_seconds() / 3600.0

    scoring = score_provider(
        lt_rem_pct=lt_rem_pct,
        lt_hours_left=lt_hours_left,
        lt_period_hours=168.0,
        w5_active=w5_active,
        w5_rem_pct=w5_rem_pct,
        w5_hours_left=w5_hours_left,
    )

    return {
        "provider": "antigravity",
        "available": True,
        "source": "agy_usage_json",
        "group_id": selected.get("id") or selected.get("name"),
        "status": scoring["status"],
        "score": scoring["score"],
        "sort_score": scoring["score"],
        "base_score": scoring["base_score"],
        "expiring_bonus": scoring["expiring_bonus"],
        "pace_margin": scoring["pace_margin"],
        "reason": scoring["reason"],
        "long_term": {
            "window": "7d",
            "remaining_pct": round(lt_rem_pct, 2),
            "resets_at": format_iso(lt_resets_at),
            "hours_left": round(lt_hours_left, 2) if lt_hours_left is not None else None,
        },
        "short_term": {
            "window": "5h",
            "active": w5_active,
            "remaining_pct": round(w5_rem_pct, 2),
            "resets_at": format_iso(w5_resets_at),
            "hours_left": round(w5_hours_left, 2) if w5_hours_left is not None else None,
        },
    }


def fetch_antigravity_quota(now: datetime) -> Dict[str, Any]:
    agy_bin = shutil.which("agy")
    if not agy_bin:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "CLI 'agy' no encontrado en PATH",
        }

    try:
        proc = subprocess.run(
            [agy_bin, "usage", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "Timeout ejecutando 'agy usage --json'",
        }
    except Exception as exc:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": f"Error ejecutando 'agy usage --json' ({type(exc).__name__})",
        }

    combined = f"{proc.stdout or ''}\n{proc.stderr or ''}".lower()
    if proc.returncode != 0 or "sign in" in combined or "please login" in combined:
        if "sign in" in combined or "login" in combined:
            reason = "Ejecuta 'agy login' una vez en terminal para activar la lectura en vivo de cuota de Antigravity"
        else:
            reason = f"'agy usage --json' termino con codigo {proc.returncode}"
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": reason,
        }

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "Salida no JSON de 'agy usage --json'",
        }

    if not isinstance(data, dict):
        return {
            "provider": "antigravity",
            "available": False,
            "status": "unavailable",
            "score": None,
            "sort_score": UNAVAILABLE_FALLBACK_SCORE,
            "reason": "Formato JSON inesperado de 'agy usage --json'",
        }

    return parse_antigravity_usage_payload(data, now)


def build_claude_quota(
    now: datetime,
    claude_5h_rem: Optional[float],
    claude_5h_reset_min: Optional[float],
    claude_7d_rem: Optional[float],
) -> Dict[str, Any]:
    if claude_5h_rem is None:
        return {
            "provider": "claude",
            "available": False,
            "status": "reserve",
            "score": None,
            "sort_score": None,
            "reason": (
                "Reserva premium (sin telemetria CLI automatica; usar en Nivel 4, "
                "segunda opinion critica o respaldo si Antigravity/OpenCode estan en conserve/blocked)"
            ),
        }

    w5_hours_left = (claude_5h_reset_min if claude_5h_reset_min is not None else 120.0) / 60.0
    lt_rem_pct = claude_7d_rem if claude_7d_rem is not None else 80.0
    scoring = score_provider(
        lt_rem_pct=lt_rem_pct,
        lt_hours_left=84.0,
        lt_period_hours=168.0,
        w5_active=True,
        w5_rem_pct=claude_5h_rem,
        w5_hours_left=w5_hours_left,
    )
    return {
        "provider": "claude",
        "available": True,
        "source": "manual_override",
        "status": scoring["status"],
        "score": scoring["score"],
        "sort_score": scoring["score"],
        "base_score": scoring["base_score"],
        "expiring_bonus": scoring["expiring_bonus"],
        "pace_margin": scoring["pace_margin"],
        "reason": f"Override manual de cuota Claude; {scoring['reason']}",
        "long_term": {
            "window": "7d",
            "remaining_pct": round(clamp(lt_rem_pct, 0.0, 100.0), 2),
            "resets_at": None,
            "hours_left": 84.0,
        },
        "short_term": {
            "window": "5h",
            "active": True,
            "remaining_pct": round(clamp(claude_5h_rem, 0.0, 100.0), 2),
            "resets_at": None,
            "hours_left": round(w5_hours_left, 2),
        },
    }


def _status_priority(status: str) -> int:
    if status in ("use_first", "normal"):
        return 0
    if status == "unavailable":
        return 1
    if status == "conserve":
        return 2
    if status == "reserve":
        return 3
    return 4


def _rank_candidates(
    providers: Dict[str, Dict[str, Any]],
    allowed: List[str],
) -> List[Dict[str, Any]]:
    items = []
    for name in allowed:
        info = providers.get(name)
        if not info:
            continue
        status = info.get("status", "unavailable")
        sort_score = info.get("sort_score")
        if sort_score is None:
            sort_score = -500.0
        items.append((name, info, _status_priority(status), -float(sort_score)))

    non_blocked = [x for x in items if x[1].get("status") != "blocked"]
    pool = non_blocked if non_blocked else items
    pool.sort(key=lambda x: (x[2], x[3]))
    return [
        {
            "provider": name,
            "status": info.get("status"),
            "score": info.get("score"),
        }
        for name, info, _, _ in pool
    ]


def build_recommendations(providers: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    catalog = {
        "tier_1": {
            "label": "Ligero / mecanico / alto volumen",
            "models": {
                "antigravity": {
                    "tool": "invoke_subagent",
                    "model": "Gemini Hydrogen (Low/Medium) o Gemini Helium (Low) [alias flash_lite/flash]",
                },
                "opencode": {
                    "tool": "delegate_task (providerInstanceId='opencode')",
                    "model": "vercel/deepseek/deepseek-v4.1-flash-1214",
                },
            },
        },
        "tier_2": {
            "label": "Implementacion estandar / tests / refactors medios",
            "models": {
                "antigravity": {
                    "tool": "invoke_subagent",
                    "model": "Gemini Helium (High/XHigh) o Gemini Carbon (Low/Medium)",
                },
                "opencode": {
                    "tool": "delegate_task (providerInstanceId='opencode')",
                    "model": "vercel/zai/glm-5.3 o vercel/amazon/ergo-1.0",
                },
            },
        },
        "tier_3": {
            "label": "Arquitectura / debugging complejo / review profundo (UI/imagenes: SIEMPRE Antigravity)",
            "models": {
                "antigravity": {
                    "tool": "invoke_subagent",
                    "model": "Gemini Neon (Medium/High) o Gemini Carbon (High)",
                },
                "opencode": {
                    "tool": "delegate_task (providerInstanceId='opencode')",
                    "model": "vercel/moonshotai/kimi-k3.1-pro",
                },
                "claude": {
                    "tool": "delegate_task (providerInstanceId='claudeAgent')",
                    "model": "claude-opus-5-6 (effort: medium)",
                },
            },
        },
        "tier_4": {
            "label": "Critico / 2+ fallos previos / segunda opinion independiente",
            "models": {
                "antigravity": {
                    "tool": "invoke_subagent",
                    "model": "Gemini Neon (XHigh)",
                },
                "claude": {
                    "tool": "delegate_task (providerInstanceId='claudeAgent')",
                    "model": "claude-opus-5-6 (effort: high/xhigh)",
                },
            },
        },
    }

    recs: Dict[str, Any] = {}
    for tier, meta in catalog.items():
        allowed = list(meta["models"].keys())
        ranked = _rank_candidates(providers, allowed)

        if tier == "tier_3":
            claude_info = providers.get("claude", {})
            if claude_info.get("status") == "reserve":
                non_claude = [r for r in ranked if r["provider"] != "claude"]
                claude_entry = [r for r in ranked if r["provider"] == "claude"]
                all_stressed = all(
                    r["status"] in ("conserve", "blocked") for r in non_claude
                )
                ranked = (claude_entry + non_claude) if all_stressed else (non_claude + claude_entry)

        enriched = []
        for entry in ranked:
            p = entry["provider"]
            spec = meta["models"][p]
            enriched.append(
                {
                    "provider": p,
                    "status": entry["status"],
                    "score": entry["score"],
                    "tool": spec["tool"],
                    "model": spec["model"],
                }
            )

        recs[tier] = {
            "label": meta["label"],
            "recommended": enriched[0] if enriched else None,
            "ranking": enriched,
        }
        if tier == "tier_4":
            recs[tier]["note"] = (
                "Para segunda opinion independiente sobre trabajo de Neon, priorizar Claude Opus 5.6."
            )
    return recs


def render_pretty(report: Dict[str, Any]) -> str:
    lines = [f"Cuotas de proveedores ({report['checked_at']})", "=" * 54]
    for key in ("opencode", "antigravity", "claude"):
        info = report["providers"][key]
        status = info.get("status")
        score = info.get("score")
        score_str = f"{score:.1f}" if isinstance(score, (int, float)) else "-"
        lines.append(f"[{key}] estado={status} score={score_str}")
        if info.get("available"):
            lt = info.get("long_term", {})
            st = info.get("short_term", {})
            lt_extra = ""
            if "monthly_remaining_usd" in lt:
                lt_extra = f" (${lt['monthly_remaining_usd']:.2f}/${lt['monthly_granted_usd']:.2f})"
            lines.append(
                f"  Largo plazo ({lt.get('window')}): {lt.get('remaining_pct', 0):.1f}% libre{lt_extra}, "
                f"reset en {format_duration(lt.get('hours_left'))}"
            )
            if st.get("active"):
                st_extra = ""
                if st.get("window_used_usd") is not None and st.get("window_limit_usd") is not None:
                    st_extra = f" (${st['window_used_usd']:.3f}/${st['window_limit_usd']:.2f})"
                lines.append(
                    f"  Ventana 5h: {st.get('remaining_pct', 0):.1f}% libre{st_extra}, "
                    f"reset en {format_duration(st.get('hours_left'))}"
                )
            else:
                lines.append("  Ventana 5h: inactiva (sin reloj iniciado)")
        lines.append(f"  Nota: {info.get('reason')}")

    lines.append("")
    lines.append("Recomendacion por nivel:")
    for tier in ("tier_1", "tier_2", "tier_3", "tier_4"):
        rec_block = report["recommended_by_tier"][tier]
        rec = rec_block.get("recommended")
        if rec:
            lines.append(
                f"  {tier} ({rec_block['label']}): {rec['provider']} [{rec['status']}] -> {rec['model']}"
            )
        else:
            lines.append(f"  {tier}: sin candidatos")
        if rec_block.get("note"):
            lines.append(f"    Nota: {rec_block['note']}")
    return "\n".join(lines)


def run_self_test() -> int:
    # 1. Ventana 5h por caducar vence a ventana recien abierta y recibe use_first
    expiring = score_provider(
        lt_rem_pct=80.0,
        lt_hours_left=84.0,
        lt_period_hours=168.0,
        w5_active=True,
        w5_rem_pct=70.0,
        w5_hours_left=0.5,
    )
    fresh = score_provider(
        lt_rem_pct=80.0,
        lt_hours_left=84.0,
        lt_period_hours=168.0,
        w5_active=True,
        w5_rem_pct=90.0,
        w5_hours_left=4.5,
    )
    assert expiring["status"] == "use_first", f"Esperado use_first, got {expiring}"
    assert expiring["score"] > fresh["score"], f"Esperado expiring > fresh: {expiring} vs {fresh}"

    # 2. Cuota semanal ajustada suprime bonus y marca conserve
    tight = score_provider(
        lt_rem_pct=12.0,
        lt_hours_left=96.0,
        lt_period_hours=168.0,
        w5_active=True,
        w5_rem_pct=80.0,
        w5_hours_left=0.5,
    )
    assert tight["status"] == "conserve", f"Esperado conserve, got {tight}"
    assert tight["expiring_bonus"] == 0.0, f"Esperado bonus 0, got {tight}"
    assert fresh["score"] > tight["score"], f"Esperado healthy > tight: {fresh} vs {tight}"

    # 3. Piso de seguridad <= 5% bloquea proveedor
    blocked = score_provider(
        lt_rem_pct=4.5,
        lt_hours_left=48.0,
        lt_period_hours=168.0,
        w5_active=True,
        w5_rem_pct=80.0,
        w5_hours_left=2.0,
    )
    assert blocked["status"] == "blocked", f"Esperado blocked, got {blocked}"
    blocked_w5 = score_provider(
        lt_rem_pct=80.0,
        lt_hours_left=84.0,
        lt_period_hours=168.0,
        w5_active=True,
        w5_rem_pct=5.0,
        w5_hours_left=1.0,
    )
    assert blocked_w5["status"] == "blocked", f"Esperado blocked por 5h, got {blocked_w5}"

    # 4. Parser de Antigravity detecta gemini-model-group y epoch 1970 como 5h inactiva
    now = datetime(2026, 12, 27, 13, 0, 0, tzinfo=timezone.utc)
    sample_agy = {
        "status": "SUCCESS",
        "command": {
            "name": "usage",
            "data": {
                "groups": [
                    {
                        "id": "claude-gpt-model-group",
                        "description": "Claude & GPT",
                        "buckets": [
                            {"id": "5h", "remaining_fraction": 0.5, "reset_time": "2026-12-27T15:00:00Z"},
                            {"id": "7d", "remaining_fraction": 0.5, "reset_time": "2027-01-01T00:00:00Z"},
                        ],
                    },
                    {
                        "id": "gemini-model-group",
                        "description": "Gemini Model Group Quota",
                        "buckets": [
                            {"id": "5h", "window_seconds": 18000, "remaining_fraction": 1.0, "reset_time": "1970-01-01T00:00:00Z"},
                            {"id": "7d", "window_seconds": 604800, "remaining_fraction": 0.85, "reset_time": "2026-12-31T13:00:00Z"},
                        ],
                    },
                ]
            },
        },
    }
    parsed_agy = parse_antigravity_usage_payload(sample_agy, now)
    assert parsed_agy["available"] is True
    assert parsed_agy["group_id"] == "gemini-model-group"
    assert parsed_agy["short_term"]["active"] is False
    assert parsed_agy["long_term"]["remaining_pct"] == 85.0

    # 5. Antigravity no disponible queda por debajo de OpenCode sano y por encima de conserve/blocked
    providers_test = {
        "opencode": {"provider": "opencode", "status": "normal", "score": 80.0, "sort_score": 80.0},
        "antigravity": {"provider": "antigravity", "status": "unavailable", "score": None, "sort_score": UNAVAILABLE_FALLBACK_SCORE},
        "claude": build_claude_quota(now, None, None, None),
    }
    ranked_t1 = _rank_candidates(providers_test, ["antigravity", "opencode"])
    assert [r["provider"] for r in ranked_t1] == ["opencode", "antigravity"], ranked_t1

    providers_test["opencode"] = {"provider": "opencode", "status": "conserve", "score": 10.0, "sort_score": 10.0}
    ranked_t1_conserve = _rank_candidates(providers_test, ["antigravity", "opencode"])
    assert [r["provider"] for r in ranked_t1_conserve] == ["antigravity", "opencode"], ranked_t1_conserve

    # 6. Claude por defecto reserve y override manual lo promueve a use_first
    claude_default = build_claude_quota(now, None, None, None)
    assert claude_default["status"] == "reserve", claude_default
    claude_override = build_claude_quota(now, 75.0, 30.0, 80.0)
    assert claude_override["status"] == "use_first", claude_override

    # 7. Esquema real de 'agy usage --json' (name + window + id gemini-*) y fallo explicito si no reconoce buckets
    real_agy = {
        "status": "SUCCESS",
        "command": {
            "name": "usage",
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "description": "Models within this group: Gemini Neon, Gemini Carbon, Gemini Helium, Gemini Hydrogen, Orchestrator (Neon), Orchestrator (Carbon)",
                        "buckets": [
                            {
                                "id": "gemini-weekly",
                                "name": "Weekly Limit Remaining",
                                "window": "weekly",
                                "remaining_fraction": 0.9147,
                                "reset_time": "2026-12-30T20:31:59Z",
                            },
                            {
                                "id": "gemini-5h",
                                "name": "Five Hour Limit Remaining",
                                "window": "5h",
                                "remaining_fraction": 0.6739,
                                "reset_time": "2026-12-27T18:08:12Z",
                            },
                        ],
                    },
                    {
                        "name": "Claude and GPT models",
                        "description": "Models within this group: Claude Opus 5.5, Claude Sonnet 5.5",
                        "buckets": [
                            {"id": "3p-weekly", "name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": 1},
                            {"id": "3p-5h", "name": "Five Hour Limit Remaining", "window": "5h", "remaining_fraction": 1},
                        ],
                    },
                ]
            },
        },
    }
    parsed_real = parse_antigravity_usage_payload(real_agy, now)
    assert parsed_real["available"] is True, parsed_real
    assert parsed_real["group_id"] == "Gemini Models", parsed_real
    assert parsed_real["short_term"]["active"] is True, parsed_real
    assert round(parsed_real["short_term"]["remaining_pct"], 1) == 67.4, parsed_real
    assert round(parsed_real["long_term"]["remaining_pct"], 1) == 91.5, parsed_real

    unknown_agy = {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "buckets": [{"id": "custom-bucket", "remaining_fraction": 0.5}],
                    }
                ]
            }
        }
    }
    parsed_unknown = parse_antigravity_usage_payload(unknown_agy, now)
    assert parsed_unknown["available"] is False, parsed_unknown

    print("SELF-TEST OK: 7/7 pruebas superadas.")
    return 0


def main() -> int:
    configure_utf8_stdout()
    parser = argparse.ArgumentParser(description="Consulta cuotas y recomienda proveedor por tier.")
    parser.add_argument("--pretty", action="store_true", help="Salida legible en espanol.")
    parser.add_argument("--claude-5h-rem", type=float, default=None, help="Override manual: %% libre en ventana 5h de Claude.")
    parser.add_argument("--claude-5h-reset-min", type=float, default=None, help="Override manual: minutos hasta reset 5h de Claude.")
    parser.add_argument("--claude-7d-rem", type=float, default=None, help="Override manual: %% libre en ventana 7d de Claude.")
    parser.add_argument("--self-test", action="store_true", help="Ejecuta pruebas unitarias internas.")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    now = datetime.now(timezone.utc)
    providers = {
        "opencode": fetch_opencode_quota(now),
        "antigravity": fetch_antigravity_quota(now),
        "claude": build_claude_quota(
            now,
            args.claude_5h_rem,
            args.claude_5h_reset_min,
            args.claude_7d_rem,
        ),
    }
    report = {
        "checked_at": format_iso(now),
        "providers": providers,
        "recommended_by_tier": build_recommendations(providers),
    }

    if args.pretty:
        print(render_pretty(report))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
