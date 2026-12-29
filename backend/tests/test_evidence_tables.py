"""Call lists, phone lists, bank and tower files: from the upload to the graph
and the timeline.

All names and numbers are made up.
"""

from __future__ import annotations

import csv
import io
import random
import time
from datetime import datetime, time as clock, timedelta

import pytest

from app.services import identifiers, tables
from app.services.table_columns import role_of
from app.services.table_extraction import SHEET, describe_rows, extract

API = "/api/v1"
A, B, C = "9822044117", "8811122233", "7011122244"


def read(text: str | bytes, chosen=None, max_rows=100_000):
    """(items by (type, name), links by (source, type, target), sheets)"""
    data = text.encode() if isinstance(text, str) else text
    found = tables.read_xlsx(data, max_rows) if data[:2] == b"PK" else tables.read_csv(data, max_rows)
    entities, links, sheets = extract(found, chosen, 1)
    return ({(e.type, e.name): e for e in entities},
            {(r.source_name, r.relationship_type, r.target_name): r for r in links}, sheets)


def workbook(**sheets) -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


# ================================================================== identifiers

@pytest.mark.parametrize("written", [
    "9822044117", "+91 98220 44117", "+919822044117", "0 98220-44117", "919822044117",
    "0091-98220-44117", "9822044117.0", "9.822044117E+9", '="9822044117"', " 98220 44117 "])
def test_one_mobile_number_has_one_form(written):
    assert identifiers.phone(written) == "9822044117"


@pytest.mark.parametrize("written, form", [
    ("7011122244", "7011122244"), ("020-25671234", "02025671234"), ("+91 20 2567 1234", "02025671234"),
    ("+44 7700 900123", "+447700900123"), ("355072016252604", None), ("AD-HDFCBK", None), ("121", None),
    ("9.82E+09", None), ("", None)])
def test_other_numbers(written, form):
    assert identifiers.phone(written) == form


def test_vehicles_in_text():
    text = "Seen: MH-12-AB-1234, MH 14 CD 5678, DL3CAB1234 on 12 MAR 2026, or OR 12 MAY 2026."
    assert [identifiers.vehicle(m.group(0)) for m in identifiers.RE_VEHICLE.finditer(text)] == [
        "MH12AB1234", "MH14CD5678", "DL3CAB1234"]


# =================================================================== the columns

def test_headers_of_telecom_companies():
    for headers, roles in (
        # Airtel
        ("Target No|Call Type|B Party No|LRN No|Date|Time|Dur(s)|First CGI Lat/Long|First CGI|Last CGI|SMSC No|IMEI",
         "target|call_type|other|ignore|date|time|duration|lat_long|cell_id|ignore|ignore|ignore"),
        # Jio
        ("Calling Party Telephone Number|Called Party Telephone Number|Call Date|Call Time|Call Termination Time|"
         "Call Duration|First Cell ID|Last Cell ID|Call Type",
         "caller|callee|date|time|ignore|duration|cell_id|ignore|call_type"),
        # Vi
        ("Target /A PARTY NUMBER|CALL_TYPE|B PARTY NUMBER|Translation of LRN|Call date|Call Initiation Time|"
         "First BTS Location|First Cell Global Id|Last BTS Location",
         "target|call_type|other|ignore|date|time|location|cell_id|ignore"),
    ):
        assert [role_of(h) for h in headers.split("|")] == roles.split("|")


@pytest.mark.parametrize("header", [
    "caller,callee", "A Party,B Party", "Calling Number,Called Number", "from number,to number",
    "CALLING NO.,CALLED NO.", "A_PARTY,B_PARTY"])
@pytest.mark.parametrize("first", ["9822044117", "7822044117", "8822044117", "+91 98220 44117"])
def test_call_lists(header, first):
    items, links, _ = read(f"{header}\n{first},{B}\n")
    number = identifiers.phone(first)
    assert set(items) == {("phone", number), ("phone", B)}
    assert set(links) == {(number, "CALLED", B)}


@pytest.mark.parametrize("header", [
    "Name,Phone Number", "Subscriber Name,Mobile No", "Owner,Contact No", "Customer Name,MSISDN",
    "Name,Reach at"])  # the last one is recognised by its values
