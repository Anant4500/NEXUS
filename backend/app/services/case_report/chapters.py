"""The chapters of a report, in the order they are read.

The analysis stores its results with internal numbers ("event 34"). A reader
of the report cannot look those up, so each result is written out here from
the same facts, together with the file and the row, line or page it is in.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from ...models import GraphFinding
from ..case_team import list_team
from ..table_extraction import EPOCH, format_amount, format_seconds
from . import picture
from .facts import OWNS, Facts, clock, day, moment
from .layout import AMBER, Sheet, bullets, esc, mostly_rtl, para

MOST_ROWS, MOST_EVENTS, MOST_PHONES, MOST_PAIRS = 40, 150, 6, 15
CALLS, MONEY = ("CALLED", "MESSAGED"), ("TRANSFERRED_TO", "TRANSACTED_WITH")
READ_AS = {"calls": "Call record", "transfers": "Bank transactions", "statement": "Bank statement",
           "towers": "Tower records", "list": "List of names and numbers"}
KINDS = {"pdf": "PDF", "txt": "Text", "png": "Picture or scan", "jpg": "Picture or scan", "jpeg": "Picture or scan",
         "tif": "Picture or scan", "tiff": "Picture or scan", "csv": "Table", "xlsx": "Excel table", "fir": "FIR",
         "cdr": "Call record"}
LINKS = {"CALLED": "called", "TRANSACTED_WITH": "paid each other", "TRANSFERRED_TO": "paid", "CO_NAMED_IN":
         "named together", "COMMUNICATED_WITH": "were in touch", "CONNECTED_TO": "connected", "LINKED_TO_ORG":
         "belongs to the organisation", "ASSOCIATED_WITH": "associated"}
LANGUAGES = {"hi": "Hindi", "mr": "Marathi", "ur": "Urdu"}


def many(n: int, one: str, more: str = "") -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def talks(count: int, texts: int) -> str:
    """"3 calls", "2 messages" or "3 calls and 2 messages\""""
    return " and ".join(many(n, one) for n, one in ((count - texts, "call"), (texts, "message")) if n)


def quote(text: str, most: int = 400) -> str:
    text = " ".join((text or "").split())
    return esc(text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " …")


def period(days) -> str:
    days = sorted(days)
    if not days:
        return ""
    first, last = day(days[0]), day(days[-1])
    return first if first == last else f"{first[:-5] if first[-4:] == last[-4:] else first} to {last}"


def source_line(text: str) -> str:
    return para(f"Source: {text}", "tiny")


def shown(n: int, total: int, what: str) -> str:
    return "" if n >= total else f"The {n} {what} are listed, out of {total:,}."


# ------------------------------------------------------------------ first page

