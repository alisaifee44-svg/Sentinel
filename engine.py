"""Repeatable checkout traffic for the Sentinel training lab."""
from math import sin, cos

BASE = dict(ms=80, limit=4, rps=40)
SCENARIOS = [BASE | patch for patch in (dict(ms=250), dict(limit=2), dict(rps=80))]
FIXES = [dict(ms=80), dict(limit=8), dict(limit=4), dict(rps=40)]
LABELS = ["Speed up database queries to 80 ms", "Allow 8 connections at once",
          "Restore the original 4 connections", "Reduce traffic to 40 requests/sec"]


def simulate(config):
    free = [0.0] * 12
    errors, rates, events = [], [], []
    for second in range(30):
        active = BASE if second < 10 else config
        n = active["rps"]
        duration = active["ms"] * (1 + .16*sin(second*2.33) + .09*cos(second*1.3))
        lost = 0
        for k in range(n):
            at = second*1000 + k*1000/n
            slot = min(range(active["limit"]), key=free.__getitem__)
            if free[slot] - at > 100:
                lost += 1
                if len(events) < 2:
                    events.append([f"{at/1000:.3f}", "ERROR", "Pool wait exceeded 100 ms"])
            else:
                free[slot] = max(at, free[slot]) + duration
        errors.append(lost)
        rates.append(lost/n)
    failed, total = sum(errors[10:]), config["rps"]*20
    return dict(errors=errors, bins=rates, events=events, failed=failed,
                count=total, pct=100*failed/total)


def investigate(index, with_plan=True):
    config = SCENARIOS[index]
    changed = next(k for k in BASE if BASE[k] != config[k])
    trials = [simulate(config | patch) for patch in FIXES]
    # Retain the incident workload when choosing a fix. Prefer reversing the change.
    eligible = [i for i,t in enumerate(trials) if t["pct"] < 1
                and t["count"] == config["rps"]*20]
    best = min(eligible, key=lambda i: (FIXES[i].get(changed) != BASE[changed], trials[i]["pct"]))
    return dict(changed=changed, recommended=best, trials=trials,
                capacity=config["limit"]*1000/config["ms"],
                plan=stress_plan(index, best) if with_plan else None)


def replay(index, config):
    a = simulate(config)
    baseline = SCENARIOS[index]
    label = next((name for patch,name in zip(FIXES,LABELS)
                  if baseline | patch == config and patch.items() <= config.items()
                  and config != baseline), None)
    label = label or "{limit} connections, {ms} ms queries, {rps} requests/s".format(**config)
    ok = a["pct"] < 1
    detail = (f"{simulate(baseline)['pct']:.2f}% to {a['pct']:.2f}% errors / "
              f"{a['failed']} of {a['count']} timed out.")
    if config["rps"] != baseline["rps"]:
        detail += " Tested at a different request rate."
    return {"params":config, "pass":ok, "status":"Passed in simulation" if ok else "Above target",
            "fix":label, "detail":detail, **{k:a[k] for k in ("count","failed","pct")}}


def stress_plan(index, preset=None):
    """Search bounded pool sizes after restoring nominal query duration.

    No capacity reduction or production changes. Test each load independently.
    """
    incident = SCENARIOS[index]
    loads = [incident["rps"]*n//4 for n in (4,5,6)]
    first = investigate(index, False)["recommended"] if preset is None else preset
    initial = incident | FIXES[first]
    rows = []

    def test(label, config):
        checks = []
        for rate in loads:
            trial = simulate(config | {"rps":rate})
            checks.append(dict(rps=rate,failed=trial["failed"],count=trial["count"],
                               pct=round(trial["pct"],4),passed=trial["pct"]<1))
        row = dict(label=label,ms=config["ms"],limit=config["limit"],checks=checks,
                   passed=all(c["passed"] for c in checks))
        rows.append(row)
        return row

    test("Incident",incident)
    test("Suggested preset",initial)
    winner = None
    for size in range(BASE["limit"],13):
        candidate = dict(ms=BASE["ms"],limit=size)
        row = next((r for r in rows if r["limit"] == size and r["ms"] == BASE["ms"]), None)
        if row is None:
            row = test("Candidate",candidate)
        if row["passed"]:
            winner = row
            break
    return dict(loads=loads,rows=rows,minimum=winner["limit"] if winner else None,
                query_ms=BASE["ms"],target_percent=1,tests=len(rows)*len(loads))