def test_phone_lists(header):
    items, links, sheets = read(f"{header}\nRamesh Kumar,+91 98220 44117\nSita Traders,{B}\n")
    assert links.keys() == {("Ramesh Kumar", "OWNS", A), ("Sita Traders", "OWNS", B)}
    assert ("organization", "Sita Traders") in items
    assert sheets[0]["kind"] == "list" and not sheets[0]["needs_choice"]


def test_a_plain_list_of_numbers():
    items, _, _ = read(f"{A}\n{B}\n")
    assert {name for _, name in items} == {A, B}


def test_several_numbers_in_one_cell():
    _, links, _ = read(f'Name,Mobile\nRamesh Kumar,"{A}, {B} / {C}"\n')
    assert {t for _, _, t in links} == {A, B, C}


def test_an_address_belongs_to_the_person():
    _, links, _ = read(f'Name,Mobile,Address\nRamesh Kumar,{A},"12 MG Road, Pune"\n')
    assert ("Ramesh Kumar", "LOCATED_AT", "12 MG Road, Pune") in links
    assert (A, "LOCATED_AT", "12 MG Road, Pune") not in links


# ================================================================== call records

AIRTEL = f"""Call Details of Mobile No '{A}' from 01-Jun-2026 to 30-Jun-2026,,,,,,,
,,,,,,,
Target No,Call Type,B Party No,Date,Time,Dur(s),First CGI Lat/Long,First CGI
{A},OUT,{B},10/06/2026,10:05:00,124,18.5169/73.8404,404-90-1-5
{A},IN,{B},10/06/2026,18:40:00,60,18.5169/73.8404,404-90-1-5
{A},SMS_IN,AD-HDFCBK,10/06/2026,18:41:00,0,18.5169/73.8404,404-90-1-5
{A},SMS_OUT,{B},11/06/2026,09:00:00,0,19.0/72.8,404-90-1-9
{A},OUT,{B},10/06/2026,11:05:00,60,18.5169/73.8404,404-90-1-5
{A},SMS_OUT,{C},11/06/2026,09:30:00,0,19.0/72.8,404-90-1-9
This is a system generated report,,,,,,,
"""


def test_a_call_record_of_one_phone():
    items, links, sheets = read(AIRTEL)
    assert sheets[0]["header_row"] == 3
    # an incoming call was made by the other phone
    out, back = links[(A, "CALLED", B)], links[(B, "CALLED", A)]
    assert (out.details["count"], out.details["messages"], out.details["seconds"]) == (3, 1, 184)
    assert out.details["rows"] == [4, 7, 8]  # as numbered in the file
    assert (back.details["count"], back.details["rows"]) == (1, [5])
    assert out.supporting.snippet == ("2 calls and 1 message · 10 Jun 2026, 10:05 to 11 Jun 2026, 09:00"
                                      " · 3 min 4 s talked")
    assert (A, "MESSAGED", C) in links and (A, "CALLED", C) not in links
    # the towers are those of the phone the record is about, also for incoming calls
    assert {s for s, t, _ in links if t == "LOCATED_AT"} == {A}
    tower = items[("location", "Tower 404-90-1-5")]
    assert (tower.details["latitude"], tower.details["longitude"]) == (18.5169, 73.8404)
    # the bank sender is reported, the footer is not a row
    assert sheets[0]["notes"] == ["1 row has a service or company number, such as AD-HDFCBK. These were left out."]


def test_calling_and_called_columns_already_say_who_called():
    _, links, _ = read(f"Calling No,Called No,Call Type,Cell ID\n{B},{A},IN,7\n{A},{C},OUT,8\n")
    assert {k for k in links if k[1] == "CALLED"} == {(B, "CALLED", A), (A, "CALLED", C)}
    assert {k for k in links if k[1] == "LOCATED_AT"} == {(A, "LOCATED_AT", "Tower 7"), (A, "LOCATED_AT", "Tower 8")}


def test_the_phone_can_be_named_above_the_table():
    _, links, _ = read(f"Call details of Mobile No {A},,\nB Party,Date,Call Type\n{B},10/06/2026,IN\n")
    assert set(links) == {(B, "CALLED", A)}


def test_names_go_with_their_own_phone():
    _, links, _ = read(f"caller,caller_name,callee,callee_name\n{A},Vikram Rao,{B},Suresh Kulkarni\n")
    assert {("Vikram Rao", "OWNS", A), ("Suresh Kulkarni", "OWNS", B)} <= links.keys()


