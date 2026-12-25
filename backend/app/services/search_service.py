"""Search across everything a person may see.

People type numbers and names in many ways, so the search is forgiving:

* ``+91 98220 44117`` finds the phone 9822044117, and the other way round;
* ``MH-12-AB-1234`` finds the vehicle MH12AB1234;
* ``राजेश`` finds Rajesh Kumar, and names are found under every known spelling;
* several words may be in any order, but all of them have to be there.

Besides accepted data it looks into the text of the files and into items
that nobody has reviewed yet; those are marked as such.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import String, and_, cast, or_, select
from sqlalchemy.orm import Session, aliased

from ..models import (Case, Document, DocumentExtraction, Entity, EntityCandidate, Evidence, GraphFinding,
                      Hypothesis, InvestigationHypothesis, Location, Relationship)
from . import identifiers
from .language import normalize_for_match

PER_TYPE = 20      # shown per kind of result
SCANNED = 300      # read per kind, then ranked


@dataclass
class Hit:
    id: int
    result_type: str
    label: str
    sub: str
    case_id: int
    url: str
    relevance: float
    status: str | None = None
    metadata: dict | None = None


# ----------------------------------------------------------------- the query

class Query:
    """The words to look for, each with the other ways it may be written."""

    def __init__(self, text: str):
        text = re.sub(r"\s+", " ", text).strip()
        whole = self._identifier(text)
        self.words: list[list[str]] = [whole] if whole else [
            self._identifier(w) or self._spellings(w) for w in text.split(" ")]
        self.words = [w for w in self.words if w]

    @staticmethod
    def _spellings(word: str) -> list[str]:
        latin = normalize_for_match(word) if any(ord(c) > 0x2FF for c in word) else ""
        return list(dict.fromkeys(v for v in (word.lower(), latin) if v))

    @staticmethod
    def _identifier(text: str) -> list[str] | None:
        """The forms of a phone, vehicle or account number, or None."""
        if number := identifiers.phone(text):
            forms = [number]
            if len(number) == 10:  # as people write it in documents
                forms += [f"{number[:5]} {number[5:]}", f"{number[:5]}-{number[5:]}"]
            return forms
        if re.fullmatch(r"[+\d][\d\s-]{2,}", text):  # part of a number
            digits = re.sub(r"\D", "", text)
            return list(dict.fromkeys((digits, text)))
        if identifiers.RE_VEHICLE.fullmatch(text.upper()):
            number = identifiers.vehicle(text).lower()
            parts = re.findall(r"[a-z]+|\d+", number)  # as people write it in documents
            return list(dict.fromkeys((number, text.lower(), "-".join(parts), " ".join(parts))))
        return None

    def where(self, *columns):
        """Every word has to be in one of the columns."""
        return and_(*(or_(*(c.icontains(form, autoescape=True) for c in columns for form in word))
                      for word in self.words))

    def score(self, *fields: str | None) -> float:
        """How well the fields match; the first one is the title. 0 = not all
        words are there."""
        texts = [(f or "").lower() for f in fields]
        total = 0.0
        for word in self.words:
            best = 0.0
            for place, text in enumerate(texts):
                for form in word:
                    at = text.find(form)
                    if at < 0:
                        continue
                    value = 1.0 if text == form else 0.9 if at == 0 else 0.8 if not text[at - 1].isalnum() else 0.6
                    best = max(best, value - 0.25 * (place > 0))
            if not best:
                return 0.0
            total += best
        return round(total / len(self.words), 3)

    def excerpt(self, text: str, width: int = 90) -> str:
        """The part of a long text around the first word that was found."""
        low = text.lower()
        at = min((i for word in self.words for form in word if (i := low.find(form)) >= 0), default=0)
        start, end = max(0, at - width // 2), at + width
        return ("…" if start else "") + re.sub(r"\s+", " ", text[start:end]).strip() + ("…" if end < len(text) else "")


# ---------------------------------------------------------------- the search

def search(db: Session, text: str, case_ids: set[int] | None) -> list[Hit]:
    """Best results first. ``case_ids`` are the cases to look in; None = all."""
    q = Query(text)
    if not q.words:
        return []

    def rows(statement, model):
        if case_ids is not None:
            statement = statement.where((model.id if model is Case else model.case_id).in_(case_ids))
        return db.execute(statement.order_by(model.id.desc()).limit(SCANNED)).all()

    numbers = dict(db.execute(select(Case.id, Case.case_number).where(
        *([Case.id.in_(case_ids)] if case_ids is not None else []))).all())
    hits: list[Hit] = []

    def add(kind, row_id, case_id, label, sub, url, relevance, **more):
        if relevance > 0:
            parts = [sub] if kind == "case" else [sub, numbers.get(case_id)]
            hits.append(Hit(row_id, kind, label, " · ".join(p for p in parts if p), case_id, url, relevance, **more))

    for (c,) in rows(select(Case).where(q.where(Case.case_number, Case.title, Case.description)), Case):
        add("case", c.id, c.id, f"{c.case_number} — {c.title}", f"{c.status.title()} · {c.priority.title()} priority",
            f"/cases/{c.id}", q.score(c.case_number, c.title, c.description) + 0.05, status=c.status)

    # Other spellings are stored as JSON, which writes "राजेश" as \u0930\u093e...
    other_names = cast(Entity.meta, String)
    entity_words = and_(*(or_(*(c for form in word for c in (
        Entity.canonical_name.icontains(form, autoescape=True), Entity.entity_type == form,
        other_names.icontains(json.dumps(form)[1:-1], autoescape=True)))) for word in q.words))
    for (e,) in rows(select(Entity).where(entity_words), Entity):
        also = [a for a in (e.meta or {}).get("aliases") or [] if isinstance(a, str)]
        add("entity", e.id, e.case_id, e.canonical_name,
            e.entity_type.title() + (f" · also {', '.join(also[:2])}" if also else ""),
            f"/cases/{e.case_id}/entities/{e.id}",
            q.score(e.canonical_name, " ".join(also), e.entity_type), status="CONFIRMED",
            metadata={"type": e.entity_type})

    waiting = select(EntityCandidate, Document.filename).join(Document, Document.id == EntityCandidate.document_id).where(
        EntityCandidate.status.in_(("PENDING", "DEFERRED")), EntityCandidate.entity_type != "event",
        q.where(EntityCandidate.candidate_name))
    seen = set()
    for c, filename in rows(waiting, EntityCandidate):
        key = (c.document_id, c.entity_type, c.candidate_name.lower())
        if key not in seen:
            seen.add(key)
            add("candidate", c.id, c.case_id, c.candidate_name, f"{c.entity_type.title()} · in {filename}",
                f"/cases/{c.case_id}/documents/{c.document_id}", q.score(c.candidate_name) - 0.1, status=c.status)

    files = select(Document, DocumentExtraction.original_text, DocumentExtraction.normalized_text).join(
        DocumentExtraction, DocumentExtraction.document_id == Document.id, isouter=True).where(or_(
            q.where(Document.filename), q.where(DocumentExtraction.original_text),
            q.where(DocumentExtraction.normalized_text)))
    for d, original, latin in rows(files, Document):
        by_name = q.score(d.filename)
        text_found = next((t for t in (original, latin) if t and q.score(t)), None)
        add("document", d.id, d.case_id, d.filename, q.excerpt(text_found) if text_found else d.file_type.upper(),
            f"/cases/{d.case_id}/documents/{d.id}", by_name or 0.55, status=d.processing_status)

    a, b = aliased(Entity), aliased(Entity)
    links = select(Relationship, a.canonical_name, b.canonical_name).join(a, a.id == Relationship.source_entity_id).join(
        b, b.id == Relationship.target_entity_id).where(q.where(a.canonical_name, b.canonical_name,
                                                                Relationship.relationship_type))
    for r, source, target in rows(links, Relationship):
        what = r.relationship_type.replace("_", " ").lower()
        add("relationship", r.id, r.case_id, f"{source} — {what} — {target}", (r.meta or {}).get("source_snippet") or "",
            f"/cases/{r.case_id}/graph?relationship={r.id}", q.score(f"{source} {target}", what) - 0.15, status="CONFIRMED")

    for (e,) in rows(select(Evidence).where(q.where(Evidence.description, Evidence.source_reference)), Evidence):
        add("evidence", e.id, e.case_id, e.description or e.source_reference or f"Evidence {e.id}",
            e.evidence_type.replace("_", " "), f"/cases/{e.case_id}/evidence?evidence={e.id}",
            q.score(e.description, e.source_reference) - 0.3, status="CONFIRMED")

    # Every analysis keeps its findings; the newest one with a title counts.
    titles = set()
    for (f,) in rows(select(GraphFinding).where(GraphFinding.status != "DISMISSED",
                                                q.where(GraphFinding.title, GraphFinding.summary)), GraphFinding):
        if (f.case_id, f.title) not in titles:
            titles.add((f.case_id, f.title))
            add("finding", f.id, f.case_id, f.title, f.finding_type.replace("_", " ").capitalize(),
                f"/cases/{f.case_id}/investigation", q.score(f.title, f.summary) - 0.05, status=f.status)
    for model in (InvestigationHypothesis, Hypothesis):
        for (h,) in rows(select(model).where(q.where(model.title, model.description)), model):
            if (h.case_id, h.title) not in titles:
                titles.add((h.case_id, h.title))
                add("hypothesis", h.id, h.case_id, h.title, h.status.capitalize(), f"/cases/{h.case_id}/hypotheses",
                    q.score(h.title, h.description) - 0.05, status=h.status)

    for (p,) in rows(select(Location).where(q.where(Location.name)), Location):
        add("location", p.id, p.case_id, p.name, "" if p.latitude is None else f"{p.latitude:.4f}, {p.longitude:.4f}",
            f"/cases/{p.case_id}/map?location={p.id}", q.score(p.name) - 0.05, status="CONFIRMED")

    hits.sort(key=lambda h: (-h.relevance, h.result_type, h.label))
    shown: dict[str, int] = defaultdict(int)
    best = []
    for h in hits:
        shown[h.result_type] += 1
        if shown[h.result_type] <= PER_TYPE:
            best.append(h)
    return best
