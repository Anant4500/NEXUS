"""Case data access.

Everything the case API needs lives here so the router and service layers
stay thin: list/detail with aggregate counts, sub-resource reads, the
cross-case entity check, and case creation.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models import (Case, CaseMember, Contradiction, Document, Entity, Evidence,
                      Hypothesis, InvestigationGap, Location, Relationship,
                      CaseAnalysisRun, GraphFinding, InvestigationHypothesis, TimelineEvent, User)


_CASE_OPTIONS = [
    selectinload(Case.documents), selectinload(Case.entities),
    selectinload(Case.relationships_), selectinload(Case.evidence),
    selectinload(Case.evidence).selectinload(Evidence.document),
    selectinload(Case.timeline_events), selectinload(Case.locations),
    selectinload(Case.hypotheses), selectinload(Case.contradictions),
    selectinload(Case.gaps),
]


def list_cases(db: Session, only_ids: list[int] | None = None) -> list[Case]:
    """The cases alone, without what is in them. ``only_ids=None``: all."""
    q = select(Case).order_by(Case.updated_at.desc(), Case.id.desc())
    if only_ids is not None:
        q = q.where(Case.id.in_(only_ids))
    return list(db.scalars(q).unique())


def get_case(db: Session, case_id: int) -> Case | None:
    q = (select(Case).where(Case.id == case_id).options(*_CASE_OPTIONS))
    return db.scalars(q).first()


def next_case_number(db: Session) -> str:
    """The next CASE-<year>-<number> for the current year."""
    prefix = f"CASE-{datetime.now():%Y}-"
    taken = db.scalars(select(Case.case_number).where(Case.case_number.startswith(prefix)))
    numbers = [int(n[len(prefix):]) for n in taken if n[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


def create_case(db: Session, *, case_number: str, title: str,
                description: str | None, status: str, priority: str,
                user: User | None) -> Case:
    case = Case(case_number=case_number.upper(), title=title, description=description,
                status=status, priority=priority, created_by=user.id if user else None,
                is_synthetic=False)
    if user is not None:   # whoever opens a case leads it
        case.members.append(CaseMember(user_id=user.id, role="LEAD", added_by=user.id))
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


def counts(db: Session, case_ids: list[int]) -> dict[int, dict[str, int]]:
    """How much is in each case. The database counts; nothing is loaded.

    Contradictions, hypotheses and gaps are those of the last analysis that
    nobody dismissed, and those written down by hand."""
    out = {i: dict.fromkeys(("documents", "entities", "relationships", "evidence", "timeline_events", "locations",
                             "hypotheses", "contradictions", "gaps"), 0) for i in case_ids}

    def add(key: str, query) -> None:
        for case_id, n in db.execute(query):
            out[case_id][key] += n

    def per_case(model, *where):
        return select(model.case_id, func.count()).where(model.case_id.in_(case_ids), *where).group_by(model.case_id)

    for key, model in (("documents", Document), ("entities", Entity), ("relationships", Relationship),
                       ("evidence", Evidence), ("timeline_events", TimelineEvent), ("locations", Location)):
        add(key, per_case(model))
    add("contradictions", per_case(Contradiction, Contradiction.status == "OPEN"))
    add("gaps", per_case(InvestigationGap, InvestigationGap.status == "OPEN"))
    add("hypotheses", per_case(Hypothesis, Hypothesis.status.in_(("OPEN", "SUPPORTED"))))
    add("hypotheses", per_case(InvestigationHypothesis, InvestigationHypothesis.status != "DISMISSED",
                               InvestigationHypothesis.hypothesis_type == "INVESTIGATOR"))

    done = CaseAnalysisRun.status.in_(("COMPLETED", "NO_CHANGES"))
    last = select(CaseAnalysisRun.case_id, func.max(CaseAnalysisRun.version).label("version")).where(
        CaseAnalysisRun.case_id.in_(case_ids), done).group_by(CaseAnalysisRun.case_id).subquery()

    def of_last_run(model, *where):
        return (select(model.case_id, func.count())
                .join(last, last.c.case_id == model.case_id)
                .join(CaseAnalysisRun, (CaseAnalysisRun.case_id == last.c.case_id)
                      & (CaseAnalysisRun.version == last.c.version))
                .where(model.status != "DISMISSED", model.graph_version == CaseAnalysisRun.graph_version, *where)
                .group_by(model.case_id))

    add("contradictions", of_last_run(GraphFinding, GraphFinding.finding_type == "CONTRADICTION"))
    add("gaps", of_last_run(GraphFinding, GraphFinding.finding_type == "INVESTIGATION_GAP"))
    add("hypotheses", of_last_run(InvestigationHypothesis, InvestigationHypothesis.hypothesis_type != "INVESTIGATOR"))
    return out


def rows_by_id(db: Session, model, ids) -> dict:
    """id -> row. Ids without a row are simply not in it."""
    wanted = sorted(set(ids))
    if not wanted:
        return {}
    return {row.id: row for row in db.scalars(select(model).where(model.id.in_(wanted)))}


def count_rows(db: Session, model, *where) -> int:
    """How many rows there are. The database counts; nothing is loaded."""
    return db.scalar(select(func.count()).select_from(model).where(*where))


def latest_event_times(db: Session, case_ids: list[int]) -> dict[int, datetime]:
    return dict(db.execute(select(TimelineEvent.case_id, func.max(TimelineEvent.timestamp)).where(
        TimelineEvent.case_id.in_(case_ids), TimelineEvent.timestamp.is_not(None)).group_by(TimelineEvent.case_id)).all())


def cross_case_links(db: Session, case: Case,
                     visible_ids: set[int]) -> list[dict]:
    """Other cases sharing an entity name (case-insensitive) with this one,
    among ``visible_ids`` (the cases the caller may see).

    A deliberately simple, explainable definition of "cross-case
    connection" for the foundation stage: same canonical name across cases.
    The later entity-resolution stage will replace this with identity
    matching, but it already answers the question on real data.
    """
    names = {e.canonical_name.strip().lower(): e.canonical_name
             for e in case.entities}
    if not names:
        return []

    other_cases = (
        db.scalars(select(Case)
                   .where(Case.id != case.id, Case.id.in_(visible_ids))
                   .options(selectinload(Case.entities)))
        .unique()
    )
    links: list[dict] = []
    for other in other_cases:
        shared = sorted(
            {e.canonical_name for e in other.entities
             if e.canonical_name.strip().lower() in names},
            key=str.lower,
        )
        if shared:
            links.append({"case_id": other.id, "case_number": other.case_number,
                          "title": other.title, "status": other.status,
                          "shared_entities": shared})
    links.sort(key=lambda l: (-len(l["shared_entities"]), l["case_number"]))
    return links


# ------------------------------------------------------------ sub-resources

def documents(db: Session, case: Case) -> list[Document]:
    return sorted(case.documents, key=lambda d: d.uploaded_at)


def entities(db: Session, case: Case) -> list[Entity]:
    return sorted(case.entities, key=lambda e: (e.entity_type, e.canonical_name.lower()))


def entity_ref(entity: Entity) -> dict:
    """The few words that name an entity inside another answer."""
    return {"id": entity.id, "entity_type": entity.entity_type,
            "canonical_name": entity.canonical_name}


def entity_degrees(case: Case) -> dict[int, int]:
    """Link count per entity, from the case's already-loaded relationships."""
    degrees: dict[int, int] = {}
    for r in case.relationships_:
        degrees[r.source_entity_id] = degrees.get(r.source_entity_id, 0) + 1
        degrees[r.target_entity_id] = degrees.get(r.target_entity_id, 0) + 1
    return degrees


def relationships(db: Session, case: Case) -> list[Relationship]:
    labels = {e.id: e.canonical_name for e in case.entities}
    for r in case.relationships_:
        r.source_label = labels.get(r.source_entity_id, "")
        r.target_label = labels.get(r.target_entity_id, "")
    return sorted(case.relationships_, key=lambda r: (r.relationship_type, r.id))


def evidence(db: Session, case: Case) -> list[Evidence]:
    return sorted(case.evidence, key=lambda e: e.id)


def timeline_events(db: Session, case: Case) -> list[TimelineEvent]:
    return sorted(case.timeline_events,
                  key=lambda e: (e.timestamp is None, e.timestamp or datetime.min, e.id))


def locations(db: Session, case: Case) -> list[Location]:
    return sorted(case.locations, key=lambda l: l.name.lower())


def hypotheses(db: Session, case: Case) -> list[Hypothesis]:
    return sorted(case.hypotheses, key=lambda h: (-(h.score or 0), h.id))


def contradictions(db: Session, case: Case) -> list[Contradiction]:
    return sorted(case.contradictions, key=lambda c: c.id)


def gaps(db: Session, case: Case) -> list[InvestigationGap]:
    return sorted(case.gaps, key=lambda g: g.id)