@pytest.mark.parametrize("when, expected", [
    ("03/05/2026 08:41:12", "2026-05-03T08:41:12"), ("10-Jun-2026 6:05 PM", "2026-06-10T18:05:00"),
    ("2026-06-10T09:00:00", "2026-06-10T09:00:00"), ("10.06.26 09.15", "2026-06-10T09:15:00")])
def test_dates(when, expected):
    _, links, _ = read(f"caller,callee,date\n{A},{B},{when}\n")
    assert links[(A, "CALLED", B)].details["first"] == expected


def test_american_dates_are_noticed_from_the_column():
    _, links, _ = read(f"caller,callee,date\n{A},{B},06/05/2026 10:00\n{A},{B},06/25/2026 10:00\n")
    assert links[(A, "CALLED", B)].details["first"].startswith("2026-06-05")


def test_five_hundred_calls_between_nine_phones():
    phones = [f"98220{n:05d}" for n in range(9)]
    pick = random.Random(5)
    rows = [[*pick.sample(phones, 2), f"{1 + n % 28:02d}/06/2026 10:{n % 60:02d}", "30"] for n in range(500)]
    out = io.StringIO()
    csv.writer(out).writerows([["A Party", "B Party", "Date", "Duration"], *rows])
    items, links, _ = read(out.getvalue())
    assert len(items) == 9
    assert len(links) <= 72 and sum(r.details["count"] for r in links.values()) == 500
    assert sorted(n for r in links.values() for n in r.details["rows"]) == list(range(2, 502))


# ================================================================ bank and towers

def test_bank_transfers():
    items, links, sheets = read(
        "Txn Date,From Account,From Name,To Account,Beneficiary Name,Amount (INR)\n"
        '10/06/2026,50100123456789,Ramesh Kumar,ACSAI0071,Sai Traders,"1,20,000"\n'
        '12/06/2026,50100123456789,Ramesh Kumar,ACSAI0071,Sai Traders,"50,000"\n')
    assert sheets[0]["kind"] == "transfers"
    assert links.keys() == {("50100123456789", "TRANSFERRED_TO", "ACSAI0071"),
                            ("Ramesh Kumar", "OWNS", "50100123456789"), ("Sai Traders", "OWNS", "ACSAI0071")}
    transfer = links[("50100123456789", "TRANSFERRED_TO", "ACSAI0071")]
    assert transfer.details["amount"] == 170000
    assert transfer.supporting.snippet == "2 transfers · 1,70,000 in total · 10 Jun 2026 to 12 Jun 2026"


def test_a_bank_statement_shows_the_direction():
    _, links, _ = read("Date,Account No,Counterparty Account,Debit,Credit\n"
                       "10/06/2026,50100123456789,60200123456,500,\n11/06/2026,50100123456789,60200123456,,900\n")
    assert {k: r.details["amount"] for k, r in links.items()} == {
        ("50100123456789", "TRANSFERRED_TO", "60200123456"): 500,
        ("60200123456", "TRANSFERRED_TO", "50100123456789"): 900}


def test_tower_data():
    items, links, sheets = read(
        "datetime,number,tower_location,lat,lng\n"
        f"2026-09-01 16:05,{A},Deccan Gymkhana,18.5169,73.8404\n2026-09-01 18:22,{A},Deccan Gymkhana,18.5169,73.8404\n"
        f"2026-09-01 19:26,{B},Swargate,18.5011,73.8586\n")
    assert sheets[0]["kind"] == "towers"
    assert links.keys() == {(A, "LOCATED_AT", "Deccan Gymkhana"), (B, "LOCATED_AT", "Swargate")}
    assert items[("location", "Swargate")].details["latitude"] == 18.5011


# ================================================================== awkward files

def test_separators_and_encodings():
    text = f"Name;Mobile\nRamesh Kumar;{A}\nJosé Pinto;{B}\n"
    for data in (text.encode(), text.encode("utf-8-sig"), text.encode("utf-16"), text.encode("cp1252"),
                 text.replace(";", "\t").encode(), text.replace(";", "|").encode()):
        items, links, _ = read(data)
        assert ("José Pinto", "OWNS", B) in links, data[:20]


