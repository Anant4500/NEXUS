"""The same files give the same result, every time.

Python orders some collections differently in every process. An investigator
who runs an analysis again and gets other people and other scores would rightly
stop trusting it, so the whole way from files to findings is done in separate
processes and compared word for word.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

WORK = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
import conftest  # its own empty database
from fastapi.testclient import TestClient
from app.main import app
from auth_helpers import ROLE_IDENTITIES, headers_for
from test_case_flow import Work
from test_reports import FILES, SAMPLES, accept_everything, new_case

with TestClient(app) as client:
    from app.core.database import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        db.add(User(name="Same Person", is_active=True, **ROLE_IDENTITIES["INVESTIGATOR"]))
        db.commit()
    work = Work(client, headers_for("INVESTIGATOR"), 0)
    work.case = new_case(client, work.headers)
    for name in FILES:
        with open(os.path.join(SAMPLES, name), "rb") as fh:
            work.upload(fh.read(), name)
        accept_everything(work)
    assert work.analyse().status_code == 200
    at = f"/cases/{work.case}"

    def keep(rows, *names):
        return [[row.get(n) for n in names] for row in rows]
    out = {
        "entities": keep(work.get(f"{at}/entities"), "entity_type", "canonical_name", "aliases"),
        "links": keep(work.get(f"{at}/relationships"), "source_label", "relationship_type", "target_label", "confidence"),
        "results": keep(work.get(f"{at}/investigation/findings")["current_findings"], "finding_type", "title", "summary",
                        "explanation", "supporting_evidence_ids"),
        "network": keep(work.get(f"{at}/graph/findings")["current_findings"], "finding_type", "title", "summary"),
        "hypotheses": keep(work.get(f"{at}/investigation/hypotheses")["hypotheses"], "title", "description", "analytical_score"),
        "impact": keep(work.get(f"{at}/investigation/evidence-impact")["evidence_impacts"], "description", "impact_score"),
        "answer": client.post(f"/api/v1{at}/copilot/ask", headers=work.headers,
                              json={"question": "Who are the key people?"}).json()["answer_text"],
    }
print("RESULT " + json.dumps(out, ensure_ascii=True))
'''


def test_separate_runs_agree_word_for_word():
    runs = [subprocess.Popen([sys.executable, "-W", "ignore", "-c", WORK, HERE], cwd=os.path.dirname(HERE),
                             env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONIOENCODING": "utf-8"},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
            for seed in ("1", "2", "77")]
    results = []
    for run in runs:
        said = run.communicate(timeout=120)[0]
        assert run.returncode == 0, said[-3000:]
        results.append(json.loads(next(x for x in said.splitlines() if x.startswith("RESULT "))[7:]))
    first = results[0]
    assert len(first["entities"]) > 20 and len(first["results"]) > 10 and first["answer"]
    for other in results[1:]:
        for part in first:
            assert other[part] == first[part], part
