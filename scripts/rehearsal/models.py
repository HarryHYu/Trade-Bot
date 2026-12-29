"""Invented model answers that keep to the form: random, now and then with holes, an error, or a case left out. Costs are booked, so that the budget works too."""
import os, random, re, datetime as dt, collections, threading, json
rnd = random.Random(int(os.environ.get("SEED", 7))); LOCK = threading.RLock(); asked = collections.Counter(); seen = collections.defaultdict(list)
UNI = ["ZZA", "ZZB", "WULF", "IONS", "CCOI", "NEWS", "SPDV", "FLO", "MIDC", "LRGE", "TINY", "ODDL", "BRDG", "7203.T", "BP.L", "2513.HK", "S.TO", "", "NONEX"]
PRICE = {"reader_card": .035, "reader_": .02, "evaluate": .04, "research": 1.1, "explore": .02, "dossier": .003, "triage": .0004, "direct": .05, "plain": .001, "reader_choice": .05}
now = lambda: dt.datetime.now(dt.UTC)
WHAT = ["The plant in Halle stops work until 2027-01-19 after the inspectors' visit of 12 December.", "A customer that is 34% of sales ends its contract on 2027-01-15.", "The ministry signs the order for $140 million on 2027-01-08.",
        "The bank releases 12 million locked shares on 2027-01-11.", "It rises by 5%.", "nothing is announced", "The recall covers 92,000 cars, filed on 2026-12-28."]
def words(name, desc=""):
    n = name.lower(); d = (now() + dt.timedelta(days=rnd.randint(-20, 40))).date()
    if "ticker" in n or n == "symbol": return rnd.choice(UNI)
    if "source" in n or "url" in n: return rnd.choice([f"https://www.example.com/{rnd.randint(1, 999)}", "not found", ""])
    if n in ("by_date", "by", "date", "day", "seen", "deadline", "until") or n.endswith("_date"): return rnd.choice([str(d), str(d), str(d), "soon", ""])
    if n == "settles": return rnd.choice([f"{d}: the vote", "none known", ""])
    if n == "size": return rnd.choice(["$140 million, 12% of sales, https://www.example.com/s", "NOT FOUND", "large"])
    if n == "stop_fact": return rnd.choice([f"the price rose 14% since {d}", "", "only 0.4% of sales of $2,300 million"])
    return rnd.choice(WHAT) + f" ({rnd.randint(1, 10**6)})"
def make(sch, defs, name="", depth=0, ids=None):
    if "$ref" in sch: return make(defs[sch["$ref"].split("/")[-1]], defs, name, depth, ids)
    if "allOf" in sch: return make(sch["allOf"][0], defs, name, depth, ids)
    if "anyOf" in sch: return make(rnd.choice(sch["anyOf"]), defs, name, depth, ids)
    if "const" in sch: return sch["const"]
    if "enum" in sch: return rnd.choice(sch["enum"])
    t = sch.get("type")
    if t == "object" or "properties" in sch: return {k: make(v, defs, k, depth + 1, ids) for k, v in sch.get("properties", {}).items()}
    if t == "array": return [make(sch.get("items", {}), defs, name, depth + 1, ids) for _ in range(rnd.randint(0, 3))]
    if t == "boolean": return rnd.random() < .6
    if t in ("integer", "number"):
        lo, hi = sch.get("minimum", 0), sch.get("maximum", 1 if name.startswith("p_") or "prob" in name else 10)
        x = rnd.uniform(lo, hi); return round(x) if t == "integer" else round(x, 2)
    if t == "null": return None
    return words(name)
class Boom(Exception): pass
def book(purpose, model):
    from tradebot import db
    c = next((v for k, v in PRICE.items() if purpose.startswith(k)), .005)
    asked[purpose] += 1
    with db.session() as s: s.add(db.ApiUsage(key_index=0, model=model or "x", purpose=purpose[:48], cost_usd=c, input_tokens=1000, output_tokens=100))
