"""Usage and active placement for rule-approved DreamRAG facts and procedures."""
import json
import time

from .dreamrag_recall import fact_group, procedure_group


def tables(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS dreamrag_usage (
        profile TEXT NOT NULL, entry TEXT NOT NULL, uses INTEGER NOT NULL, used REAL NOT NULL,
        PRIMARY KEY(profile, entry));
      CREATE TABLE IF NOT EXISTS dreamrag_usage_receipts (
        profile TEXT NOT NULL, entry TEXT NOT NULL, use_id TEXT NOT NULL,
        PRIMARY KEY(profile, entry, use_id));
      CREATE TABLE IF NOT EXISTS dreamrag_capacity_archive (
        profile TEXT NOT NULL, entry TEXT NOT NULL, revision INTEGER NOT NULL, members TEXT NOT NULL,
        PRIMARY KEY(profile, entry));
    """)


def record_usage(db, profile, use_id, groups):
    now = time.time()
    for group in sorted(set(groups)):
        if group.startswith("episode:"):
            continue
        receipt = db.execute("INSERT OR IGNORE INTO dreamrag_usage_receipts VALUES(?,?,?)", (profile, group, use_id))
        if receipt.rowcount:
            db.execute("""INSERT INTO dreamrag_usage VALUES(?,?,1,?)
                ON CONFLICT(profile, entry) DO UPDATE SET uses=uses+1, used=excluded.used""", (profile, group, now))


def usage(db, profile):
    return {row[0]: (row[1], row[2]) for row in db.execute(
        "SELECT entry, uses, used FROM dreamrag_usage WHERE profile=?", (profile,))}


def archived(db, profile):
    return {row[0]: row[1] for row in db.execute(
        "SELECT entry, revision FROM dreamrag_capacity_archive WHERE profile=?", (profile,))}


def describe(db, profile):
    counts = usage(db, profile)
    archive = db.execute("SELECT entry, revision, members FROM dreamrag_capacity_archive WHERE profile=? ORDER BY entry",
                         (profile,))
    return {"usage_counts": {entry: count for entry, (count, _) in sorted(counts.items())},
            "archive": [{"entry": entry, "revision": revision, "usage_count": counts.get(entry, (0, 0))[0],
                         "members": json.loads(members)} for entry, revision, members in archive]}


def rebalance(db, profile, evidence, preferred, revision):
    from . import dreamrag

    budgets = {"fact": dreamrag.MAX_CLAIMS, "procedure": dreamrag.MAX_STEPS}
    live_facts = set(evidence["current"]) | (set(evidence["conflicted"]) - set(evidence["superseded"]))
    live_steps = set(evidence["steps_current"])
    groups = {}
    for row in dreamrag.rows(db, profile):
        if row["id"] in live_facts:
            groups.setdefault(fact_group(row["about"], row["key"]), []).append((row["source_order"], row["id"]))
    for row in dreamrag.steps(db, profile):
        if row["id"] in live_steps:
            groups.setdefault(procedure_group(row["procedure"]), []).append((row["source_order"], row["id"]))
    counts = usage(db, profile)

    def priority(entry):
        count, last_use = counts.get(entry, (0, 0))
        return entry != preferred, -count, -last_use, -max(order for order, _ in groups[entry]), entry

    cold = set()
    for entry in sorted(groups, key=priority):
        kind = entry.split(":", 1)[0]
        weight = len(groups[entry])
        if weight <= budgets[kind]:
            budgets[kind] -= weight
        else:
            cold.add(entry)

    previous = archived(db, profile).keys()
    moved = sorted(cold - previous)
    restored = sorted((previous - cold) & groups.keys())
    db.executemany("""INSERT INTO dreamrag_capacity_archive VALUES(?,?,?,?)
        ON CONFLICT(profile, entry) DO UPDATE SET members=excluded.members WHERE members != excluded.members""",
                   ((profile, entry, revision, json.dumps(sorted(identifier for _, identifier in groups[entry])))
                    for entry in sorted(cold)))
    db.executemany("DELETE FROM dreamrag_capacity_archive WHERE profile=? AND entry=?",
                   ((profile, entry) for entry in sorted(previous - cold)))
    return {"archived": moved, "restored": restored, "retired": sorted(previous - cold - groups.keys())}


def record_answer_usage(db, profile, use_id, record, claims, evidence):
    """Credit a cited current group when the answer or its source identifies it."""
    if record["status"] != "answered" or record["citation"] != "accepted" or not record["cites"]:
        return
    from . import dreamrag

    cited = set(record["cites"])
    it = record["interpretation"]
    route = record["route"]
    current_facts = set(evidence["current"])
    current_steps = set(evidence["steps_current"])
    sources = {}
    for row in claims:
        if row["id"] in current_facts and evidence["uids"].get(row["source"]) in cited:
            group = fact_group(row["about"], row["key"])
            sources.setdefault(row["source"], set()).add(group)
    for row in dreamrag.steps(db, profile):
        if row["id"] in current_steps and evidence["uids"].get(row["source"]) in cited:
            sources.setdefault(row["source"], set()).add(procedure_group(row["procedure"]))
    groups = set()
    if route == "exact" or route == "steps":
        target = fact_group(it["person"], it["slot"]) if route == "exact" else procedure_group(it["procedure"])
        for candidates in sources.values():
            if target in candidates:
                groups.add(target)
            elif len(candidates) == 1 and route == "exact" and it["slot"] in evidence["derived_slots"]:
                groups.update(candidates)
    elif route and "search" in route:
        for candidates in sources.values():
            if len(candidates) == 1:
                groups.update(candidates)
    if groups:
        own_transaction = not db.in_transaction
        if own_transaction:
            db.execute("BEGIN IMMEDIATE")
        try:
            active_sources = {row[0] for row in db.execute(
                "SELECT id FROM memory_sources WHERE profile=? AND active=1", (profile,))}
            supported = set().union(*(candidates for source, candidates in sources.items() if source in active_sources))
            record_usage(db, profile, use_id, groups & supported)
            if own_transaction:
                db.commit()
        except BaseException:
            if own_transaction:
                db.rollback()
            raise