def test_numbers_shortened_by_excel_are_reported_and_not_guessed():
    items, links, sheets = read(f"caller,callee\n9.82E+09,{B}\n")
    assert not links and set(items) == {("phone", B)}
    assert "shortened" in sheets[0]["notes"][0]


def test_two_unknown_phone_columns_are_not_guessed():
    items, links, sheets = read(f"X1,X2\n{A},{B}\n")
    assert not items and sheets[0]["needs_choice"]
    _, links, sheets = read(f"X1,X2\n{A},{B}\n", chosen={"0": ["callee", "caller"]})
    assert set(links) == {(B, "CALLED", A)} and not sheets[0]["needs_choice"]


def test_a_row_limit_is_reported():
    _, _, sheets = read("Name,Mobile\n" + "\n".join(f"Person {n},98220{n:05d}" for n in range(30)), max_rows=11)
    assert sheets[0]["rows"] == 10 and sheets[0]["notes"][0].startswith("Only the first 10 rows were read")


def test_excel_sheets_dates_and_numbers():
    data = workbook(
        Calls=[["CALL REPORT"], [], ["A Party", "B Party", "Date", "Time", "Duration"],
               [9822044117, 8811122233.0, datetime(2026, 6, 10), clock(9, 5), 30],
               [9822044117, "+91 88111 22233", datetime(2026, 6, 10, 11, 0), None, timedelta(minutes=2)]],
        Owners=[["Name", "Mobile"], ["Ramesh Kumar", 9822044117]],
        Empty=[])
    items, links, sheets = read(data)
    assert [(s["sheet"], s["kind"]) for s in sheets] == [("Calls", "calls"), ("Owners", "list")]
    call = links[(A, "CALLED", B)]
    assert (call.details["count"], call.details["seconds"], call.details["first"]) == (2, 150, "2026-06-10T09:05:00")
    assert (call.supporting.sheet, call.supporting.row) == ("Calls", 4)
    owner = links[("Ramesh Kumar", "OWNS", A)]
    assert (owner.supporting.sheet, owner.supporting.row, owner.details["rows"]) == ("Owners", 2, [SHEET + 2])


def test_row_references_are_readable():
    assert describe_rows([4, 5, 6, 9], [None]) == "rows 4-6, 9"
    assert describe_rows([7, SHEET + 2], ["Calls", "Owners"]) == "row 7 of sheet Calls; row 2 of sheet Owners"


def test_a_large_call_record_is_read_quickly():
    pick = random.Random(1)
    phones = [f"98{n:08d}" for n in range(400)]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Target No", "Call Type", "B Party No", "Date", "Time", "Dur(s)", "First CGI", "IMEI"])
    start = datetime(2026, 1, 1)
    for n in range(60_000):
        when = start + timedelta(minutes=3 * n)
        writer.writerow([A, pick.choice(("IN", "OUT")), pick.choice(phones), when.strftime("%d/%m/%Y"),
                         when.strftime("%H:%M:%S"), 30, f"404-90-1-{n % 50}", "355072016252604"])
    began = time.perf_counter()
    items, links, sheets = read(out.getvalue())
    assert time.perf_counter() - began < 20
    assert sheets[0]["rows"] == 60_000 and not sheets[0]["notes"]
    assert sum(r.details["count"] for k, r in links.items() if k[1] == "CALLED") == 60_000


# ============================================================ through the whole app

@pytest.fixture()
def case(client, investigator):
    return client.post(f"{API}/cases", headers=investigator, json={"title": "Evidence tables"}).json()["id"]


def wait(client, headers, doc_id):
    for _ in range(300):
        doc = client.get(f"{API}/documents/{doc_id}/status", headers=headers).json()
        if doc["processing_status"] in ("PROCESSED", "FAILED"):
            return doc
        time.sleep(0.05)
    raise AssertionError("the file was never processed")


def upload(client, headers, case_id, name, data):
    data = data.encode() if isinstance(data, str) else data
    r = client.post(f"{API}/cases/{case_id}/documents", headers=headers, files={"file": (name, data)})
    assert r.status_code == 201, r.text
    assert wait(client, headers, r.json()["id"])["processing_status"] == "PROCESSED"
    return r.json()["id"]


