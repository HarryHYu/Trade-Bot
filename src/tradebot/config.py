from __future__ import annotations

import copy
import logging
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///data/tradebot.db"
    timezone: str = "Australia/Sydney"

    # Claude: comma-separated keys, one per Console org. Rotated by month-to-date spend.
    anthropic_api_keys: str = ""
    anthropic_workspace_id: str = ""   # one workspace id for all keys (organisation-scoped keys need one)
    anthropic_workspace_ids: str = ""  # or one per key, comma-separated, same order as ANTHROPIC_API_KEYS
    monthly_credit_usd_per_key: float = 200.0
    anthropic_key_credits_usd: str = ""  # per-key credit, comma-separated in key order, e.g. "350,200"
    # Hard ceiling on total API spend per calendar month, credits plus paid. Raise it when you want.
    monthly_spend_cap_usd: float = 600.0
    triage_model: str = "claude-haiku-5-5"
    research_model: str = "claude-opus-5-5"
    prediction_model: str = "claude-opus-5-5"
    reader_model: str = "claude-opus-5-6"    # the model the December 2026 replay was run with, so live reads match the test
    research_effort: str = "high"
    max_research_per_day: int = 8
    # Multi-agent diligence on any thesis that clears the first pass
    diligence_model: str = "claude-sonnet-5-5"
    verifier_model: str = "claude-sonnet-5-5"
    judge_model: str = "claude-opus-5-5"
    diligence_effort: str = "high"
    max_diligence_per_day: int = 2  # ~$10 per full run (8 agents + verifier + judge); 2/day is ~$600/month

    # Broker (Alpaca). Paper by default; live requires ALPACA_PAPER=false AND TRADING_LIVE_CONFIRM=yes.
    broker: str = "sim"              # sim = built-in paper simulator; alpaca = Alpaca (needs keys)
    sim_starting_cash: float = 10000.0
    alpaca_key_id: str = ""
    alpaca_secret_key: str = ""
    alpaca_paper: bool = True
    trading_live_confirm: str = ""

    # Approval: manual = every trade needs a tap; threshold = auto under auto_approve_max_usd; auto = no taps.
    approval_mode: str = "manual"
    auto_approve_max_usd: float = 0.0
    proposal_ttl_minutes: int = 240

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""  # your DM id, or a group id (topics are created automatically)
    telegram_allowed_user_ids: str = ""  # comma-separated; empty = anyone in the chat
    chat_model: str = "claude-sonnet-5-5"
    chat_effort: str = "medium"
    # Which token-spending jobs run (the API does all research and trade calls)...
    enabled_jobs: str = "triage,inbox,direct,explore,evaluate,research,fast,earnings"
    # Reflection and tuning happen in Claude Code review sessions (Ultra plan) from the daily export, not on the API.
    # Add "reviews" (API post-mortems + weekly review) or "digest" (Sonnet to-do list) to switch those back on.
    evaluator_model: str = "claude-sonnet-5-5"
    paper_autotrade: bool = True          # with the built-in simulator, proposals are approved automatically
    ledger_dir: Path = Path("ledger")     # the server keeps its live ledger in data/ledger
    collator_model: str = "claude-sonnet-5-5"
    # Exploration swarm: Sonnet picks angles, many Haiku explorers dig. Paced to spend this much a month.
    director_model: str = "claude-sonnet-5-5"
    explorer_model: str = "claude-haiku-5-5"
    pipeline_budget_usd_month: float = 0.0   # 0 = auto: all monthly key credit minus the reserve below
    pipeline_reserve_usd: float = 15.0      # kept back for Telegram chat and the emergency lane
    explorer_concurrency: int = 6
    explorer_max_turns: int = 30
    explorer_web_searches: int = 4
    missions_per_direction: int = 12
    github_feed_token: str = ""
    github_feed_repo: str = "HarryHYu/Trade-Bot"

    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "tradebot/0.1 (research bot)"
    youtube_api_key: str = ""
    finnhub_api_key: str = ""
    sec_user_agent: str = "tradebot research admin@example.com"

    heartbeat_url: str = ""  # e.g. a healthchecks.io ping URL

    knowledge_dir: Path = Path("knowledge")
    notes_dir: Path = Path("data/notes")        # what the bot itself writes down; never in the git checkout, where it would block the updates
    config_dir: Path = Path("config")

    def job_on(self, name: str) -> bool:
        return name in {j.strip() for j in self.enabled_jobs.split(",")}

    @property
    def api_keys(self) -> list[str]:
        return [k.strip() for k in self.anthropic_api_keys.split(",") if k.strip()]

    def credit_for(self, index: int) -> float:
        vals = [v.strip() for v in self.anthropic_key_credits_usd.split(",") if v.strip()]
        try:
            return float(vals[index]) if index < len(vals) else self.monthly_credit_usd_per_key
        except ValueError:
            return self.monthly_credit_usd_per_key

    @property
    def pipeline_budget(self) -> float:
        if self.pipeline_budget_usd_month > 0:
            return self.pipeline_budget_usd_month
        credit = sum(self.credit_for(i) for i in range(max(len(self.api_keys), 1)))
        return max(min(credit, self.monthly_spend_cap_usd) - self.pipeline_reserve_usd, 0.0)

    def workspace_for(self, index: int) -> str:
        # Positions matter: ",wrkspc_B" means key 1 needs no workspace header and key 2 uses wrkspc_B.
        ids = [w.strip() for w in self.anthropic_workspace_ids.split(",")] if self.anthropic_workspace_ids else []
        return (ids[index] if index < len(ids) else "") or self.anthropic_workspace_id

    @property
    def is_live(self) -> bool:
        return (not self.alpaca_paper) and self.trading_live_confirm.lower() == "yes"


