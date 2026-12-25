"""Everything a report needs to know about a case, and where each thing is written.

Only accepted items are used. Items that nobody has reviewed yet are counted,
so that the report can say what is missing from it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models import (Case, CaseAnalysisRun, Contradiction, Document, DocumentExtraction, Entity, EntityCandidate,
                       EntityMatchSuggestion, Evidence, EvidenceClaim, GraphFinding, Hypothesis, InvestigationGap,
                       InvestigationHypothesis, Location, Relationship, RelationshipCandidate, TimelineEvent)
from ..case_analysis import _stage4_state
from ..graph_intelligence.finding_service import accepted_links, current_version
from ..investigation_intelligence.finding_service import STAGE3_FINDING_TYPES
from ..investigation_intelligence.pattern_engine import CaseRecords
from ..table_extraction import describe_rows
from .layout import esc

IST = timezone(timedelta(hours=5, minutes=30))
OWNS = ("OWNS", "USED", "USED_VEHICLE")
MOST_FILES = 6


def day(value) -> str:
    d = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return f"{d.day} {d:%b %Y}"


def moment(value: datetime) -> str:
    """A time from the evidence, exactly as written there. Midnight means that
    only the date was given."""
    return day(value) + (f", {value:%H:%M}" if (value.hour, value.minute) != (0, 0) else "")


def clock(value: datetime) -> str:
    """The time of something that happened in NEXUS, in Indian time."""
    value = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return f"{day(value.astimezone(IST))}, {value.astimezone(IST):%H:%M} IST"


class Sources:
    """The files that something comes from, with the rows, lines or pages."""

    def __init__(self, facts: "Facts"):
        self.facts = facts
        self.files: dict[int, dict[str, set]] = defaultdict(lambda: {"rows": set(), "line": set(), "page": set()})
        self.other: list[str] = []

    def candidate(self, c) -> "Sources":
        if c.document_id not in self.facts.number:
            return self
        spot, where = c.source_location or {}, self.files[c.document_id]
        if (c.details or {}).get("rows"):
            where["rows"].update(c.details["rows"])
        elif spot.get("page"):
            where["page"].add(spot["page"])
        elif spot.get("line"):
            where["line"].add(spot["line"])
        return self

    def evidence(self, ids) -> "Sources":
        for i in ids or []:
            e = self.facts.evidence.get(i)
            if e is None:
                continue
            table = self.facts.link_candidates if e.evidence_type == "extracted_relationship" else self.facts.candidates
            ref = e.source_reference or ""
            c = table.get(int(ref[10:])) if ref.startswith("candidate:") and ref[10:].isdigit() else None
            if c is not None:
                self.candidate(c)
            elif e.document_id in self.facts.number:
                self.files[e.document_id]  # the file is known, the place in it is not
            elif not ref.startswith("candidate:"):
                self.other.append(e.description or ref)
            else:
                self.other.append("a file that was deleted from the case")
        return self

    def links(self, ids) -> "Sources":
        for i in ids or []:
            found = self.facts.accepted_links.get(i)
            for c in found or []:
                self.candidate(self.facts.link_candidates[c])
            if not found and i in self.facts.relationships:  # links of the demonstration cases
                meta = self.facts.relationships[i].meta or {}
                for ref in meta.get("evidence_refs") or meta.get("evidence") or []:
                    if ref in self.facts.by_filename:
                        self.files[self.facts.by_filename[ref]]
                    else:
                        self.other.append(str(ref))
        return self

    def text(self, spots: bool = True) -> str:
        """"F1 rows 3-7; F6 line 3", ready to print."""
        parts = []
        files = sorted(self.files, key=self.facts.number.get)
        for i in files[:MOST_FILES]:
            where, text = self.files[i], f"F{self.facts.number[i]}"
            if spots and where["rows"]:
                text += " " + esc(describe_rows(sorted(where["rows"]), self.facts.sheets.get(i, [])))
            for what in ("page", "line"):
                if spots and where[what]:
                    numbers = sorted(where[what])
                    text += (f" {what}{'s' * (len(numbers) > 1)} " + ", ".join(map(str, numbers[:8]))
                             + (" and more" if len(numbers) > 8 else ""))
            parts.append(text)
        if len(files) > MOST_FILES:
            more = len(files) - MOST_FILES
            parts.append(f"and {more} more file{'s' * (more > 1)}")
        parts += [esc(o) for o in list(dict.fromkeys(self.other))[:4]]
        return ("; " if spots else ", ").join(parts) or "not recorded"


class Facts:
    def __init__(self, db: Session, case: Case):
        self.db, self.case = db, case

        def rows(model, *where):
            return list(db.scalars(select(model).where(model.case_id == case.id, *where).order_by(model.id)))

        state = _stage4_state(db, case)
        self.state, data = state["state"], state["data"]
        self.version = state["graph_version"]
        self.analysed = self.state == "up-to-date"
        self.run = db.scalar(select(CaseAnalysisRun).where(
            CaseAnalysisRun.case_id == case.id, CaseAnalysisRun.status.in_(("COMPLETED", "NO_CHANGES")))
            .order_by(CaseAnalysisRun.version.desc()).limit(1))
        self.records = CaseRecords(db, data)

        # files
        self.documents = rows(Document)
        self.number = {d.id: n for n, d in enumerate(self.documents, start=1)}
        self.by_filename = {d.filename: d.id for d in self.documents}
        self.sheets = {i: [s.get("sheet") for s in (stats or {}).get("sheets") or []] for i, stats in db.execute(
            select(DocumentExtraction.document_id, DocumentExtraction.stats)
            .where(DocumentExtraction.document_id.in_(self.number)))}

        # accepted items and links
        self.entities = {e.id: e for e in rows(Entity)}
        self.relationships = {r.id: r for r in rows(Relationship)}
        self.candidates = {c.id: c for c in rows(EntityCandidate, EntityCandidate.status == "ACCEPTED")}
        self.link_candidates = {c.id: c for c in rows(RelationshipCandidate, RelationshipCandidate.status == "ACCEPTED")}
        self.accepted_links = accepted_links(db, [case.id])
        self.evidence = {e.id: e for e in rows(Evidence)}
        self.events = {e.id: e for e in rows(TimelineEvent)}
        self.claims = {c.id: c for c in rows(EvidenceClaim)}
        self.places = {p.id: p.name for p in rows(Location)}
        self.candidates_of: dict[int, list[EntityCandidate]] = defaultdict(list)
        for c in self.candidates.values():
            self.candidates_of[c.accepted_entity_id].append(c)
        self.waiting = Counter()  # file -> items nobody has decided on
        for model in (EntityCandidate, RelationshipCandidate):
            for doc_id, n in db.execute(select(model.document_id, func.count()).where(
                    model.case_id == case.id, model.status.in_(("PENDING", "DEFERRED"))).group_by(model.document_id)):
                self.waiting[doc_id] += n
        self.open_matches = db.scalar(select(func.count()).select_from(EntityMatchSuggestion).where(
            EntityMatchSuggestion.case_id == case.id, EntityMatchSuggestion.status == "PENDING"))

        # results: only of the current data, and not those the team dismissed
        graph_version = current_version(db, case.id)
        current = [f for f in rows(GraphFinding) if f.graph_version == (
            graph_version if f.finding_type in STAGE3_FINDING_TYPES else self.version)]
        self.findings = [f for f in current if f.status != "DISMISSED"] if self.analysed else []
        self.dismissed = sum(f.status == "DISMISSED" for f in current) if self.analysed else 0
        self.own_hypotheses = rows(InvestigationHypothesis, InvestigationHypothesis.hypothesis_type == "INVESTIGATOR",
                                   InvestigationHypothesis.status != "DISMISSED")
        self.noted_hypotheses = rows(Hypothesis, Hypothesis.status.in_(("OPEN", "SUPPORTED")))
        self.noted_contradictions = rows(Contradiction, Contradiction.status == "OPEN")
        self.noted_gaps = rows(InvestigationGap, InvestigationGap.status == "OPEN")

    # -- names ----------------------------------------------------------------
    def name(self, entity_id: int | None) -> str:
        e = self.entities.get(entity_id)
        return e.canonical_name if e else "unknown"

    def also(self, entity_id: int) -> list[str]:
        """Other ways the name is written, such as in Hindi."""
        aliases = (self.entities[entity_id].meta or {}).get("aliases") or []
        return [a for a in aliases if isinstance(a, str) and a.casefold() != self.name(entity_id).casefold()]

    def of_kind(self, *kinds: str) -> list[int]:
        return [i for i, e in self.entities.items() if e.entity_type in kinds]

    def owners(self, entity_id: int) -> list[str]:
        return sorted({self.name(x.source) for x in self.records.links if x.target == entity_id and x.type in OWNS})

    def belongings(self, entity_id: int) -> list[str]:
        return [self.name(i) for i in dict.fromkeys(
            x.target for x in self.records.links if x.source == entity_id and x.type in OWNS)]

    # -- results --------------------------------------------------------------
    def found(self, *kinds: str) -> list[GraphFinding]:
        return [f for f in self.findings if f.finding_type in kinds]

    # -- sources --------------------------------------------------------------
    def sources(self) -> Sources:
        return Sources(self)

    def files_of(self, entity_id: int) -> str:
        found = self.sources()
        for c in self.candidates_of[entity_id]:
            found.candidate(c)
        if not found.files:
            found.links([x.id for x in self.records.links if entity_id in (x.source, x.target)])
            found.other = []
        return found.text(spots=False)

    def own_record_files(self, phone: int) -> str:
        found = self.sources()
        for c in self.candidates_of[phone]:
            if (c.details or {}).get("own_record"):
                found.candidate(c)
        return found.text(spots=False)

    def finding_sources(self, f: GraphFinding) -> str:
        found = self.sources().links(f.supporting_relationship_ids).evidence(f.supporting_evidence_ids)
        events = (f.details or {}).get("events") or {}
        found.evidence([self.events[i].evidence_id for i in events.values() if i in self.events])
        return found.text()
