"""The documents must describe NEXUS as it is.

For a long time they described addresses, scripts and passwords that no longer
existed. Whatever a program can compare is compared here; when a test fails,
correct the document (or run scripts/write_reference.py), not the test.
"""

import ast
import json
import os
import re
import runpy
import sys
from importlib import metadata

import pytest

from app.core.config import Settings
from app.models import Base
from app.services import entity_extraction
from app.services.graph_intelligence import bridge_analysis, graph_builder
from app.services.investigation_intelligence import (
    claim_contradictions, contradiction_engine, gap_engine, geospatial_engine, hypothesis_engine, pattern_engine,
    timeline_engine)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(*path: str) -> str:
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def documents() -> list[str]:
    """All documents that describe the present state."""
    top = [n for n in os.listdir(ROOT) if n.endswith(".md")]
    return sorted(top) + sorted(f"docs/{n}" for n in os.listdir(os.path.join(ROOT, "docs")) if n.endswith(".md"))


def anchor(heading: str) -> str:
    """The address GitHub gives a heading."""
    text = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", heading.strip()).lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


@pytest.mark.parametrize("name", documents() + ["docs/history/README.md"])
def test_every_link_and_picture_is_there(name):
    text = re.sub(r"```.*?```", "", read(name), flags=re.S)
    folder = os.path.dirname(os.path.join(ROOT, name))
    wrong = []
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"https?:|mailto:", target):
            continue
        path, _, part = target.partition("#")
        file = os.path.normpath(os.path.join(folder, path)) if path else os.path.join(ROOT, name)
        if not os.path.exists(file):
            wrong.append(target)
        elif part and file.endswith(".md"):
            with open(file, encoding="utf-8") as f:
                body = re.sub(r"```.*?```", "", f.read(), flags=re.S)
            if part not in {anchor(h) for h in re.findall(r"^#+ (.+)$", body, re.M)}:
                wrong.append(target)
    assert not wrong


def test_no_picture_is_left_over():
    used = "".join(read(name) for name in documents())
    assert [p for p in os.listdir(os.path.join(ROOT, "docs", "images")) if f"images/{p}" not in used] == []


@pytest.mark.parametrize("name", documents())
def test_nothing_that_is_gone_is_described_as_present(name):
    gone = {
        "docker-compose": "there is none", "test:frontend-sanity": "npm run check:pages", "scripts/smoke": "scripts/check.py",
        "nlq.py": "services/copilot/intents.py", "Recharts": "removed", "SUPABASE_": "removed", "JWT_SECRET": "removed",
        "nexus" + "2026": "a password", "nexus_dev" + "_2026": "a password", "neo4j_dev" + "_2026": "a password",
    }
    text = read(name)
    assert {word: now for word, now in gone.items() if word in text} == {}


def test_the_lists_of_addresses_and_tables_are_up_to_date():
    lists = runpy.run_path(os.path.join(ROOT, "scripts", "write_reference.py"))
    again = "Run: python scripts/write_reference.py"
    assert read("docs", "API.md") == lists["api"](), again
    assert read("docs", "DATABASE.md") == lists["database"](), again


def test_the_example_settings_are_the_real_ones():
    example = set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", read("backend", ".env.example"), re.M))
    known = {name.upper() for name in Settings.model_fields}
    # these two are part of the program, not of an installation
    assert example == known - {"APP_NAME", "APP_VERSION"}


def test_the_setup_guide_names_every_setting():
    text = read("docs", "SETUP.md")
    families = re.findall(r"`([A-Z0-9]+_)…`", text)
    missing = [name for name in (n.upper() for n in Settings.model_fields)
               if f"`{name}`" not in text and not name.startswith(tuple(families))]
    assert missing == ["APP_NAME", "APP_VERSION"]
    s = Settings(_env_file=None)
    for name, value in (("SESSION_HOURS", f"{s.session_hours:g}"), ("MAX_UPLOAD_MB", s.max_upload_mb),
                        ("EXTRACTION_MAX_ROWS", s.extraction_max_rows), ("EXTRACTION_MAX_CHARS", s.extraction_max_chars)):
        assert f"| `{name}` | `{value}` |" in text


