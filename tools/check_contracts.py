"""Checks that the plan's contracts are valid and keep their promises.

    pip install openapi-spec-validator pyyaml
    python tools/check_contracts.py
"""
import re
import sqlite3
import sys
from pathlib import Path

import yaml
from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parent.parent
NOW, H = "2026-01-01T00:00:00Z", "a" * 64
failures = []


def check(name, ok):
    print(f"{'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        failures.append(name)


def refuses(db, sql, args=()):
    try:
        db.execute(sql, args)
    except sqlite3.IntegrityError:
        return True
    return False


def accepts(db, sql, args=()):
    return not refuses(db, sql, args)


def schema():
    db = sqlite3.connect(":memory:", isolation_level=None)  # each statement commits on its own
    db.executescript((ROOT / "contracts" / "schema.sql").read_text(encoding="utf-8"))
    space = "INSERT INTO spaces(id,parent_id,kind,name,width,depth,height) VALUES (?,?,?,?,1,1,1)"
    asset = "INSERT INTO assets(id,room_id,hostname,kind,updated_at) VALUES (?,?,?,'server',?)"
    alert = ("INSERT INTO alerts(id,source_id,reported_host,rule,title,severity,first_seen_at,last_seen_at)"
             " VALUES (?,'src',?,'r1','t',?,?,?)")
    check("a building, floor and room can be created", all((
        accepts(db, space, ("b", None, "building", "HQ")), accepts(db, space, ("f", "b", "floor", "1")),
        accepts(db, space, ("r", "f", "room", "101")))))
    check("a room cannot sit directly in a building", refuses(db, space, ("x", "b", "room", "102")))
    check("a floor cannot exist without a building", refuses(db, space, ("x", None, "floor", "2")))
    check("a device can be placed in a room", accepts(db, asset, ("a", "r", "srv-01", NOW)))
    check("a device cannot be placed on a floor", refuses(db, asset, ("x", "f", "srv-02", NOW)))
    check("hostnames are unique regardless of case", refuses(db, asset, ("x", None, "SRV-01", NOW)))
    db.execute("INSERT INTO sources(id,name,key_hash) VALUES ('src','demo',?)", (H,))
    check("R7: an alert for an unknown host is kept", accepts(db, alert, ("1", "ghost", "high", NOW, NOW)))
    check("R4: a second active alert for the same problem is refused",
          refuses(db, alert, ("2", "GHOST", "high", NOW, NOW)))
    check("an unknown severity is refused", refuses(db, alert, ("3", "h3", "urgent", NOW, NOW)))
    check("closing without a time is refused", refuses(db, "UPDATE alerts SET status='resolved' WHERE id='1'"))
    db.execute("UPDATE alerts SET status='resolved', closed_at=? WHERE id='1'", (NOW,))
    check("R4: after closing, a repeat opens a new alert", accepts(db, alert, ("4", "ghost", "high", NOW, NOW)))
    delivery = "INSERT INTO deliveries VALUES ('src','ext-1','4',?)"
    check("R3: a delivery is recorded once", accepts(db, delivery, (NOW,)) and refuses(db, delivery, (NOW,)))
    check("a plain-text password is refused",
          refuses(db, "INSERT INTO users(id,email,name,role,password_hash) VALUES ('u','a@example.com','A','admin','x')"))
    db.execute("INSERT INTO audit_log(at,actor,action,subject,prev_hash,hash) VALUES (?,'system','test','x',?,?)",
               (NOW, "0" * 64, H))
    check("R9: audit entries cannot be edited", refuses(db, "UPDATE audit_log SET actor='x'"))
    check("R9: audit entries cannot be deleted", refuses(db, "DELETE FROM audit_log"))
    check("R9: audit entries cannot be replaced", refuses(
        db, "INSERT OR REPLACE INTO audit_log(seq,at,actor,action,subject,prev_hash,hash) VALUES (1,?,'x','x','x',?,?)",
        (NOW, "0" * 64, "b" * 64)))
    check("R9: the audit entry is unchanged", db.execute("SELECT actor FROM audit_log").fetchall() == [("system",)])
    plan = " ".join(r[3] for r in db.execute(
        "EXPLAIN QUERY PLAN SELECT severity FROM alerts WHERE asset_id='a'"
        " AND status IN ('open','acknowledged','in_progress')"))
    check("room colour uses an index", "alerts_active_by_asset" in plan)
    return db


def enum_from_sql(table, column):
    text = (ROOT / "contracts" / "schema.sql").read_text(encoding="utf-8")
    body = re.search(rf"CREATE TABLE {table} \((.*?)\n\)", text, re.S).group(1)
    return set(re.findall(r"'(\w+)'", re.search(rf"CHECK \({column} IN \((.*?)\)\)", body, re.S).group(1)))


def api():
    spec = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
    try:
        validate(spec)
        check("the API contract is valid OpenAPI 3.1", True)
    except Exception as err:
        check(f"the API contract is valid OpenAPI 3.1 ({err})", False)
    s = spec["components"]["schemas"]
    for name, table, column in (("Severity", "alerts", "severity"), ("Status", "alerts", "status"), ("Role", "users", "role")):
        check(f"{name} values match the database", set(s[name]["enum"]) == enum_from_sql(table, column))
    check("device kinds match the database", set(s["Asset"]["properties"]["kind"]["enum"]) == enum_from_sql("assets", "kind"))
    public, unsafe = [], []
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method not in ("get", "post", "patch", "put", "delete"):
                continue
            if op.get("security") == []:
                public.append(f"{method} {path}")
            uses_cookie = "security" not in op
            if method != "get" and uses_cookie and {"$ref": "#/components/parameters/Csrf"} not in op.get("parameters", []):
                unsafe.append(f"{method} {path}")
    signing_in = {"post /session", "get /session/methods", "get /session/company", "get /session/company/callback"}
    check("only the calls for signing in are public", set(public) == signing_in)
    check("every write from a browser needs a CSRF token", unsafe == [])


def slug(heading):
    return re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")


def links():
    broken = []
    for f in ROOT.rglob("*.md"):
        if {"node_modules", ".venv"} & set(f.parts) or ("archive" in f.parts and f.name != "README.md"):
            continue
        for link in re.findall(r"\]\(([^)]+)\)", f.read_text(encoding="utf-8")):
            if link.startswith("http"):
                continue
            path, _, anchor = link.partition("#")
            target = (f.parent / path).resolve() if path else f
            if not target.exists():
                broken.append(f"{f.name}: {link}")
            elif anchor and anchor not in [slug(h) for h in re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)]:
                broken.append(f"{f.name}: {link}")
    check(f"every link in the docs works {broken or ''}", not broken)


if __name__ == "__main__":
    schema()
    api()
    links()
    print(f"\n{len(failures)} failed" if failures else "\nAll checks passed")
    sys.exit(bool(failures))
