"""The knowledge base: plain markdown. Types hold the frameworks and lessons that generalise; securities hold their own profile, situation and
lessons. Nothing is overwritten: entries are appended with a date and a reason.
Two places: knowledge/ comes from the repository and is only read here (written by the review sessions, versioned by git); what the bot itself
writes goes to data/notes/, laid out the same way. It used to write into knowledge/ too: the first file changed on both sides would have stopped
every later update of the server, without a word."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from .config import get_settings, load_yaml

SECTIONS = {"situation": "situation.md", "lesson": "lessons.md", "profile": "profile.md"}


def _root() -> Path:
    return get_settings().knowledge_dir


def _own() -> Path:
    return get_settings().notes_dir


def ensure_security(ticker: str, security_type: str) -> Path:
    """New security: copy its type's profile template into its own folder."""
    root, tk = _root(), ticker.upper()
    sec = _own() / "securities" / tk
    if not sec.exists():
        sec.mkdir(parents=True)
        tmpl = root / "types" / security_type / "profile-template.md"
        if not tmpl.exists():
            tmpl = root / "types" / "_default" / "profile-template.md"
        body = tmpl.read_text() if tmpl.exists() else "# Profile\n"
        if not (root / "securities" / tk / "profile.md").exists():
            (sec / "profile.md").write_text(body.replace("{{TICKER}}", tk).replace("{{TYPE}}", security_type))
        (sec / "situation.md").write_text(f"# {tk} situation\nForces currently acting on the company.\n\n")
        (sec / "lessons.md").write_text(f"# {tk} lessons\n\n")
        (sec / "type").write_text(security_type)
    return sec


def append_lesson(ticker: str, security_type: str, section: str, text: str, why: str = "") -> None:
    sec = ensure_security(ticker, security_type)
    stamp = dt.date.today().isoformat()
    with (sec / SECTIONS[section]).open("a") as f:
        f.write(f"- [{stamp}] {text}" + (f"  \n  why: {why}" if why else "") + "\n")


def append_type_briefing(security_type: str, finding: str, why: str, evidence: str) -> None:
    d = _own() / "types" / security_type
    d.mkdir(parents=True, exist_ok=True)
    with (d / "briefing.md").open("a") as f:
        f.write(f"\n## [{dt.date.today().isoformat()}] {finding}\nwhy: {why}\nevidence: {evidence}\n")


def _both(rel: str, n: int = 6000) -> str:
    """The end of the repository's file and of the bot's own of the same name."""
    return "\n".join(p.read_text()[-n:] for p in (_root() / rel, _own() / rel) if p.exists())


def profile_context(ticker: str) -> str:
    sec = f"securities/{ticker.upper()}"
    parts = [t for name in ("profile.md", "situation.md", "lessons.md", "review.md") if (t := _both(f"{sec}/{name}"))]
    if not parts:
        return f"(No profile yet for {ticker.upper()}.)"
    kind = (_both(f"{sec}/type").split() or ["_default"])[-1]
    if brief := _both(f"types/{kind}/briefing.md"):
        parts.append(f"TYPE BRIEFING ({kind}):\n" + brief)
    return "\n\n".join(parts)


SURE = {"solid": "tested twice", "leaning": "not proven", "nothing": "no effect", "against": "the popular belief is wrong"}


def counted() -> str:
    """Every kind of event this desk has counted over years, one line each. A reader who has the number in front of it need not guess how often such a story moved a share.
    Until 28 December 2026 these numbers lay in long reports and, apart from a few warnings, no prompt showed them. Empty when there is no such file.
    The scouts do not get it: they are to find what nobody has counted yet."""
    file = load_yaml("counted.yaml")
    rows = [r for r in (file.get("counted") or []) if isinstance(r, dict) and r.get("event") and r.get("then")]
    if not rows:
        return ""
    one = lambda text: " ".join(str(text).split())
    many = lambda r: f"{r['n']} cases, " if r.get("n") else ""
    line = lambda i, r: f"{i}. {one(r['event'])} -> {one(r['then'])} [{many(r)}{SURE.get(str(r.get('sure')), 'not proven')}]"
    return ("WHAT WE COUNTED (our own tests on past years; the share against similar shares, from the moment one could act). An event has to fit the line in kind, size of company and "
            "daily swing, not only sound like it. A line gives the usual case: say what is different this time if you go against it."
            + "".join(f" {one(t)}" for t in file.get("in_short") or []) + "\n" + "\n".join(line(i, r) for i, r in enumerate(rows, 1)))


def with_counts(system: str) -> str:
    return f"{system}\n\n{table}" if (table := counted()) else system