def parse(purpose, model, system, user, schema, effort=None, max_tokens=16000):
    import anthropic
    anthropic.transform_schema(schema.model_json_schema())            # the real one must be able to send it
    with LOCK:
        book(purpose, model)
        if rnd.random() < .04: raise Boom(f"invented failure of {purpose}")
        seen[purpose][2:] = [(system, user)] if len(seen[purpose]) > 1 else []; len(seen[purpose]) < 2 and seen[purpose].append((system, user))      # the first two and the last
        js = schema.model_json_schema(); a = make(js, js.get("$defs", {}))
        if purpose.startswith("reader_card") or purpose in ("reader_a", "reader_b"):
            ids = list(dict.fromkeys(re.findall(r"^CASE ([CR]\d+)", user, re.M))); one = js["$defs"][js["properties"]["cases"]["items"]["$ref"].split("/")[-1]]
            out = []
            for i in ids:
                if rnd.random() < .05: continue
                g = random.Random(i + str(now().date()))              # both readers mostly see the same side
                r = make(one, js["$defs"]); r["id"] = i; r["direction"] = g.choice(["long", "short"]) if rnd.random() < .85 else rnd.choice(["long", "short"])
                go = g.random() < .7 if rnd.random() < .9 else rnd.random() < .5
                r["trade"] = go; r["p_beat_5d"] = round(rnd.uniform(.53, .68) if go else rnd.uniform(.4, .56), 2); r["exp_move_5d_pct"] = round(rnd.uniform(1, 14), 1); r["horizon_sessions"] = rnd.randint(3, 15)
                r["should_happen"] = rnd.choice(WHAT[:4] * 4 + WHAT[4:]); r["by_date"] = str((now() + dt.timedelta(days=rnd.randint(3, 38))).date()) if rnd.random() < .93 else "2028-01-01"
                r["reason_fails_if"] = "The inspectors let the plant open again before 2027-01-10."
                if "stop_kind" in r: r["stop_kind"] = "none" if go else rnd.choice(["odds", "too_small", "moved", "covered"]); r["stop_fact"] = "" if go else "only 0.4% of sales of $2,300 million on 2026-12-20"
                out.append(r)
            a = {"cases": out}
        elif purpose == "earnings_extract":
            up = rnd.random() < .5
            a |= {"stance": rnd.choice(["beat", "miss"] * 4 + ["no_view"]), "expected_reaction_pct": round(rnd.uniform(4, 30) * (1 if up else -1), 1), "confidence": round(rnd.uniform(.58, .9), 2), "eps_mid": 1.2 if up else .8, "eps_consensus": 1.0}
            for x in a["checks"]: x["verdict"] = "pass"
        elif purpose == "reader_choice":
            ids = [int(x) for x in re.findall(r"^CARD (\d+)", user, re.M)]; rnd.shuffle(ids); a = {"order": ids[:rnd.randint(0, len(ids))] + [999999]}
        elif purpose in ("evaluate", "evaluate_emergency"):
            leads = [int(x) for x in re.findall(r"lead#(\d+)", user)] or [0]
            for v in a.values():
                for x in v if isinstance(v, list) else []:
                    if isinstance(x, dict):
                        for k in x:
                            if k == "from_leads": x[k] = rnd.sample(leads, min(len(leads), rnd.randint(0, 2)))
                            if k in ("from_lead", "lead_id"): x[k] = rnd.choice(leads)
                            if k == "tickers": x[k] = [rnd.choice(UNI[:13])]
        return schema.model_validate(a)
def agent(purpose, model, system, user, tools=None, run_tool=None, **k):
    with LOCK:
        book(purpose, model)
        if rnd.random() < .05: raise Boom(f"invented failure of {purpose}")
        seen[purpose][2:] = [(system, user)] if len(seen[purpose]) > 1 else []; len(seen[purpose]) < 2 and seen[purpose].append((system, user))      # the first two and the last
        return " ".join(rnd.choice(WHAT) for _ in range(5)) + f" Source https://www.example.com/{rnd.randint(1, 999)}"
def research(purpose, model, system, user, **k): return agent(purpose, model, system, user)
text = agent