def test_a_fresh_copy_has_all_the_data_the_program_reads():
    """The names in four languages once lay in data/raw, which is not part of
    the source code: whoever downloaded NEXUS did not get them."""
    makes = read("data", "generator.py")
    reads = set()
    for folder, _, files in os.walk(os.path.join(ROOT, "backend", "app")):
        for name in files:
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    text = f.read()
                reads |= set(re.findall(r'(?:join\((?:base|RAW|ROOT, "data"), |_(?:csv|json)\()"(\w+\.(?:json|csv))"', text))
    assert len(reads) >= 8
    assert [n for n in sorted(reads) if f'"{n}"' not in makes and not os.path.exists(os.path.join(ROOT, "data", n))] == []
    assert entity_extraction._load_multilingual_aliases().by_type["person"]


def test_every_package_the_program_uses_is_listed():
    """One was not: it happened to be on the PC where NEXUS was built, and on
    every other computer a demonstration case was missing."""
    listed = {}
    for name in ("requirements.txt", "requirements-dev.txt"):
        listed[name] = {re.split(r"[\[><=]", line)[0].strip().lower()
                        for line in read("backend", name).splitlines() if line[:1].isalpha()}
    listed["requirements-dev.txt"] |= listed["requirements.txt"]
    known = metadata.packages_distributions()
    come_along = {"starlette", "botocore", "spacy"}  # with fastapi and boto3; spacy is optional
    missing = set()
    for part, name in (("app", "requirements.txt"), ("tests", "requirements-dev.txt")):
        for folder, _, files in os.walk(os.path.join(ROOT, "backend", part)):
            for file in (f for f in files if f.endswith(".py")):
                with open(os.path.join(folder, file), encoding="utf-8") as f:
                    nodes = list(ast.walk(ast.parse(f.read())))
                used = {a.name for n in nodes if isinstance(n, ast.Import) for a in n.names}
                used |= {n.module for n in nodes if isinstance(n, ast.ImportFrom) and not n.level and n.module}
                for top in {u.split(".")[0] for u in used}:
                    own = top in {"app", "run", "tests"} or os.path.exists(os.path.join(ROOT, "backend", "tests", f"{top}.py")) \
                        or os.path.exists(os.path.join(ROOT, "backend", "scripts", f"{top}.py"))
                    if top in sys.stdlib_module_names or top in come_along or own:
                        continue
                    if not {d.lower() for d in known.get(top, [top])} & listed[name]:
                        missing.add(f"{top} in {file}")
    assert missing == set()


def test_the_pinned_versions_cover_the_requirements():
    pinned = {line.split("==")[0] for line in read("backend", "constraints.txt").splitlines() if "==" in line}
    needed = {re.split(r"[\[><=]", line)[0].strip().lower() for line in read("backend", "requirements.txt").splitlines()
              if line[:1].isalpha()}
    assert needed <= pinned


def test_there_is_one_version_number():
    version = Settings(_env_file=None).app_version
    assert json.loads(read("package.json"))["version"] == version
    assert json.loads(read("package-lock.json"))["version"] == version