def accept_everything(client, headers, case_id, doc_id):
    ext = client.get(f"{API}/documents/{doc_id}/extraction", headers=headers).json()
    for category, key in (("entity", "entities"), ("relationship", "relationships")):
        ids = [x["id"] for x in ext[key] if x["status"] == "PENDING"]
        r = client.post(f"{API}/cases/{case_id}/review/bulk", headers=headers,
                        json={"category": category, "action": "confirm", "item_ids": ids})
        assert r.json()["applied"] == len(ids), r.text
    return ext


def test_from_a_call_record_to_the_timeline(client, investigator, case):
    doc = upload(client, investigator, case, "airtel.csv", AIRTEL)
    listed = client.get(f"{API}/cases/{case}/documents", headers=investigator).json()[0]
    assert listed["read_as"] == "calls"
    ext = accept_everything(client, investigator, case, doc)
    call = next(r for r in ext["relationships"] if r["relationship_type"] == "CALLED" and r["source_name"] == A)
    assert call["details"]["count"] == 3 and "rows" not in call["details"]

    # times are exactly those in the file
    events = [(e["timestamp"][:16], e["event_type"], e["description"]) for e in
              client.get(f"{API}/cases/{case}/timeline", headers=investigator).json()]
    assert ("2026-06-10T10:05", "call", f"{A} called {B} 2 times between 10:05 and 11:05 (3 min 4 s in total)") in events
    assert ("2026-06-10T18:40", "call", f"{B} called {A} (1 min)") in events
    assert ("2026-06-11T09:00", "call", f"{A} sent 1 message to {B}") in events
    assert ("2026-06-11T09:00", "location", f"{A} was at Tower 404-90-1-9 (2 records between 09:00 and 09:30)") in events

    places = {p["name"]: (p["latitude"], p["longitude"]) for p in
              client.get(f"{API}/cases/{case}/locations", headers=investigator).json()}
    assert places["Tower 404-90-1-5"] == (18.5169, 73.8404)

    link = next(r for r in client.get(f"{API}/cases/{case}/relationships", headers=investigator).json()
                if r["relationship_type"] == "CALLED" and r["source_label"] == A)
    assert link["metadata"]["records"][0]["rows"] == "rows 4, 7-8"

    # every original row stays available
    rows = client.get(f"{API}/documents/{doc}/extraction/relationships/{call['id']}/rows", headers=investigator).json()
    assert rows["total"] == 3
    assert [r["row"] for r in rows["sheets"][0]["rows"]] == [4, 7, 8]
    assert rows["sheets"][0]["rows"][0]["cells"][:3] == [A, "OUT", B]


def test_the_same_calls_in_two_files_are_not_counted_twice(client, investigator, case):
    one = f"caller,callee,date\n{A},{B},10/06/2026 10:05\n"
    accept_everything(client, investigator, case, upload(client, investigator, case, "a.csv", one))
    second = upload(client, investigator, case, "b.csv", f"Calling No,Called No,Date\n+91 {A},{B},10-Jun-2026 10:05\n")
    accept_everything(client, investigator, case, second)
    assert len(client.get(f"{API}/cases/{case}/entities", headers=investigator).json()) == 2
    links = client.get(f"{API}/cases/{case}/relationships", headers=investigator).json()
    assert len(links) == 1
    assert [r["filename"] for r in links[0]["metadata"]["records"]] == ["a.csv", "b.csv"]
    assert len(client.get(f"{API}/cases/{case}/timeline", headers=investigator).json()) == 1


def test_a_record_without_a_time_is_not_used_to_judge_movement(client, investigator, case):
    doc = upload(client, investigator, case, "t.csv", f"Mobile,Tower,Latitude,Longitude,Date\n"
                 f"{A},Pune,18.52,73.85,10/06/2026\n{A},Nagpur,21.14,79.08,10/06/2026\n")
    accept_everything(client, investigator, case, doc)
    events = client.get(f"{API}/cases/{case}/timeline", headers=investigator).json()
    assert len(events) == 2 and all(e["location_id"] is None for e in events)
    assert all(e["description"].endswith("(time not recorded)") for e in events)


