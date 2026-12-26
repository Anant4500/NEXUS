"""Writes docs/API.md and docs/DATABASE.md from the code.

    python scripts/write_reference.py           write both
    python scripts/write_reference.py --check   only say whether they are up to date

Run it after changing an address, a table or a setting. An automated test
(backend/tests/test_documents_are_true.py) fails when it was forgotten.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("DATA_DIR", os.path.join(tempfile.gettempdir(), "nexus-reference"))
sys.path.insert(0, os.path.join(ROOT, "backend"))

NOTE = "<!-- Written by scripts/write_reference.py. Do not edit by hand. -->\n\n"

AREAS = {
    "health": "Is the server up?", "auth": "Signing in", "users": "User accounts", "cases": "Cases and what is in them",
    "case-team": "The team of a case", "documents": "Evidence files and their review", "case-workflow": "Working on a case",
    "graph-intelligence": "The network", "investigation-intelligence": "What the analysis found", "copilot": "Copilot",
    "case-reports": "PDF reports", "search": "Search", "alerts": "Alerts, and the map",
}
WHO = {None: "everybody", "": "signed in", "ANALYST": "signed in", "INVESTIGATOR": "investigator",
       "SUPERVISOR": "supervisor", "ADMIN": "administrator"}
LADDER = ["", "ANALYST", "INVESTIGATOR", "SUPERVISOR", "ADMIN"]


# --------------------------------------------------------------- the addresses

def _routes(router, prefix=""):
    from fastapi.routing import APIRoute
    for route in router.routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        elif getattr(route, "original_router", None) is not None:
            yield from _routes(route.original_router, prefix + (getattr(route.include_context, "prefix", "") or ""))


def _who_may(dependant) -> str | None:
    """The lowest role an address asks for; None when it asks for nobody."""
    from app.security.rbac import get_current_user, get_signed_in_user, require_admin, require_supervisor
    need = None
    todo = [dependant]
    while todo:
        one = todo.pop()
        todo += one.dependencies
        call = one.call
        role = None
        if call in (get_current_user, get_signed_in_user):
            role = ""
        elif call is require_admin:
            role = "ADMIN"
        elif call is require_supervisor:
            role = "SUPERVISOR"
        elif getattr(call, "__qualname__", "").startswith("require_roles."):
            asked = next(c.cell_contents for c in call.__closure__ if isinstance(c.cell_contents, tuple))
            role = min(asked, key=LADDER.index)
        if role is not None and (need is None or LADDER.index(role) > LADDER.index(need)):
            need = role
    return need


def api() -> str:
    from app.main import app
    who = {(m, path): _who_may(r.dependant) for path, r in _routes(app) for m in r.methods}
    spec = app.openapi()
    areas: dict[str, list[str]] = {k: [] for k in AREAS}
    count = 0
    for path, methods in spec["paths"].items():
        for method, about in methods.items():
            count += 1
            what = re.sub(r"\s*\((?:INVESTIGATOR|SUPERVISOR|ADMIN|investigators)\+?\)", "", about.get("summary") or "")
            role = WHO[who[method.upper(), path]]
            areas[about["tags"][0]].append(f"| `{method.upper()}` | `{path.removeprefix('/api/v1')}` | {what} | {role} |")
    out = [NOTE, "# The addresses of the backend\n\n",
           f"All {count} addresses start with `/api/v1`. The web app uses nothing else, so everything it can do can also be "
           "done by a program.\n\n",
           "**Who may.** *Investigator* means investigators, supervisors and administrators, and so on upwards. On top of "
           "the role, every address with a `{case_id}` or `{document_id}` answers only to the team of that case, and to "
           "supervisors and administrators. Everybody else gets `404`, as if the case did not exist.\n\n",
           "**Signing in.** `POST /auth/login` with `email` and `password` sets the cookie `nexus_session`. A program can "
           "send the same value as `Authorization: Bearer ...`.\n\n",
           "**Errors** always look like this. `code` stays the same between versions; `message` can be shown to people.\n\n"
           "```json\n{\"error\": {\"code\": \"CASE_NOT_FOUND\", \"message\": \"Case 7 does not exist.\", \"details\": {}}}\n```\n\n",
           "**Every field** of every request and answer is described at `/docs` on a running development server. The live "
           "site does not show that page.\n"]
    for tag, title in AREAS.items():
        out.append(f"\n## {title}\n\n| | Address | What it does | Who may |\n|---|---|---|---|\n" + "\n".join(areas[tag]) + "\n")
    return "".join(out)


# ------------------------------------------------------------------ the tables

ABOUT = {
    "user": "A person who can sign in, with role and password hash.",
    "case": "A case: number, title, status, priority, and where it stands.",
    "document": "An evidence file: name, size, SHA-256, who uploaded it, and how the reading went.",
    "entity": "An accepted person, phone, vehicle, account, place or organisation.",
    "relationship": "An accepted link between two of them, with its direction.",
    "evidence": "The place in a file that an accepted item or link comes from.",
    "timeline_event": "Something with a date.",
    "location": "A place, with coordinates when a file gives them.",
    "audit_log": "Who did what, and when.",
    "hypothesis": "Hypotheses written down for the demonstration cases.",
    "contradiction": "Contradictions written down for the demonstration cases.",
    "investigation_gap": "Gaps written down for the demonstration cases.",
    "simulation": "From an earlier version. Only filled for the demonstration cases, and no longer shown.",
    "case_snapshot": "A saved version of a case, to compare with later.",
    "case_analysis_run": "One run of the analysis: who, when, and on which state of the data.",
    "case_processing_job": "One run of \"read all files of this case\".",
    "document_processing_job": "The waiting line of files to be read.",
    "document_extraction": "The text of a file, and how it was read.",
    "entity_candidate": "Something found in a file that waits for a decision, or was decided.",
    "relationship_candidate": "The same for a link.",
    "entity_match_suggestion": "\"Is this the same person as ...?\", and the answer.",
    "evidence_claim": "A statement such as \"X was at Y at 18:30\", for finding contradictions.",
    "graph_finding": "A result of the analysis, stamped with the state of the data it belongs to.",
    "investigation_hypothesis": "A possible explanation with its score, by the analysis or written by an investigator.",
    "case_member": "Who is on the team of a case, as lead or member.",
    "case_report": "A PDF report: number, who made it, and its SHA-256.",
    "user_session": "A signed-in browser. Only the SHA-256 of its key is stored.",
}
GROUPS = (
    ("People", ("user", "user_session", "case_member", "audit_log")),
    ("A case and its files", ("case", "document", "document_extraction", "document_processing_job", "case_processing_job",
                              "case_snapshot", "case_report")),
    ("Found, and waiting for a decision", ("entity_candidate", "relationship_candidate", "entity_match_suggestion")),
    ("Accepted by the team", ("entity", "relationship", "evidence", "evidence_claim", "timeline_event", "location")),
    ("Results of the analysis", ("case_analysis_run", "graph_finding", "investigation_hypothesis")),
    ("Only for the demonstration cases", ("hypothesis", "contradiction", "investigation_gap", "simulation")),
)


def _links() -> dict:
    from app.core.database import Base
    import app.models  # noqa: F401
    return Base.metadata.tables


def database() -> str:
    tables = _links()
    named = [n for _, names in GROUPS for n in names]
    if sorted(named) != sorted(tables):
        raise SystemExit(f"Describe these tables in scripts/write_reference.py: {sorted(set(tables) ^ set(named))}")
    versions = sorted(f for f in os.listdir(os.path.join(ROOT, "backend", "alembic", "versions")) if re.match(r"\d{4}_", f))
    out = [NOTE, "# The database\n\n",
           f"{len(tables)} tables. NEXUS works with SQLite (the default: one file, nothing to install) and PostgreSQL (for "
           "the live site). The tables are created and brought up to date by themselves at every start; the steps are in "
           f"`backend/alembic/versions/`, the newest is `{versions[-1].removesuffix('.py')}`.\n\n",
           "The most important rule is visible in the tables themselves: what NEXUS **finds** and what the team has "
           "**accepted** are kept apart. The analysis reads only accepted data.\n"]
    for title, names in GROUPS:
        out.append(f"\n## {title}\n")
        for name in names:
            out.append(f"\n### `{name}`\n\n{ABOUT[name]}\n\n| Column | Type | |\n|---|---|---|\n")
            for c in tables[name].columns:
                kind = re.sub(r"\(.*", "", str(c.type)).lower()
                kind = {"varchar": "text", "datetime": "time (UTC)", "integer": "number", "float": "number",
                        "boolean": "yes/no"}.get(kind, kind)
                notes = []
                if c.primary_key:
                    notes.append("key")
                for f in c.foreign_keys:
                    notes.append(f"→ `{f.column.table.name}`")
                if c.unique:
                    notes.append("unique")
                if c.nullable and not c.primary_key:
                    notes.append("may be empty")
                out.append(f"| `{c.name}` | {kind} | {', '.join(notes)} |\n")
    return "".join(out)


def main() -> int:
    old = []
    for name, text in (("API.md", api()), ("DATABASE.md", database())):
        path = os.path.join(ROOT, "docs", name)
        now = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
        if now == text:
            continue
        old.append(name)
        if "--check" not in sys.argv:
            with open(path, "w", encoding="utf-8", newline="\n") as out:
                out.write(text)
    if "--check" in sys.argv:
        print("Out of date: " + ", ".join(old) + ". Run: python scripts/write_reference.py" if old else "Up to date.")
        return 1 if old else 0
    print("Written: " + ", ".join(old) if old else "Nothing to change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