def test_the_analysis_guide_has_the_limits_of_the_program():
    text = read("docs", "ANALYSIS.md")
    p, c, t, g = pattern_engine, contradiction_engine, timeline_engine, geospatial_engine
    h, b, n = hypothesis_engine, bridge_analysis, graph_builder
    says = [
        f"At least {p.SPLIT_COUNT} payments between {p.LIMIT * p.JUST_UNDER:,.0f} and {p.LIMIT:,} into one account within {p.SPLIT_DAYS} days",
        f"through 3 to {p.CIRCLE_STEPS} accounts, at least {p.CIRCLE_SMALLEST:,} in every step",
        f"At most {p.FEW_CONTACTS} contacts, used for at most {p.SHORT_USE_DAYS} days, at least {p.FEWEST_CALLS} calls",
        f"within {p.TOGETHER_MINUTES} minutes, on at least {p.TOGETHER_DAYS} days and at {p.TOGETHER_PLACES} different places",
        f"At least {p.UNUSUAL_CALLS} calls and messages on a day, and at least {p.UNUSUAL_Z} standard deviations",
        f"at least {p.UNUSUAL_ACTIVE_DAYS} days with calls", f"At most {p.MOST_PER_KIND} of each kind are shown, the clearest first",
        f"shorter than the distance at {c.MAX_SPEED_KMH:.0f} km/h", f"{c.TOWER_RANGE_KM:.0f} km are taken off",
        f"At most {c.MAX_CONTRADICTIONS} are shown", f"within {claim_contradictions.TIME_TOLERANCE_MIN:.0f} minutes",
        f"Within {claim_contradictions.NEAR_MIN:.0f} minutes",
        f"within {t.PROXIMITY_MINUTES:.0f} minutes, from different files | {t.MOST['TEMPORAL_PROXIMITY']} |",
        f"at the same time, from different files | {t.MOST['EVENT_OVERLAP']} |",
        f"first {t.MAX_SEQUENCE_EVENTS} events", f"More than {t.GAP_HOURS:.0f} hours without any event | {t.MOST['TIMELINE_GAP']} |",
        f"less than {g.CO_LOCATION_RADIUS_KM * 1000:.0f} metres) | {g.MAX_GEO_FINDINGS} |",
        f"less than {g.PROXIMITY_RADIUS_KM:.0f} km apart",
        f"An item with at least {gap_engine.MIN_EVIDENCE_GAP_DEGREE} links",
        f"each with at least {gap_engine.MIN_REL_GAP_DEGREE} links", f"A person with at least {gap_engine.MIN_IDENTITY_GAP_DEGREES} links",
        f"for each of the first {h.MAX_CONTRADICTIONS_FOR_HYPO} contradictions", f"less than {h.SCORE_GAP_THRESHOLD} apart",
        "{evidence:.0%} evidence + {relationships:.0%} links + {consistency:.0%} consistency + "
        "{provenance:.0%} known source + {connectivity:.0%} breadth".format(**h.WEIGHTS),
        f"Reported from {b.BRIDGE_THRESHOLD}, with at least {b.MIN_BRIDGE_DEGREE} links, at most {n.MAX_BRIDGES}",
        f"up to {n.MAX_PATH_DEPTH} steps and {n.MAX_PATHS} ways", f"The {n.MAX_TOP_ENTITIES} items with the most direct links",
        f"at least {n.MIN_ANALYSIS_NODES} items and {n.MIN_ANALYSIS_EDGES} links",
        f"Pairs of people first, at most {n.MAX_INDIRECT_PAIRS}", f"with nothing else, at most {n.MAX_CLUSTERS}",
    ]
    assert [x for x in says if x not in text] == []


def test_the_blueprint_names_what_there_is():
    """Every folder of the server and every table is mentioned, and every file
    it names exists."""
    text = read("Project_Architecture_Blueprint.md")
    folder = os.path.join(ROOT, "backend", "app")
    parts = [n for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n)) and n != "__pycache__"]
    assert [n for n in parts if f"{n}/" not in text] == []
    assert [n for n in Base.metadata.tables if n not in text] == []
    named = set(re.findall(r"`((?:backend|src|scripts|docs|data|public)/[\w./-]+\.\w+)`", text))
    assert len(named) > 40
    assert [n for n in sorted(named) if not os.path.exists(os.path.join(ROOT, n))] == []


def test_the_user_guide_matches_the_program():
    text = read("docs", "USER_GUIDE.md")
    s = Settings(_env_file=None)
    assert f"up to {s.max_upload_mb} MB and {s.extraction_max_rows:,} rows" in text
    assert f"After {s.session_hours:g} hours" in text
    # the words on the screen
    for page, words in (("LoginPage", "Request access"), ("cases/CaseDocumentsPage", "Upload document"),
                        ("cases/CaseReviewPage", "Run analysis")):
        assert words in read("src", "pages", *f"{page}.jsx".split("/")) and words in text
    assert "Make a report" in read("src", "components", "cases", "ReportsPanel.jsx") and "**Make a report**" in text
    assert "Path Explorer" in read("src", "components", "cases", "PathExplorer.jsx") and "*Path Explorer*" in text