def test_choosing_the_columns(client, investigator, case):
    doc = upload(client, investigator, case, "odd.csv", f"X1,X2,When\n{A},{B},10/06/2026\n")
    assert client.get(f"{API}/cases/{case}/documents", headers=investigator).json()[0]["read_as"] == "unclear"
    table = client.get(f"{API}/documents/{doc}/table", headers=investigator).json()
    assert table["locked"] is None and table["sheets"][0]["needs_choice"]
    assert table["sheets"][0]["preview"] == [{"row": 2, "cells": [A, B, "10/06/2026"]}]
    assert {"value": "caller", "label": "Phone that called"} in table["roles"]

    def choose(roles):
        return client.put(f"{API}/documents/{doc}/columns", headers=investigator, json={"sheets": {"0": roles}})

    assert choose(["caller", "caller", None]).status_code == 422  # one phone cannot be both
    assert choose(["caller", "callee"]).status_code == 422
    assert choose(["caller", "nonsense", None]).status_code == 422
    assert choose(["caller", "callee", "date"]).status_code == 200
    assert wait(client, investigator, doc)["processing_status"] == "PROCESSED"
    ext = client.get(f"{API}/documents/{doc}/extraction", headers=investigator).json()
    assert [(r["source_name"], r["target_name"]) for r in ext["relationships"]] == [(A, B)]
    assert ext["document"]["read_as"] == "calls"

    # and once more the other way round, without leaving the first reading behind
    assert choose(["callee", "caller", "date"]).status_code == 200
    wait(client, investigator, doc)
    ext = accept_everything(client, investigator, case, doc)
    assert [(r["source_name"], r["target_name"]) for r in ext["relationships"]] == [(B, A)]
    r = choose(["caller", "callee", "date"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "COLUMNS_LOCKED"


def test_excel_upload_and_the_old_format(client, investigator, case):
    doc = upload(client, investigator, case, "calls.xlsx", workbook(Calls=[["A Party", "B Party"], [int(A), int(B)]]))
    ext = client.get(f"{API}/documents/{doc}/extraction", headers=investigator).json()
    assert [r["relationship_type"] for r in ext["relationships"]] == ["CALLED"]
    for name, data in (("old.xls", b"\xd0\xcf\x11\xe0"), ("fake.xlsx", b"hello")):
        r = client.post(f"{API}/cases/{case}/documents", headers=investigator, files={"file": (name, data)})
        assert r.status_code == 400, r.text
    r = client.post(f"{API}/cases/{case}/documents", headers=investigator,
                    files={"file": ("broken.xlsx", b"PK\x03\x04 not really")})
    assert wait(client, investigator, r.json()["id"])["processing_status"] == "FAILED"


def test_a_file_that_is_no_table_has_no_columns(client, investigator, case):
    doc = upload(client, investigator, case, "note.txt", f"{A} called {B}.")
    r = client.put(f"{API}/documents/{doc}/columns", headers=investigator, json={"sheets": {"0": ["caller"]}})
    assert r.status_code == 409
    ext = client.get(f"{API}/documents/{doc}/extraction", headers=investigator).json()
    assert [(x["source_name"], x["target_name"]) for x in ext["relationships"]] == [(A, B)]


def test_a_link_in_text_keeps_a_person_nobody_knew(client, investigator, case):
    doc = upload(client, investigator, case, "fir.txt",
                 "Vehicle MH-12-AB-1234 is registered to Zubin Pestonji.\nThe witness then called the police.\n")
    ext = client.get(f"{API}/documents/{doc}/extraction", headers=investigator).json()
    assert [(r["source_name"], r["relationship_type"], r["target_name"]) for r in ext["relationships"]] == [
        ("Zubin Pestonji", "OWNS", "MH12AB1234")]
    assert {e["candidate_name"] for e in ext["entities"]} == {"Zubin Pestonji", "MH12AB1234"}
    # what could not be used is said, not hidden
    assert "Links left out" in ext["summary"]["stats"]["warnings"][0]


def test_a_day_with_calls_and_messages_reads_well():
    from app.services.table_extraction import describe_day

    _, links, _ = read(f"A Party,B Party,Call Type,Date,Duration\n{A},{B},OUT,10/06/2026 09:00,60\n"
                       f"{A},{B},SMS_OUT,10/06/2026 21:30,0\n")
    details = links[(A, "CALLED", B)].details
    assert describe_day(details, details["days"][0], A, B) == (
        f"{A} called {B} once and sent 1 message between 09:00 and 21:30 (1 min)")


# ================================================= columns nobody may lose silently

@pytest.mark.parametrize("header", ["Account Holder,Account No", "A/c Holder,A/c No", "Held By,Account Number", "Account Owner,Bank Account",
                                    "Registered To,Account No", "Account No Holder,Account No"])
def test_who_holds_an_account(header):
    _, links, sheets = read(f"{header}\nTejas Waghmare,50100800000002\n")
    assert set(links) == {("Tejas Waghmare", "OWNS", "50100800000002")} and not sheets[0]["notes"]


@pytest.mark.parametrize("header, number, kind", [("Vehicle Owner,Vehicle No", "MH12AB1234", "vehicle"), ("Mobile Owner,Mobile No", A, "phone"),
                                                  ("SIM Holder,Mobile", A, "phone")])
def test_who_owns_a_vehicle_or_phone(header, number, kind):
    items, links, _ = read(f"{header}\nTejas Waghmare,{number}\n")
    assert set(links) == {("Tejas Waghmare", "OWNS", number)} and (kind, number) in items


def test_a_column_that_is_not_understood_is_named():
    _, links, sheets = read(f"Name,Mobile No,Zodiac,Empty\nRamesh Kumar,{A},Leo,\n")
    assert links and not sheets[0]["needs_choice"]
    assert sheets[0]["notes"] == ["This column was not understood and left out: Zodiac. If something is missing, choose the meaning of the columns below."]


def test_a_list_that_links_nothing_asks():
    _, links, sheets = read("Zuständig,Account No\nTejas Waghmare,50100800000002\n")
    assert not links and sheets[0]["needs_choice"]
    _, links, sheets = read("Zuständig,Account No\nTejas Waghmare,50100800000002\n", {"0": ["person", "account"]})
    assert links and not sheets[0]["needs_choice"] and not sheets[0]["notes"]


# ============================================================ a phone that jumps

RECORD = f"Call Details of Mobile No {A},,,,,,\nTarget No,Call Type,B Party No,Date,Time,First CGI Lat/Long,First CGI\n"
HOME, NEAR, FAR = "18.5308/73.8475,404-90-1-1", "18.5089/73.9260,404-90-1-2", "18.7546/73.4062,404-90-1-4"  # 9 km and 52 km from home


def jumps(client, headers, case, rows) -> list[dict]:
    doc = upload(client, headers, case, "record.csv", RECORD + "".join(f"{A},OUT,{B},{d},{t},{place}\n" for d, t, place in rows))
    accept_everything(client, headers, case, doc)
    assert client.post(f"{API}/cases/{case}/analysis/run", headers=headers, json={}).status_code == 200
    return client.get(f"{API}/cases/{case}/investigation/contradictions", headers=headers).json()["current_findings"]


def test_a_jump_in_the_middle_of_the_day_is_found(client, investigator, case):
    """The first call at home was hours earlier, so the first records of the day alone look harmless."""
    found = jumps(client, investigator, case, [("06/07/2026", "09:15:00", HOME), ("06/07/2026", "14:00:00", HOME), ("06/07/2026", "14:20:00", FAR)])
    assert len(found) == 1 and "6 Jul 2026, 14:00" in found[0]["title"] and found[0]["details"]["time_difference_min"] == 20
    assert found[0]["supporting_evidence_ids"] and "404-90-1-4" in found[0]["title"]


def test_to_and_fro_is_reported_once_a_day(client, investigator, case):
    found = jumps(client, investigator, case, [("06/07/2026", f"{10 + i}:00:00", HOME) for i in range(6)]
                  + [("06/07/2026", f"{10 + i}:{12 if i == 3 else 20}:00", FAR) for i in range(6)] + [("07/07/2026", "10:00:00", HOME), ("07/07/2026", "10:20:00", FAR)])
    assert sorted(f["details"]["time_difference_min"] for f in found) == [12, 20]  # the clearest pair of the first day


def test_no_jump(client, investigator, case):
    assert jumps(client, investigator, case, [
        ("06/07/2026", "10:00:00", HOME), ("06/07/2026", "10:40:00", FAR),   # 52 km in 40 minutes: a fast road
        ("07/07/2026", "10:00:50", HOME), ("07/07/2026", "10:02:10", NEAR),  # neighbouring towers, and noted to the minute
        ("08/07/2026", "", HOME), ("08/07/2026", "", FAR)]) == []            # no times, so the order is unknown