# Settings the owner can change from Telegram. Secrets are set with /setkey (message deleted, never sent to Claude).
SECRET_SETTINGS = {"anthropic_api_keys", "alpaca_key_id", "alpaca_secret_key", "reddit_client_id",
                   "reddit_client_secret", "youtube_api_key", "finnhub_api_key", "heartbeat_url",
                   "github_feed_token"}
EDITABLE_SETTINGS = {"monthly_spend_cap_usd", "monthly_credit_usd_per_key", "max_diligence_per_day",
                     "max_research_per_day", "approval_mode", "auto_approve_max_usd", "proposal_ttl_minutes",
                     "research_effort", "diligence_effort", "chat_effort", "triage_model", "research_model",
                     "prediction_model", "diligence_model", "verifier_model", "judge_model", "chat_model",
                     "sec_user_agent", "reddit_user_agent", "anthropic_workspace_id",
                     "anthropic_workspace_ids", "anthropic_key_credits_usd", "broker", "sim_starting_cash",
                     "enabled_jobs", "collator_model", "evaluator_model", "paper_autotrade", "director_model", "explorer_model",
                     "pipeline_budget_usd_month", "pipeline_reserve_usd", "explorer_concurrency", "explorer_max_turns",
                     "explorer_web_searches", "missions_per_direction"}
CHOICES = {"broker": ("sim", "alpaca"), "approval_mode": ("manual", "threshold", "auto")}
# Never changeable from chat: telegram_* (would cut the connection), alpaca_paper/trading_live_confirm (live trading).
OVERRIDES_FILE = Path("data/settings_overrides.json")


def _read_json(path: Path) -> dict[str, Any]:
    import json
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except Exception:
        log.exception("%s cannot be read", path)
        return {}


def _write_json(path: Path, data: Any) -> None:
    """In one step: a full disk half way must not cost what was there before. These files hold the keys."""
    import json
    import os
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")      # its own: two threads may save the same file at once
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(json.dumps(data, indent=1, default=str))
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _overrides() -> dict[str, Any]:
    return _read_json(OVERRIDES_FILE)


@lru_cache
def get_settings() -> Settings:
    """.env values, with anything the owner changed from Telegram layered on top."""
    return Settings(**_overrides())


def set_override(name: str, value: Any) -> Any:
    """Validate and persist one setting, then reload everything that depends on it. Returns the parsed value."""
    name = name.lower()
    if name not in SECRET_SETTINGS | EDITABLE_SETTINGS:
        raise ValueError(f"{name} cannot be changed from Telegram")
    if name in CHOICES:
        value = str(value).strip().lower()
        if value not in CHOICES[name]:
            raise ValueError(f"must be one of {', '.join(CHOICES[name])}")
    with _setting:                  # one after the other, or the second change writes the first one away
        return _set_override(name, value)


_setting = threading.Lock()


def _set_override(name: str, value: Any) -> Any:
    data = _overrides()
    if not data and OVERRIDES_FILE.exists() and OVERRIDES_FILE.read_text().strip() not in ("", "{}"):
        raise ValueError(f"{OVERRIDES_FILE} is there but cannot be read; writing it now would lose the keys in it")
    data[name] = value
    changed = Settings(**data)
    parsed = getattr(changed, name)  # raises if the value is invalid
    if name == "broker" and parsed == "alpaca" and not (changed.alpaca_key_id and changed.alpaca_secret_key):
        raise ValueError("Alpaca needs ALPACA_KEY_ID and ALPACA_SECRET_KEY first")
    _write_json(OVERRIDES_FILE, data)
    get_settings.cache_clear()
    try:
        from . import llm
        llm._claude = None  # rebuild API clients with new keys or models
    except Exception:
        pass
    return parsed


