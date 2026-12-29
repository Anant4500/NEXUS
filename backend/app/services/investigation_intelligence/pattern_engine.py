"""Suspicious patterns in the accepted call, tower and bank records of a case.

SHORT_LIVED_PHONE   a phone with very few contacts, used for a short time
MONEY_CIRCLE        money that comes back to the account it started from
SPLIT_PAYMENTS      many payments just under Rs 50,000 into one account
SEEN_TOGETHER       two phones again and again at the same places together
UNUSUAL_DAY         a day with far more calls than usual for a phone

Each result states the rule, the numbers behind it, and harmless explanations
worth ruling out. A wrong suspicion costs an investigator hours, and it can
cost a person their liberty, so the rules are strict and say what they cannot
know. In particular, a phone is judged only by **its own** call record: in the
record of phone A, every other phone seems to talk to A alone.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import islice

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import EntityCandidate, Relationship, RelationshipCandidate
from ..table_extraction import EPOCH, format_amount
from .data import Stage4Data

FEW_CONTACTS, SHORT_USE_DAYS, FEWEST_CALLS = 3, 25, 5
CIRCLE_STEPS, CIRCLE_SMALLEST = 5, 10_000
LIMIT, JUST_UNDER, SPLIT_COUNT, SPLIT_DAYS = 50_000, 0.85, 5, 30
TOGETHER_MINUTES, TOGETHER_DAYS, TOGETHER_PLACES = 60, 3, 2
UNUSUAL_Z, UNUSUAL_CALLS, UNUSUAL_ACTIVE_DAYS = 2.5, 10, 7
MOST_PER_KIND = 5

METHOD = "suspicious-patterns v1 (fixed rules over accepted call, tower and bank records)"


@dataclass
class Pattern:
    kind: str
    severity: str                       # HIGH | MEDIUM
    title: str
    summary: str
    explanation: list[str]
    entity_ids: list[int]
    relationship_ids: list[int] = field(default_factory=list)
    evidence_ids: list[int] = field(default_factory=list)
    details: dict = field(default_factory=dict)


@dataclass
class Link:
    """One accepted link with everything all files say about it."""
    id: int
    type: str
    source: int
    target: int
    evidence_id: int | None
    days: Counter = field(default_factory=Counter)     # date -> calls/records that day
    seconds: Counter = field(default_factory=Counter)  # date -> time talked
    messages: Counter = field(default_factory=Counter)  # date -> how many of them were messages
    undated: int = 0                                   # records without a readable date
    times: Counter = field(default_factory=Counter)    # minutes since EPOCH -> how often
    payments: Counter = field(default_factory=Counter)  # (date, amount, cash) -> how often

    @property
    def count(self) -> int:
        return sum(self.days.values()) + self.undated


def _load(db: Session, d: Stage4Data) -> tuple[list[Link], set[int], dict[int, Counter], dict[int, list[int]], dict]:
    """(links, phones whose own record is in the case, cash paid in per
    account, the evidence for that cash, payments without the other side)"""
    by_candidate: dict[int, Relationship] = {}
    links: dict[int, Link] = {}
    for r in db.scalars(select(Relationship).where(Relationship.case_id == d.case_id)):
        meta = r.meta or {}
        links[r.id] = Link(r.id, r.relationship_type, r.source_entity_id, r.target_entity_id,
                            meta.get("source_evidence_id"))
        for record in meta.get("records", []):
            by_candidate[record["candidate_id"]] = r
    for c in db.scalars(select(RelationshipCandidate).where(
            RelationshipCandidate.case_id == d.case_id, RelationshipCandidate.status == "ACCEPTED")):
        row, details = by_candidate.get(c.id), c.details or {}
        if row is None or "kind" not in details:
            continue
        link = links[row.id]
        # The records of both phones list the same calls, and the files of two
        # months list different ones. Per day the larger count is right for both.
        for day in details["days"]:
            date = day["first"][:10]
            link.days[date] = max(link.days[date], day["count"])
            link.seconds[date] = max(link.seconds[date], day["seconds"])
            link.messages[date] = max(link.messages[date], day["messages"])
        link.undated = max(link.undated, details["count"] - sum(day["count"] for day in details["days"]))
        for minute, n in Counter(details.get("times", [])).items():
            link.times[minute] = max(link.times[minute], n)
        for payment, n in Counter(map(tuple, details.get("payments", []))).items():
            link.payments[payment] = max(link.payments[payment], n)

    own_record: set[int] = set()
    cash_in: dict[int, Counter] = defaultdict(Counter)
    cash_evidence: dict[int, list[int]] = defaultdict(list)
    unnamed: dict[tuple[int, str], Counter] = defaultdict(Counter)
    unnamed_evidence: dict[tuple[int, str], list[int]] = defaultdict(list)
    for c in db.scalars(select(EntityCandidate).where(
            EntityCandidate.case_id == d.case_id, EntityCandidate.status == "ACCEPTED",
            EntityCandidate.entity_type.in_(("phone", "account")))):
        details = c.details or {}
        if details.get("own_record"):
            own_record.add(c.accepted_entity_id)
        if details.get("cash_in"):
            cash_evidence[c.accepted_entity_id] += d.evidence_index.get(f"candidate:{c.id}", [])
        for payment, n in Counter(map(tuple, details.get("cash_in", []))).items():
            total = cash_in[c.accepted_entity_id]
            total[payment] = max(total[payment], n)
        for way in ("in", "out"):
            for payment, n in Counter(map(tuple, details.get(f"unnamed_{way}", []))).items():
                total = unnamed[c.accepted_entity_id, way]
                total[payment] = max(total[payment], n)
            if details.get(f"unnamed_{way}"):
                unnamed_evidence[c.accepted_entity_id, way] += d.evidence_index.get(f"candidate:{c.id}", [])
    found = {}
    for (account, way), payments in unnamed.items():
        if left := _not_elsewhere(payments, [x for x in links.values() if account == (x.target if way == "in" else x.source)]):
            found[account, way] = (left, unnamed_evidence[account, way])
    return list(links.values()), own_record, cash_in, cash_evidence, found


def _not_elsewhere(payments: Counter, links: list[Link]) -> Counter:
    """The payments of a statement that no transfer of the case explains. A list
    of transfers may hold the same payment with its other side, and the bank may
    have booked it a day later. It must not be counted twice."""
    known: Counter = Counter()
    for x in links:
        for (date, amount, _), n in x.payments.items():
            known[date, amount] += n
    left: Counter = Counter()
    for shift in (0, 1, -1):
        left = Counter()
        for (date, amount), n in sorted(payments.items()):
            other = ((datetime.fromisoformat(date) - timedelta(days=shift)).date().isoformat(), amount)
            same = min(n, known[other])
            known[other] -= same
            if n > same:
                left[date, amount] = n - same
        payments = left
    return left


class CaseRecords:
    """The accepted links of a case with everything the files say about them."""

    def __init__(self, db: Session, d: Stage4Data):
        self.links, self.own_record, self.cash_in, self.cash_evidence, self.unnamed = _load(db, d)
        self.name = {e.id: e.canonical_name for e in d.entities}
        self.kind = {e.id: e.entity_type for e in d.entities}
        self.owners: dict[int, list[int]] = defaultdict(list)
        for link in self.links:
            if link.type == "OWNS":
                self.owners[link.target].append(link.source)

    def called(self, entity_id: int) -> str:
        """"9822044117 (Vikram Rao)" - with its owner, when that is accepted."""
        owners = [self.name[o] for o in self.owners.get(entity_id, []) if o in self.name]
        return self.name[entity_id] + (f" ({', '.join(owners)})" if owners else "")

    def calls_of(self, phone: int) -> list[Link]:
        return [x for x in self.links if x.type in ("CALLED", "MESSAGED") and phone in (x.source, x.target)]


def _evidence(links) -> tuple[list[int], list[int]]:
    return [x.id for x in links], sorted({x.evidence_id for x in links if x.evidence_id})


def _nice(date: str) -> str:
    d = datetime.fromisoformat(date)
    return f"{d.day} {d:%b %Y}"


# -------------------------------------------------------------------- phones

def _short_lived_phones(case: CaseRecords) -> list[Pattern]:
    found = []
    for phone in sorted(case.own_record):
        links = case.calls_of(phone)
        days = sorted({day for x in links for day in x.days})
        calls = sum(sum(x.days.values()) for x in links)
        contacts = {x.target if x.source == phone else x.source for x in links}
        if not days or calls < FEWEST_CALLS or len(contacts) > FEW_CONTACTS:
            continue
        span = (datetime.fromisoformat(days[-1]) - datetime.fromisoformat(days[0])).days + 1
        if span > SHORT_USE_DAYS:
            continue
        others = sorted({case.name[x.target] for o in case.owners.get(phone, []) for x in case.links
                         if x.type == "OWNS" and x.source == o and x.target != phone
                         and case.kind.get(x.target) == "phone"})
        ids, evidence = _evidence(links)
        found.append(Pattern(
            "SHORT_LIVED_PHONE", "HIGH" if others else "MEDIUM",
            f"Possible throwaway phone: {case.called(phone)}",
            f"Only {len(contacts)} contact{'s' * (len(contacts) > 1)} and {calls} calls or messages in {span} days "
            f"({_nice(days[0])} to {_nice(days[-1])}).",
            [f"Contacts: {', '.join(sorted(case.called(c) for c in contacts))}.",
             *([f"The same person also has {', '.join(others)}."] if others else []),
             f"Rule: its own call record shows at most {FEW_CONTACTS} contacts within {SHORT_USE_DAYS} days and at "
             f"least {FEWEST_CALLS} calls. Calls with banks and companies are not counted.",
             "Rule out: the record covers only part of the time the phone was used, or it is a new, spare or "
             "family phone."],
            [phone, *sorted(contacts)], ids, evidence,
            {"contacts": len(contacts), "calls": calls, "days": span}))
    return found


def _unusual_days(case: CaseRecords) -> list[Pattern]:
    found = []
    for phone in sorted(case.own_record):
        links = case.calls_of(phone)
        per_day: Counter = Counter()
        for x in links:
            per_day.update(x.days)
        if len(per_day) < UNUSUAL_ACTIVE_DAYS:
            continue
        for day, n in per_day.items():
            # compared with the other days, or one extreme day hides itself
            rest = [v for k, v in per_day.items() if k != day]
            usual, spread = statistics.mean(rest), max(statistics.pstdev(rest), 1.0)
            z = (n - usual) / spread
            if n < UNUSUAL_CALLS or z < UNUSUAL_Z:
                continue
            busy = sorted((x for x in links if x.days[day]), key=lambda x: -x.days[day])
            partners = [f"{case.called(x.target if x.source == phone else x.source)} ({x.days[day]})" for x in busy[:3]]
            ids, evidence = _evidence(busy)
            found.append(Pattern(
                "UNUSUAL_DAY", "MEDIUM", f"Unusually many calls on {_nice(day)}: {case.called(phone)}",
                f"{n} calls and messages that day; on its other days the phone had {usual:.1f} on average.",
                [f"Most with: {', '.join(partners)}.",
                 f"Rule: at least {UNUSUAL_CALLS} calls and {UNUSUAL_Z} standard deviations above the other "
                 f"{len(rest)} days with calls (here {z:.1f}).",
                 "Rule out: a festival, a family event or work. Compare the day with what happened in the case."],
                [phone, *{x.target if x.source == phone else x.source for x in busy[:3]}], ids[:20], evidence[:20],
                {"date": day, "calls": n, "usual": round(usual, 1), "z": round(z, 1)}))
    return sorted(found, key=lambda p: -p.details["z"])


def _seen_together(case: CaseRecords) -> list[Pattern]:
    at_place: dict[int, list[tuple[int, int]]] = defaultdict(list)
    link_of = {}
    for x in case.links:
        if x.type == "LOCATED_AT" and x.times:
            link_of[x.source, x.target] = x
            at_place[x.target] += [(t, x.source) for t in x.times]
    meetings: dict[tuple[int, int], dict] = defaultdict(dict)  # pair -> {(day, place): minute}
    for place, visits in at_place.items():
        visits.sort()
        start = 0
        for i, (t, who) in enumerate(visits):
            while visits[start][0] < t - TOGETHER_MINUTES:
                start += 1
            day = (EPOCH + timedelta(minutes=t)).date().isoformat()
            for _, other in visits[start:i]:
                if other != who:
                    meetings[min(who, other), max(who, other)].setdefault((day, place), t)
    found = []
    for (a, b), spots in meetings.items():
        days, places = {d for d, _ in spots}, {p for _, p in spots}
        if len(days) < TOGETHER_DAYS or len(places) < TOGETHER_PLACES:
            continue
        calls = sum(sum(x.days.values()) for x in case.calls_of(a) if b in (x.source, x.target))
        ids, evidence = _evidence([link_of[who, p] for who in (a, b) for p in places if (who, p) in link_of])
        shown = [f"{_nice((EPOCH + timedelta(minutes=t)).isoformat())}, {(EPOCH + timedelta(minutes=t)):%H:%M} at {case.name[p]}"
                 for (_, p), t in sorted(spots.items(), key=lambda kv: kv[1])[:6]]
        found.append(Pattern(
            "SEEN_TOGETHER", "MEDIUM" if calls >= 10 else "HIGH",
            f"Repeatedly at the same places: {case.called(a)} and {case.called(b)}",
            f"Within {TOGETHER_MINUTES} minutes at the same place on {len(days)} days, at {len(places)} different places.",
            [f"For example {'; '.join(shown)}.",
             (f"They also called each other {calls} times, so being together is less surprising." if calls >= 10 else
              f"Calls between them in the case: {calls}. Two phones that travel together but hardly call are worth a "
              "closer look."),
             f"Rule: at least {TOGETHER_DAYS} days and {TOGETHER_PLACES} places within {TOGETHER_MINUTES} minutes.",
             "Rule out: one person carrying both phones, the same home or workplace, or a large tower area."],
            [a, b, *sorted(places)], ids, evidence, {"days": len(days), "places": len(places), "calls": calls}))
    return sorted(found, key=lambda p: (p.severity != "HIGH", -p.details["days"]))


# --------------------------------------------------------------------- money

def _money_circles(case: CaseRecords) -> list[Pattern]:
    paid = nx.DiGraph()
    for x in case.links:
        if x.type == "TRANSFERRED_TO" and x.payments:
            total = sum(amount * n for (_, amount, _), n in x.payments.items())
            if total >= CIRCLE_SMALLEST:
                paid.add_edge(x.source, x.target, link=x, total=total, days=sorted({p[0] for p in x.payments}))

    def in_order(cycle: list[int]) -> list[int] | None:
        """Turn the circle so that every step can follow the one before it."""
        for turn in range(len(cycle)):
            path = cycle[turn:] + cycle[:turn]
            now = ""
            for a, b in zip(path, path[1:] + path[:1]):
                now = next((day for day in paid[a][b]["days"] if day >= now), None)
                if now is None:
                    break
            else:
                return path
        return None

    found = []
    for cycle in islice(nx.simple_cycles(paid, length_bound=CIRCLE_STEPS), 20_000):
        path = in_order(cycle) if len(cycle) >= 3 else None
        if not path:
            continue
        steps = [paid[a][b] for a, b in zip(path, path[1:] + path[:1])]
        smallest = min(s["total"] for s in steps)
        ids, evidence = _evidence([s["link"] for s in steps])
        found.append(Pattern(
            "MONEY_CIRCLE", "HIGH", f"Money returns to {case.called(path[0])} through {len(path) - 1} other accounts",
            f"Up to {format_amount(smallest)} could have gone all the way round.",
            [*(f"{format_amount(s['total'])} from {case.called(a)} to {case.called(b)}, "
               f"{_nice(s['days'][0])}" + (f" to {_nice(s['days'][-1])}" if s["days"][0] != s["days"][-1] else "")
               for s, a, b in zip(steps, path, path[1:] + path[:1])),
             f"Rule: a circle of 3 to {CIRCLE_STEPS} accounts, at least {format_amount(CIRCLE_SMALLEST)} in every step, "
             "and each step possible after the one before.",
             "Rule out: loans and repayments, or ordinary business between firms that buy from each other."],
            list(path), ids, evidence, {"accounts": len(path), "smallest_step": smallest}))
    # Where many accounts pay each other, the same payments are part of many
    # circles. Only the largest of them is a lead of its own.
    chosen: list[Pattern] = []
    for p in sorted(found, key=lambda p: (-p.details["smallest_step"], len(p.relationship_ids))):
        steps = set(p.relationship_ids)
        if all(2 * len(steps.intersection(c.relationship_ids)) < len(steps) for c in chosen):
            chosen.append(p)
    return chosen


def _split_payments(case: CaseRecords) -> list[Pattern]:
    into: dict[int, list[tuple[str, float, bool | None, Link | None]]] = defaultdict(list)
    for x in case.links:
        if x.type == "TRANSFERRED_TO":
            for (day, amount, cash), n in x.payments.items():
                into[x.target] += [(day, amount, cash, x)] * n
    for account, deposits in case.cash_in.items():
        for (day, amount), n in deposits.items():
            into[account] += [(day, amount, True, None)] * n
    found = []
    for account, payments in into.items():
        # A payment that is known not to be cash has no cash limit to avoid.
        near = sorted((p for p in payments if LIMIT * JUST_UNDER <= p[1] < LIMIT and p[2] is not False),
                      key=lambda p: p[0])
        best: list = []
        start = 0
        for i, p in enumerate(near):
            while (datetime.fromisoformat(p[0]) - datetime.fromisoformat(near[start][0])).days >= SPLIT_DAYS:
                start += 1
            best = max(best, near[start:i + 1], key=len)
        if len(best) < SPLIT_COUNT:
            continue
        links = list({p[3].id: p[3] for p in best if p[3]}.values())
        cash = all(p[2] for p in best)
        total = sum(p[1] for p in best)
        ids, evidence = _evidence(links)
        if any(p[3] is None for p in best):  # cash paid in is a fact about the account, not a link
            evidence = sorted({*evidence, *case.cash_evidence[account]})
        payers = sorted({case.called(x.source) for x in links})
        found.append(Pattern(
            "SPLIT_PAYMENTS", "HIGH" if cash else "MEDIUM",
            f"Payments just under {format_amount(LIMIT)}: {case.called(account)}",
            f"{len(best)} {'cash ' if cash else ''}payments between {format_amount(LIMIT * JUST_UNDER)} and "
            f"{format_amount(LIMIT)} from {_nice(best[0][0])} to {_nice(best[-1][0])}, {format_amount(total)} together.",
            [*([f"Paid by: {', '.join(payers[:6])}."] if payers else []),
             f"Amounts: {', '.join(format_amount(p[1]) for p in best[:12])}{' ...' if len(best) > 12 else ''}.",
             f"Banks ask for a PAN for cash deposits above {format_amount(LIMIT)}, so sums are sometimes split to "
             "stay below it." + ("" if cash else " The file does not say that these payments were cash."),
             f"Rule: at least {SPLIT_COUNT} such payments into one account within {SPLIT_DAYS} days.",
             "Rule out: rent, salary, instalments or sales with a fixed price."],
            [account, *sorted({x.source for x in links})], ids, evidence,
            {"payments": len(best), "total": total, "cash": cash}))
    return sorted(found, key=lambda p: (p.severity != "HIGH", -p.details["payments"]))


def detect_patterns(db: Session, d: Stage4Data) -> tuple[list[Pattern], dict]:
    """(patterns, what could be checked)"""
    case = CaseRecords(db, d)
    found = []
    for rule in (_split_payments, _money_circles, _short_lived_phones, _seen_together, _unusual_days):
        found += rule(case)[:MOST_PER_KIND]
    return found, {
        "phones_with_own_record": len(case.own_record),
        "accounts_with_payments": len({x.target for x in case.links if x.payments} | set(case.cash_in)),
        "phones_with_places": len({x.source for x in case.links if x.type == "LOCATED_AT" and x.times}),
    }