def first_page(s: Sheet, f: Facts, made: dict, titles: list[str]) -> None:
    case = f.case
    s.text(para(f"Investigation report {made['number']} · {esc(case.case_number)}", "small muted"), 3)
    s.text(para(esc(case.title), "title"), 10)
    team = [] if case.is_synthetic else list_team(f.db, case)
    leads = ", ".join(m["name"] for m in team if m["team_role"] == "LEAD")
    facts = [("Status", case.status.replace("_", " ").capitalize()), ("Priority", case.priority.capitalize()),
             ("Opened", clock(case.created_at) + (f", by {case.created_by_name}" if case.created_by_name else "")),
             ("Led by", leads or "Nobody (demonstration case)" * bool(case.is_synthetic) or "Nobody"),
             ("Report made", f"{clock(made['at'])}, by {made['by']}")]
    s.text("".join(para(f'<span style="color:#5f6b7a">{k}:</span> {esc(v)}') for k, v in facts), 10)
    if case.description:
        s.text(para(quote(case.description, 3000)), 12)

    patterns, conflicts = f.found("SUSPICIOUS_PATTERN"), f.found("CONTRADICTION")
    known = f.analysed
    s.tiles([(f"{len(f.documents):,}", "Files"),
             (f"{len(f.of_kind('person', 'organization')):,}", "People and organisations"),
             (f"{len(f.of_kind('phone')):,}", "Phones"), (f"{len(f.of_kind('account')):,}", "Accounts"),
             (f"{len(patterns)}" if known else "–", "Suspicious patterns"),
             (f"{len(conflicts) + len(f.noted_contradictions)}" if known or f.noted_contradictions else "–",
              "Contradictions")])

    first = sorted(patterns + conflicts, key=lambda x: ((x.details or {}).get("severity") != "HIGH",
                                                        x.finding_type != "SUSPICIOUS_PATTERN", x.id))[:6]
    stands_out = [in_short(f, x) for x in first]
    stands_out += [(x.title, "") for x in sorted(f.noted_contradictions, key=lambda x: (x.severity != "HIGH", x.id))]
    if stands_out:
        s.heading("What stands out", 2)
        s.text(bullets([f"<b>{esc(title)}.</b> {esc(text)}" for title, text in stands_out[:6]]), 9)
    elif known:
        s.heading("What stands out", 2)
        s.text(para("The analysis found no suspicious patterns and no contradictions in the accepted data."), 9)

    notes = ["Patterns and contradictions are leads to check. They are not proof against anyone."]
    if not known:
        notes.append({
            "stale": "<b>The analysis is out of date.</b> Data was added or changed after it. Its results are "
                     "therefore not in this report. Run the analysis and make a new report.",
            "insufficient": "There is too little accepted data for an analysis."}.get(
                f.state, "<b>The analysis has not been run.</b> This report shows only what is in the files. Run the "
                         "analysis and make a new report."))
    if f.waiting or f.open_matches:
        files = ", ".join(f"F{f.number[i]}" for i in sorted(f.waiting, key=f.number.get)[:12])
        notes.append(f"<b>{many(sum(f.waiting.values()), 'item')} not reviewed yet</b> and not in this report"
                     + (f" (from {files})." if files else "."))
    failed = [d for d in f.documents if d.processing_status == "FAILED"]
    unread = [d for d in f.documents if d.processing_status in ("UPLOADED", "PROCESSING")]
    for docs, what in ((failed, "could not be read"), (unread, "not read yet")):
        if docs:
            notes.append(f"<b>{many(len(docs), 'file')} {what}:</b> "
                         + ", ".join(f"F{f.number[d.id]} {esc(d.filename)}" for d in docs[:8])
                         + (" and more" if len(docs) > 8 else "") + ".")
    if f.dismissed:
        notes.append(f"{many(f.dismissed, 'result')} of the analysis the team dismissed "
                     f"{'is' if f.dismissed == 1 else 'are'} left out.")
    notes.append("F1, F2 and so on are the files of the case, listed in the chapter “Files”. Times are printed as "
                 "they are written in the files.")
    s.box(para("Before you use this report", "h3") + bullets(notes), AMBER, "#d99a1c", 12)
    s.heading("Contents", 2)
    s.contents(len(titles))


# ------------------------------------------------------------- team and files

def team(s: Sheet, f: Facts) -> None:
    s.table([("Name", 3, ""), ("On this case", 2, ""), ("Since", 3, "")],
            [[esc(m["name"]), "Lead" if m["team_role"] == "LEAD" else "Member", clock(m["added_at"])]
             for m in list_team(f.db, f.case)])


def files(s: Sheet, f: Facts) -> None:
    used = Counter(c.document_id for c in [*f.candidates.values(), *f.link_candidates.values()])
    evidence = Counter(e.document_id for e in f.evidence.values())
    rows = []
    for d in f.documents:
        kind = READ_AS.get(d.read_as) or KINDS.get(d.file_type) or d.file_type.replace("_", " ").capitalize()
        if d.language in LANGUAGES:
            kind += f", {LANGUAGES[d.language]}"
        status = {"FAILED": "could not be read", "UPLOADED": "not read yet", "PROCESSING": "not read yet"}.get(
            d.processing_status, f"{used[d.id] or evidence[d.id]:,}")
        rows.append([f"<b>F{f.number[d.id]}</b>", esc(d.filename), esc(kind),
                     clock(d.uploaded_at) + (f"<br/>{esc(d.uploader.name)}" if d.uploader else ""), status])
    s.table([("No.", 0.7, ""), ("File", 4, ""), ("What it is", 2.4, ""), ("Added", 2.8, ""),
             ("Items used", 1.2, "right")], rows)


# ------------------------------------------------------------ people and phones

def people(s: Sheet, f: Facts) -> None:
    neighbours, owned = defaultdict(set), defaultdict(set)
    for x in f.records.links:
        if x.type in OWNS:
            owned[x.source].add(x.target)
        elif "location" not in (f.entities[x.source].entity_type, f.entities[x.target].entity_type):
            neighbours[x.source].add(x.target)
            neighbours[x.target].add(x.source)
    links = {i: len(neighbours[i].union(*(neighbours[o] for o in owned[i])) - owned[i] - {i})
             for i in f.of_kind("person", "organization")}
    ranked = sorted(f.of_kind("person", "organization"),
                    key=lambda i: (-links[i] - len(f.candidates_of[i]), f.name(i).casefold()))
    s.text(para("Those with the most connections and mentions come first. The connections of their phones and accounts "
                "are counted too. "
                + shown(MOST_ROWS, len(ranked), "most connected")), with_next=True)
    rows, scripts = [], any(f.also(i) for i in ranked[:MOST_ROWS])
    for i in ranked[:MOST_ROWS]:
        things = f.belongings(i)
        rows.append([f"<b>{esc(f.name(i))}</b>" + (" (organisation)" if f.entities[i].entity_type == "organization"
                                                   else ""),
                     *([esc(", ".join(f.also(i)[:4]))] if scripts else []),
                     esc(", ".join(things[:6])) + (f" and {len(things) - 6} more" if len(things) > 6 else ""),
                     f"{links[i]:,}", f.files_of(i)])
    s.table([("Name", 3, ""), *([("Also written as", 2.4, "")] if scripts else []), ("Phones, accounts, vehicles", 3, ""),
             ("Connections", 1.6, "right"), ("Files", 1.6, "")], rows)