def load_yaml(name: str, settings: Settings | None = None) -> dict[str, Any]:
    """The file in config/, with what the owner changed in Chat on top. A file that does not parse (a botched update leaves its marks in it) must
    not switch off the stops: the last good copy is used and `broken_yaml` says so."""
    s = settings or get_settings()
    path = s.config_dir / name
    if not path.exists():
        return {}
    kept = OVERRIDES_FILE.parent / "last_good" / f"{name}.json"
    try:
        st = path.stat()
        mark = (st.st_mtime_ns, st.st_size, st.st_ino)
        was, data = _parsed.get(str(path), (None, None))
        if was != mark or time.time() - st.st_mtime < 2:        # parsing flow.yaml takes 10 to 40 ms, and a card asked for it up to six times. Two changes within one tick of the disk's clock look alike: a file that young is read afresh
            data = yaml.safe_load(path.read_text()) or {}
        if not isinstance(data, dict):
            raise ValueError("not a list of settings")
        _parsed[str(path)] = (mark, data)
        broken_yaml.pop(name, None)
        if _good.get(str(path)) != data:
            _good[str(path)] = data
            try:
                _write_json(kept, data)
            except OSError:
                log.exception("could not keep a copy of %s", name)
    except (yaml.YAMLError, ValueError) as e:
        broken_yaml[name] = str(e)[:200]
        data = _good.get(str(path)) or _read_json(kept)
        if not data:
            raise
    data = copy.deepcopy(data)
    for k, v in yaml_overrides().get(name.removesuffix(".yaml"), {}).items():
        data[k] = data[k] | v if isinstance(v, dict) and isinstance(data.get(k), dict) else v
    return data


_good: dict[str, dict[str, Any]] = {}
_parsed: dict[str, tuple[Any, dict[str, Any]]] = {}         # file: (its time, size and number, what it says); nobody outside load_yaml gets hold of it, each caller has a copy
broken_yaml: dict[str, str] = {}


def yaml_overrides() -> dict[str, dict[str, Any]]:
    """Rules changed in Chat: {"risk": {key: value}, "strategy": {...}}. Kept outside the git checkout."""
    return _read_json(OVERRIDES_FILE.parent / "rule_overrides.json")


def same_kind(old: Any, new: Any) -> Any:
    """The new value as the kind of thing the old one was, or an error. A number that arrived as text would stop every stop."""
    if isinstance(old, bool) or isinstance(new, bool):
        if isinstance(old, bool) and isinstance(new, bool):
            return new
        if isinstance(old, bool) and str(new).strip().lower() in ("true", "false"):
            return str(new).strip().lower() == "true"
        raise ValueError(f"must be true or false, like {old}" if isinstance(old, bool) else f"must be like {old}")
    if isinstance(old, dict) and isinstance(new, dict):
        return {k: same_kind(old[k], v) if old.get(k) is not None else v for k, v in new.items()}
    if isinstance(old, (int, float)):
        v = float(new)
        if v != v or abs(v) == float("inf") or (old >= 0 > v):
            raise ValueError(f"must be a number like {old}")
        return int(v) if isinstance(old, int) and v == int(v) else v
    if old is not None and not isinstance(new, type(old)):
        raise ValueError(f"must be like {old}")
    return new


def set_rule(target: str, key: str, value: Any) -> tuple[Any, Any]:
    """Change one value of risk.yaml or strategy.yaml for this server. Returns (old, new)."""
    cur = load_yaml(f"{target}.yaml")
    if target not in ("risk", "strategy") or key not in cur:
        raise ValueError(f"unknown: {target}.{key}")
    new = same_kind(cur[key], value)
    all_ = yaml_overrides()
    if isinstance(new, dict):                    # of a whole section only what differs, so that later updates of the rest still arrive
        before = all_.get(target, {}).get(key, {})
        new = before | {k: v for k, v in new.items() if k not in cur[key] or cur[key][k] != v}
    all_[target] = all_.get(target, {}) | {key: new}
    _write_json(OVERRIDES_FILE.parent / "rule_overrides.json", all_)
    return cur[key], new