def things(s: Sheet, f: Facts) -> None:
    phones = f.of_kind("phone")
    if phones:
        calls, partners, days = Counter(), defaultdict(set), defaultdict(set)
        for x in f.records.links:
            if x.type in CALLS:
                for me, other in ((x.source, x.target), (x.target, x.source)):
                    calls[me] += x.count
                    partners[me].add(other)
                    days[me] |= set(x.days)
        own = f.records.own_record
        ranked = sorted(phones, key=lambda i: (i not in own, -calls[i], f.name(i)))
        s.heading("Phones", 2)
        s.text(para(("The files contain the complete call record only of the phones marked “own record”. For all "
                     "others, the numbers show just the calls with those phones. " if own.intersection(phones) else
                     "The call record of none of these phones is in the case, so the numbers show only calls that "
                     "other files mention. ") + shown(MOST_ROWS, len(ranked), "most used phones"), "small muted"), with_next=True)
        s.table([("Number", 2, ""), ("Belongs to", 2.6, ""), ("Calls and messages", 1.5, "right"),
                 ("Contacts", 1.4, "right"), ("Used", 2.8, ""), ("Files", 1.4, "")],
                [[f"<b>{esc(f.name(i))}</b>" + ("<br/>own record" if i in own else ""), esc(", ".join(f.owners(i))),
                  f"{calls[i]:,}" if calls[i] else "–", f"{len(partners[i]):,}" if partners[i] else "–",
                  period(days[i]), f.files_of(i)] for i in ranked[:MOST_ROWS]])
    accounts = f.of_kind("account")
    if accounts:
        paid, got = Counter(), Counter()
        for x in f.records.links:
            for (_, amount, _), n in x.payments.items():
                paid[x.source] += amount * n
                got[x.target] += amount * n
        for i, deposits in f.records.cash_in.items():
            got[i] += sum(amount * n for (_, amount), n in deposits.items())
        for (i, way), (payments, _) in f.records.unnamed.items():
            (got if way == "in" else paid)[i] += sum(amount * n for (_, amount), n in payments.items())
        ranked = sorted(accounts, key=lambda i: (-paid[i] - got[i], f.name(i)))
        s.heading("Accounts", 2)
        if len(ranked) > MOST_ROWS:
            s.text(para(shown(MOST_ROWS, len(ranked), "accounts with the most money"), "small muted"), with_next=True)
        s.table([("Account", 3, ""), ("Belongs to", 3, ""), ("Money in", 1.6, "right"), ("Money out", 1.6, "right"),
                 ("Files", 1.6, "")],
                [[f"<b>{esc(f.name(i))}</b>", esc(", ".join(f.owners(i))), format_amount(got[i]) if got[i] else "–",
                  format_amount(paid[i]) if paid[i] else "–", f.files_of(i)] for i in ranked[:MOST_ROWS]])
    vehicles = sorted(f.of_kind("vehicle"), key=lambda i: (not f.owners(i), f.name(i)))
    if vehicles:
        s.heading("Vehicles", 2)
        if len(vehicles) > MOST_ROWS:
            s.text(para(shown(MOST_ROWS, len(vehicles), "first vehicles"), "small muted"), with_next=True)
        s.table([("Number", 3, ""), ("Belongs to or used by", 4, ""), ("Files", 2, "")],
                [[f"<b>{esc(f.name(i))}</b>", esc(", ".join(f.owners(i))), f.files_of(i)]
                 for i in vehicles[:MOST_ROWS]])


# ------------------------------------------------------------- calls and money

def _per_day(s: Sheet, title: str, per_day: Counter) -> None:
    days = sorted(date.fromisoformat(d) for d in per_day)
    if len(days) < 3:
        return
    span = (days[-1] - days[0]).days + 1
    step, unit = (1, "day") if span <= 62 else (7, "week") if span <= 434 else (30, "30 days")
    columns = [0] * ((span - 1) // step + 1)
    for d, n in per_day.items():
        columns[(date.fromisoformat(d) - days[0]).days // step] += n
    marks = sorted({0, len(columns) // 2, len(columns) - 1})
    s.bars(f"{title} per {unit}", columns,
           {i: day((days[0] + timedelta(days=i * step)).isoformat()) for i in marks})


def calls(s: Sheet, f: Facts) -> None:
    links = [x for x in f.records.links if x.type in CALLS]
    counted = [x for x in links if x.count]
    if not counted:
        s.text(para(f"The files connect {many(len({i for x in links for i in (x.source, x.target)}), 'phone or person', 'phones or people')} "
                    "by calls, but do not list the single calls."))
        return
    total, texts = sum(x.count for x in counted), sum(sum(x.messages.values()) for x in counted)
    per_day: Counter = Counter()
    for x in counted:
        per_day.update(x.days)
    what = "Calls and messages" if texts else "Calls"
    s.text(para(f"{talks(total, texts)} between "
                f"{many(len({i for x in counted for i in (x.source, x.target)}), 'phone')}"
                + (f", {period(per_day)}." if per_day else ".")), 8)
    _per_day(s, what, per_day)
    s.heading("Who called whom most", 2)
    ranked = sorted(counted, key=lambda x: (-x.count, x.id))
    s.table([("From", 2.5, ""), ("To", 2.5, ""), ("Calls", 0.9, "right"),
             *([("Messages", 1.2, "right")] if texts else []),
             ("Talked", 1.7, "right"), ("When", 2.3, ""), ("Source", 2.4, "")],
            [[esc(f.records.called(x.source)), esc(f.records.called(x.target)),
              f"{x.count - sum(x.messages.values()):,}", *([f"{sum(x.messages.values()):,}"] if texts else []),
              format_seconds(sum(x.seconds.values())) if sum(x.seconds.values()) else "–", period(x.days),
              f.sources().links([x.id]).text()] for x in ranked[:MOST_PAIRS]])

    own = sorted(f.records.own_record, key=lambda i: -sum(x.count for x in f.records.calls_of(i)))
    for phone in own[:MOST_PHONES]:
        mine = f.records.calls_of(phone)
        if not mine:
            continue
        s.heading(f"The phone {f.records.called(phone)}", 2)
        n, days = sum(x.count for x in mine), {d for x in mine for d in x.days}
        with_whom: Counter = Counter()
        for x in mine:
            with_whom[x.target if x.source == phone else x.source] += x.count
        towers = Counter({x.target: x.count for x in f.records.links if x.type == "LOCATED_AT" and x.source == phone})
        facts = [f"{talks(n, sum(sum(x.messages.values()) for x in mine))} with {many(len(with_whom), 'contact')}"
                 + (f", {period(days)}" if days else ""),
                 "Most often with " + ", ".join(f"{esc(f.records.called(i))} ({c:,})"
                                                for i, c in with_whom.most_common(5))]
        if towers:
            facts.append("Most often at " + ", ".join(f"{esc(f.name(i))} ({c:,})" for i, c in towers.most_common(5)))
        hours: Counter = Counter()
        for x in mine:
            for minute, c in x.times.items():
                hours[(EPOCH + timedelta(minutes=minute)).hour] += c
        s.text(bullets(facts), 6, with_next=sum(hours.values()) >= 10)
        if sum(hours.values()) >= 10:
            s.bars(f"{what} by hour of the day", [hours[h] for h in range(24)],
                   {h: f"{h:02d}:00" for h in range(0, 24, 3)}, 40)
    if len(own) > MOST_PHONES:
        s.text(para(shown(MOST_PHONES, len(own), "busiest phones with their own record"), "small muted"))


def money(s: Sheet, f: Facts) -> None:
    links = [x for x in f.records.links if x.type in MONEY]
    cash = {i: d for i, d in f.records.cash_in.items() if d}

    def total(x) -> float:
        return sum(amount * n for (_, amount, _), n in x.payments.items())

    if links:
        ranked = sorted(links, key=lambda x: (-total(x), x.id))
        amounts = any(x.payments for x in links)
        s.text(para(("" if amounts else "The files name these payments without single amounts. ")
                    + shown(MOST_PAIRS, len(ranked), "largest connections" if amounts else "first ones")),
               with_next=True)
        s.table([("From", 3, ""), ("To", 3, ""),
                 *([("Payments", 1.5, "right"), ("Total", 1.6, "right"), ("When", 2.1, "")] if amounts else []),
                 ("Source", 2.1, "")],
                [[esc(f.records.called(x.source)), esc(f.records.called(x.target)),
                  *([f"{x.count:,}" if x.count else "–", format_amount(total(x)) if x.payments else "–",
                     period(x.days)] if amounts else []), f.sources().links([x.id]).text()]
                 for x in ranked[:MOST_PAIRS]])
    if cash:
        s.heading("Cash paid in", 2)
        s.table([("Account", 4, ""), ("Deposits", 1.4, "right"), ("Total", 1.6, "right"), ("When", 3, ""),
                 ("Source", 2.4, "")],
                [[esc(f.records.called(i)), f"{sum(d.values()):,}",
                  format_amount(sum(amount * n for (_, amount), n in d.items())), period({p[0] for p in d}),
                  f.sources().evidence(f.records.cash_evidence[i]).text()] for i, d in cash.items()])
    if f.records.unnamed:
        s.heading("Other side not named", 2)
        s.text(para("The statements do not say from whom this money came or to whom it went. It counts in the totals of the account."), with_next=True)
        s.table([("Account", 3.6, ""), ("", 0.8, ""), ("Payments", 1.4, "right"), ("Total", 1.6, "right"), ("When", 2.8, ""),
                 ("Source", 2.2, "")],
                [[esc(f.records.called(i)), "in" if way == "in" else "out", f"{sum(d.values()):,}",
                  format_amount(sum(amount * n for (_, amount), n in d.items())), period({p[0] for p in d}),
                  f.sources().evidence(evidence).text()] for (i, way), (d, evidence) in sorted(f.records.unnamed.items())])


# ------------------------------------------------------------------- results

def _review(x) -> str:
    if x.status != "REVIEWED":
        return ""
    who = f" by {esc(x.reviewer.name)}" if x.reviewer else ""
    when = f" on {clock(x.reviewed_at)}" if x.reviewed_at else ""
    return para(f"Checked{who}{when}." + (f" Note: {esc(x.review_note)}" if x.review_note else ""), "small muted")


def in_short(f: Facts, x: GraphFinding) -> tuple[str, str]:
    """(title, one sentence)"""
    if x.finding_type != "CONTRADICTION":
        return x.title, x.summary or ""
    title, text, _ = conflict(f, x)
    return title, text


def patterns(s: Sheet, f: Facts) -> None:
    found = sorted(f.found("SUSPICIOUS_PATTERN"), key=lambda x: ((x.details or {}).get("severity") != "HIGH", x.id))
    if not found:
        s.text(para("The analysis found none." if f.analysed else
                    "Not known, because there is no up-to-date analysis. See the first page."))
        if f.analysed:
            s.text(para("It looks for throwaway phones, phones that travel together, unusually busy days, money that "
                        "returns to where it started, and payments split to stay below a limit. It can only do so "
                        "with call, tower and bank records.", "small muted"))
        return
    s.text(para("Fixed rules found these in the call, tower and bank records. Each entry gives the rule and what to "
                "rule out before acting on it."))
    for x in found:
        s.heading(x.title, 3)
        mark = "<b>Look at this first.</b> " if (x.details or {}).get("severity") == "HIGH" else ""
        s.text(para(mark + esc(x.summary)), 3, with_next=True)
        s.text(bullets([esc(e) for e in x.explanation or []]) + source_line(f.finding_sources(x)) + _review(x), 9)


def conflict(f: Facts, x: GraphFinding) -> tuple[str, str, list[list[str]]]:
    """A contradiction in plain words: (title, what does not fit, the records)."""
    d = x.details or {}
    who = f.name((x.involved_entity_ids or [None])[0])
    kind = d.get("contradiction_type")
    records = []
    if kind == "RELATIONSHIP_CONTRADICTION":
        a, b = (f.name(i) for i in (d.get("entities") or [None, None])[:2])
        for i in d.get("relationships") or []:
            r = f.relationships.get(i)
            if r:
                records.append([f"{esc(f.name(r.source_entity_id))} owns {esc(f.name(r.target_entity_id))}",
                                f.sources().links([i]).text()])
        return f"{a} and {b} are each recorded as the owner of the other", "Only one of the two can be right.", records
    names, when = [], []
    if d.get("claims"):
        for i in d["claims"].values():
            c = f.claims.get(i)
            if c is None:
                continue
            what = f.name(c.object_entity_id) if c.object_entity_id else c.object_value or ""
            names.append(what)
            when.append(c.event_time)
            records.append([f"<b>{esc(what)}</b>" + (f", {moment(c.event_time)}" if c.event_time else "")
                            + (f"<br/>“{quote(c.original_text)}”" if c.original_text else ""),
                            f.sources().evidence([c.evidence_id]).text()])
    else:
        for i in (d.get("events") or {}).values():
            e = f.events.get(i)
            if e is None:
                continue
            place = f.places.get(e.location_id, "")
            names.append(place)
            when.append(e.timestamp)
            records.append([f"<b>{esc(place)}</b>" + (f", {moment(e.timestamp)}" if e.timestamp else "")
                            + (f"<br/>{quote(e.description)}" if e.description else ""),
                            f.sources().evidence([e.evidence_id]).text()])
    if len(names) < 2:
        return x.title, x.summary or "", records
    if d.get("variant") == "value":
        return (f"{who}: two records do not agree", f"One says {names[0]}, the other says {names[1]}.", records)
    minutes, km = d.get("time_difference_min"), d.get("distance_km")
    apart = f"{km:.0f} km apart" if km and km >= 1 else ""
    if not minutes:
        text = f"The files place {who} at {names[0]} and at {names[1]} at the same time" + (f", {apart}." if apart else ".")
    else:
        text = (f"The files place {who} at {names[0]} and at {names[1]} within {many(round(minutes), 'minute')}"
                + (f". The places are {apart}." if apart else "."))
        if d.get("min_travel_min"):
            text += f" At 100 km/h the way takes at least {round(d['min_travel_min'])} minutes."
    return f"{who} in two places", text, records


def contradictions(s: Sheet, f: Facts) -> None:
    found = f.found("CONTRADICTION")
    if not found and not f.noted_contradictions:
        s.text(para("The analysis found none." if f.analysed else
                    "Not known, because there is no up-to-date analysis. See the first page."))
        return
    s.text(para("Records that cannot both be right. NEXUS does not decide which one is wrong. A time or place may be "
                "noted wrongly, or the records may be about two people with the same name."))
    for x in found:
        title, text, records = conflict(f, x)
        s.heading(title, 3)
        s.text(para(esc(text)) + _review(x), 4, with_next=bool(records))
        if records:
            s.table([("What the record says", 6, ""), ("Source", 3, "")], records)
    for x in f.noted_contradictions:
        s.heading(x.title, 3)
        s.text(para(quote(x.description, 1500)), 8)


# ------------------------------------------------------------------ timeline

def timeline(s: Sheet, f: Facts) -> None:
    said = []       # what the files tell in words
    for e in f.events.values():
        if e.timestamp and e.event_type not in ("call", "transfer", "location"):
            text = quote(e.description)
            said.append((e.timestamp.replace(tzinfo=None), text, f.sources().evidence([e.evidence_id]).text(),
                         mostly_rtl(text)))
    paid = []       # payments, one line per day and pair
    for x in f.records.links:
        per_day: dict[str, list[float]] = defaultdict(list)
        for (when, amount, _), n in x.payments.items():
            per_day[when] += [amount] * n
        for when, amounts in per_day.items():
            what = format_amount(sum(amounts)) + (f" in {len(amounts)} payments" if len(amounts) > 1 else "")
            paid.append((sum(amounts), (datetime.fromisoformat(when), esc(
                f"{what} from {f.records.called(x.source)} to {f.records.called(x.target)}"),
                f.sources().links([x.id]).text(spots=False), False)))
    for account, deposits in f.records.cash_in.items():
        for (when, amount), n in deposits.items():
            paid.append((amount * n, (datetime.fromisoformat(when), esc(
                f"{format_amount(amount * n)} in cash paid into {f.records.called(account)}"),
                f.sources().evidence(f.records.cash_evidence[account]).text(spots=False), False)))
    other = []
    for x in f.records.links:  # people and vehicles seen somewhere; phones at towers are in the call chapter
        if x.type == "LOCATED_AT" and f.entities[x.source].entity_type != "phone":
            for when in x.days:
                other.append((datetime.fromisoformat(when), esc(f"{f.name(x.source)} was at {f.name(x.target)}"),
                              f.sources().links([x.id]).text(spots=False), False))
    for x in f.found("SUSPICIOUS_PATTERN"):
        if (x.details or {}).get("pattern_type") == "UNUSUAL_DAY":
            other.append((datetime.fromisoformat(x.details["date"]), esc(f"{x.title}. {x.summary}"),
                          f.sources().links(x.supporting_relationship_ids).text(spots=False), False))
    for phone in f.records.own_record:
        days = sorted({d for x in f.records.calls_of(phone) for d in x.days})
        if days:
            files = f.own_record_files(phone)
            other.append((datetime.fromisoformat(days[0]), esc(f"First call in the record of {f.records.called(phone)}"), files, False))
            if len(days) > 1:
                other.append((datetime.fromisoformat(days[-1]), esc(f"Last call in the record of {f.records.called(phone)}"), files, False))
    total = len(said) + len(paid) + len(other)
    if not total:
        s.text(para("The accepted items have no dates."))
        return
    rows = [*said, *other][:MOST_EVENTS]
    rows += [row for _, row in sorted(paid, key=lambda p: -p[0])[:MOST_EVENTS - len(rows)]]
    s.text(para("Dated statements, payments and sightings. Single calls are left out; the chapter “Calls” sums them up. "
                + (f"The {len(rows)} most important entries are listed, out of {total:,}." if len(rows) < total else "")), with_next=True)
    s.table([("When", 2, ""), ("What", 7, ""), ("Source", 1.8, "")],
            [[moment(when), f'<span dir="rtl">{text}</span>' if rtl else text, source]
             for when, text, source, rtl in sorted(rows, key=lambda r: r[0])])


# ---------------------------------------------------- connections, open questions

def _contacts(f: Facts) -> list[tuple[float, int, int, list[str], list[int]]]:
    """People and organisations in contact, also through their phones and
    accounts: (weight, one, other, how, the links that say so)"""
    people = set(f.of_kind("person", "organization"))
    owners = defaultdict(set)
    for x in f.records.links:
        if x.type in OWNS and x.source in people:
            owners[x.target].add(x.source)
    pairs: dict[tuple[int, int], dict] = {}
    for x in f.records.links:
        if x.type in OWNS:
            continue
        for a in {x.source} & people or owners[x.source]:
            for b in {x.target} & people or owners[x.target]:
                if a != b:
                    p = pairs.setdefault((min(a, b), max(a, b)), {"calls": 0, "texts": 0, "paid": [], "other": [], "links": []})
                    p["links"].append(x.id)
                    if x.type in CALLS and x.count:
                        p["calls"] += x.count
                        p["texts"] += sum(x.messages.values())
                    elif x.type in MONEY and x.payments:
                        total = sum(amount * n for (_, amount, _), n in x.payments.items())
                        p["paid"].append(f"{format_amount(total)} from {f.name(a)} to {f.name(b)}")
                    else:
                        p["other"].append(LINKS.get(x.type, x.type.replace("_", " ").lower()))
    out = []
    for (a, b), p in pairs.items():
        how = [*([talks(p["calls"], p["texts"])] if p["calls"] else []), *p["paid"],
               *dict.fromkeys(p["other"])]
        out.append((p["calls"] + 20 * len(p["paid"]) + len(p["other"]), a, b, how, p["links"]))
    return sorted(out, key=lambda c: (-c[0], c[1], c[2]))


def connections(s: Sheet, f: Facts) -> None:
    contacts = _contacts(f)
    if contacts:
        s.heading("People in contact", 2)
        s.text(para("Directly, or through the phones and accounts that belong to them. "
                    + shown(MOST_ROWS, len(contacts), "closest contacts"), "small muted"), with_next=True)
        s.table([("Who", 2.2, ""), ("With whom", 2.2, ""), ("How", 4, ""), ("Source", 2.2, "")],
                [[f"<b>{esc(f.name(a))}</b>", f"<b>{esc(f.name(b))}</b>", esc("; ".join(how)),
                  f.sources().links(links).text()] for _, a, b, how, links in contacts[:MOST_ROWS]])
    kinds = {f.name(i): e.entity_type for i, e in f.entities.items()}
    lines = []
    for x in f.found("HIDDEN_CONNECTION"):
        nodes = ((x.details or {}).get("path") or {}).get("nodes") or []
        if len(nodes) > 2 and all(kinds.get(n) in ("person", "organization") for n in (nodes[0], nodes[-1])):
            lines.append((f"<b>{esc(nodes[0])}</b> and <b>{esc(nodes[-1])}</b> have no direct link, but are connected "
                          f"through {' and '.join(esc(n) for n in nodes[1:-1])}.",
                          f.sources().links(x.supporting_relationship_ids).text()))
    if lines:
        s.heading("Connected through others", 2)
        s.table([("Connection", 6, ""), ("Source", 3, "")], [list(line) for line in lines[:12]])
    bridges = [x for x in f.found("BRIDGE_ENTITY") if x.involved_entity_ids and x.involved_entity_ids[0] in f.entities]
    if bridges:
        s.heading("Holding the network together", 2)
        s.text(para("Without these, parts of the network would have no known connection to each other:"), 3, True)
        s.text(bullets([f"<b>{esc(f.records.called(x.involved_entity_ids[0]))}</b>, "
                        f"{many(((x.details or {}).get('metrics') or {}).get('degree', 0), 'direct connection')}"
                        for x in bridges[:6]]), 8)
    across = f.found("CROSS_CASE_CONNECTION")
    if across:
        s.heading("Links to other cases", 2)
        s.text(bullets([f"{esc(x.details['related_case']['case_number'])}: also has "
                        + esc(", ".join(e["name"] for e in x.details["shared_entities"][:8]))
                        + (f" and {len(x.details['shared_entities']) - 8} more"
                           if len(x.details["shared_entities"]) > 8 else "") for x in across]), 8)


def has_connections(f: Facts) -> bool:
    return bool(f.found("HIDDEN_CONNECTION", "BRIDGE_ENTITY", "CROSS_CASE_CONNECTION") or _contacts(f))


def open_questions(s: Sheet, f: Facts) -> None:
    if f.own_hypotheses or f.noted_hypotheses:
        s.heading("Possible explanations", 2)
        for h in [*f.own_hypotheses, *f.noted_hypotheses]:
            s.heading(h.title, 3)
            s.text(para(quote(h.description, 1500) or "No description."), 6)
    gaps = defaultdict(list)
    for x in f.found("INVESTIGATION_GAP"):
        gaps[(x.details or {}).get("gap_type")].append(x)
    lines = [f"<b>{esc(g.title)}.</b> {quote(g.description, 800)}" for g in f.noted_gaps]

    def names(found) -> str:
        ids = dict.fromkeys(i for x in found for i in x.involved_entity_ids or [])
        listed = ", ".join(esc(f.name(i)) for i in list(ids)[:15])
        return listed + (f" and {len(ids) - 15} more" if len(ids) > 15 else "")

    if gaps["IDENTITY_GAP"]:
        lines.append("<b>Known only by name.</b> The files give no phone, address or other detail for "
                     f"{names(gaps['IDENTITY_GAP'])}.")
    if gaps["EVIDENCE_GAP"]:
        lines.append("<b>No source of their own.</b> These have several connections, but no accepted item describes "
                     f"them: {names(gaps['EVIDENCE_GAP'])}.")
    for x in gaps["TIMELINE_GAP"][:8]:
        between = [f.events[i].timestamp for i in x.details.get("timeline_event_ids") or [] if i in f.events]
        if len(between) == 2 and all(between):
            lines.append(f"<b>Nothing is recorded</b> between {moment(between[0])} and {moment(between[1])}.")
    unknown = sorted((i for i in f.of_kind("phone") if not f.owners(i)),
                     key=lambda i: -sum(x.count for x in f.records.calls_of(i)))
    if unknown:
        lines.append(f"<b>Owner not known</b> for {many(len(unknown), 'phone')}"
                     + (", most used first: " if len(unknown) > 1 else ": ")
                     + ", ".join(esc(f.name(i)) for i in unknown[:10]) + (" and more." if len(unknown) > 10 else "."))
    if not f.analysed:
        lines.append("There is no up-to-date analysis, so the gaps that it looks for are not listed here.")
    s.heading("What is missing", 2)
    s.text(bullets(lines) if lines else para("Nothing was found to be missing."), 8)


# ---------------------------------------------------------- how it was made

def about(s: Sheet, f: Facts, made: dict) -> None:
    run = f.run
    analysis = ("has not been run" if run is None else
                f"was last run on {clock(run.created_at)}" + (f" by {run.creator.name}" if run.creator else ""))
    accepted, links = len(f.candidates), len(f.link_candidates)
    s.text(bullets([
        f"Made by {esc(made['by'])} on {clock(made['at'])} with NEXUS. It is report number {made['number']} of case "
        f"{esc(f.case.case_number)}.",
        f"It uses only what the team accepted: {many(accepted, 'item')} and {many(links, 'link')} found in the files."
        if accepted else "It uses the items recorded for this demonstration case.",
        f"The analysis {esc(analysis)}. Its rules are fixed: the same data always gives the same result.",
        f"State of the data: {f.version}. Two reports with the same code are based on the same data.",
        "NEXUS keeps this PDF with its SHA-256 fingerprint, which is shown on the Reports page of the case. A copy "
        "with another fingerprint has been changed.",
    ]), 8)
    prints = [d for d in f.documents if d.sha256]
    if prints:
        s.heading("Fingerprints of the files", 2)
        s.text(para("The SHA-256 fingerprint shows whether a file is exactly the one that was uploaded.", "small muted"), 4, True)
        s.table([("No.", 0.7, ""), ("File", 3.4, ""), ("SHA-256", 5.4, "")],
                [[f"<b>F{f.number[d.id]}</b>", esc(d.filename),
                  f'<span class="mono">{d.sha256[:32]}<br/>{d.sha256[32:]}</span>'] for d in prints])


def plan(f: Facts, made: dict) -> list[tuple[str, object]]:
    """(title, what draws it) for every chapter this case has something for."""
    links = {x.type for x in f.records.links}
    chapters = [
        ("Team", team, not f.case.is_synthetic),
        ("Files", files, f.documents),
        ("People and organisations", people, f.of_kind("person", "organization")),
        ("Phones, accounts and vehicles", things, f.of_kind("phone", "account", "vehicle")),
        ("Who and what is connected", picture.draw, len(f.records.links) > 1),
        ("Calls", calls, links & set(CALLS)),
        ("Money", money, links & set(MONEY) or f.records.cash_in or f.records.unnamed),
        ("Suspicious patterns", patterns, True),
        ("Contradictions", contradictions, True),
        ("Timeline", timeline, f.events or f.records.cash_in),
        ("How people are connected", connections, has_connections(f)),
        ("Open questions", open_questions, True),
        ("How this report was made", lambda s, x: about(s, x, made), True),
    ]
    return [(f"{n}  {title}", draw) for n, (title, draw) in enumerate(
        ((title, draw) for title, draw, wanted in chapters if wanted), start=1)]
