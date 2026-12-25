"""Suspicious patterns, from an uploaded file to the finding.

For every rule there is a file that must be flagged and a similar harmless
one that must not. All numbers and names are made up.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

import pytest

API = "/api/v1"
A, B, C, D = "9822044117", "8811122233", "7011122244", "9345678901"


@pytest.fixture()
def case(client, investigator):
    return client.post(f"{API}/cases", headers=investigator, json={"title": "Pattern test"}).json()["id"]


@pytest.fixture()
def analyse(client, investigator, case):
    """Upload the files, accept everything in them and run the analysis."""
    def run(*files):
        for i, text in enumerate(files):
            r = client.post(f"{API}/cases/{case}/documents", headers=investigator,
                            files={"file": (f"{i}.csv", text.encode())})
            assert r.status_code == 201, r.text
            doc = r.json()["id"]
            for _ in range(300):
                d = client.get(f"{API}/documents/{doc}/status", headers=investigator).json()
                if d["processing_status"] in ("PROCESSED", "FAILED"):
                    break
                time.sleep(0.05)
            assert d["processing_status"] == "PROCESSED", d
            found = client.get(f"{API}/documents/{doc}/extraction", headers=investigator).json()
            for category, key in (("entity", "entities"), ("relationship", "relationships")):
                ids = [x["id"] for x in found[key] if x["status"] == "PENDING"]
                if ids:
                    r = client.post(f"{API}/cases/{case}/review/bulk", headers=investigator,
                                    json={"category": category, "action": "confirm", "item_ids": ids})
                    assert r.json()["applied"] == len(ids), r.text
        r = client.post(f"{API}/cases/{case}/analysis/run", headers=investigator)
        assert r.status_code == 200, r.text
        r = client.get(f"{API}/cases/{case}/investigation/patterns", headers=investigator)
        assert r.status_code == 200, r.text
        return {f["details"]["pattern_type"]: f for f in r.json()["current_findings"]}
    return run


def record(phone, calls):
    """The call record of one phone: [(other phone, when, tower), ...]"""
    lines = ["Target No,Call Type,B Party No,Date,Time,Dur(s),First CGI"]
    lines += [f"{phone},OUT,{b},{t:%d/%m/%Y},{t:%H:%M:%S},30,{tower}" for b, t, tower in calls]
    return "\n".join(lines) + "\n"


START = datetime(2026, 6, 1, 10, 0)


# ------------------------------------------------------------ throwaway phone

def test_a_phone_with_few_contacts_for_a_few_days(analyse):
    calls = [(pick, START + timedelta(days=n), "T1") for n, pick in enumerate((B, C, B, B, C, B))]
    f = analyse(record(A, calls), f"Name,Mobile\nVikram Rao,{A}\nVikram Rao,{D}\n")["SHORT_LIVED_PHONE"]
    assert f["title"] == f"Possible throwaway phone: {A} (Vikram Rao)"
    assert f["summary"] == "Only 2 contacts and 6 calls or messages in 6 days (1 Jun 2026 to 6 Jun 2026)."
    assert f["details"]["severity"] == "HIGH"       # the same person has a second phone
    assert any(D in line for line in f["explanation"])
    assert f["supporting_relationship_ids"] and f["supporting_evidence_ids"]


def test_other_phones_in_the_record_are_not_judged(analyse):
    """Everyone in A's record seems to talk to A alone, some only for a few
    days. That says nothing about them: their own records are not here."""
    calls = [(f"98110000{n // 6:02d}", START + timedelta(days=n), "T1") for n in range(54)]
    assert "SHORT_LIVED_PHONE" not in analyse(record(A, calls))


def test_a_long_used_phone_with_few_contacts_is_fine(analyse):
    assert "SHORT_LIVED_PHONE" not in analyse(record(A, [(B, START + timedelta(days=9 * n), "T1") for n in range(8)]))


# ---------------------------------------------------------------- unusual day

def test_a_day_with_far_more_calls(analyse):
    usual = [(f"981100{n:04d}", START + timedelta(days=n % 12, minutes=n), "T1") for n in range(24)]
    burst = [(B, START + timedelta(days=12, minutes=5 * n), "T1") for n in range(20)]
    f = analyse(record(A, usual + burst))["UNUSUAL_DAY"]
    assert "13 Jun 2026" in f["title"] and f["details"]["calls"] == 20
    assert B in f["explanation"][0]


def test_an_even_number_of_calls_is_fine(analyse):
    calls = [(f"981100{n:04d}", START + timedelta(days=n // 11, minutes=n), "T1") for n in range(110)]
    assert "UNUSUAL_DAY" not in analyse(record(A, calls))


# -------------------------------------------------------------- seen together

def together(offset_minutes, places=("T1", "T2", "T3")):
    mine, theirs = [], []
    for n, tower in enumerate(places):
        t = START + timedelta(days=n)
        mine.append((C, t, tower))
        theirs.append((D, t + timedelta(minutes=offset_minutes), tower))
    return record(A, mine), record(B, theirs)


def test_circles_of_the_same_payments_are_reported_once():
    """1-2-3-1 and 1-2-3-4-1 share two of their steps; 5-6-7-5 is another matter."""
    from app.services.investigation_intelligence import pattern_engine as engine

    class Records:
        name = {i: f"A{i}" for i in range(1, 8)}
        links = [engine.Link(n, "TRANSFERRED_TO", a, b, None, payments=engine.Counter({(f"2026-07-{n + 1:02d}", 50_000.0 - n, None): 1}))
                 for n, (a, b) in enumerate([(1, 2), (2, 3), (3, 1), (3, 4), (4, 1), (5, 6), (6, 7), (7, 5)])]

        def called(self, i):
            return self.name[i]
    found = engine._money_circles(Records())
    assert [p.details["accounts"] for p in found] == [3, 3]


def test_two_phones_that_travel_together(analyse):
    f = analyse(*together(25))["SEEN_TOGETHER"]
    assert A in f["title"] and B in f["title"]
    assert (f["details"]["days"], f["details"]["places"]) == (3, 3)
    assert "1 Jun 2026, 10:25 at Tower T1" in f["explanation"][0]


@pytest.mark.parametrize("files", [together(300), together(25, ("T1", "T1", "T1"))],
                         ids=["hours apart", "always the same place"])
def test_neighbours_are_fine(analyse, files):
    assert "SEEN_TOGETHER" not in analyse(*files)


# --------------------------------------------------------------------- money

BANK = "Date,From Account,To Account,Amount,Mode\n"
X, Y, Z = "50100000000001", "50100000000002", "50100000000003"


def test_money_that_comes_back(analyse):
    f = analyse(f"{BANK}01/06/2026,{X},{Y},200000,NEFT\n03/06/2026,{Y},{Z},190000,NEFT\n"
                f"05/06/2026,{Z},{X},180000,NEFT\n")["MONEY_CIRCLE"]
    assert f["title"] == f"Money returns to {X} through 2 other accounts"
    assert f["summary"] == "Up to 1,80,000 could have gone all the way round."


def test_a_circle_against_the_order_of_time_is_fine(analyse):
    """Z paid X before Y had paid Z, and X paid Y last: no money went round."""
    assert "MONEY_CIRCLE" not in analyse(
        f"{BANK}05/06/2026,{X},{Y},200000,NEFT\n03/06/2026,{Y},{Z},190000,NEFT\n01/06/2026,{Z},{X},180000,NEFT\n")


def deposits(amount, mode, step=3, n=6):
    return BANK + "".join(f"{(START + timedelta(days=step * i)):%d/%m/%Y},{X},{Y},{amount},{mode}\n" for i in range(n))


def test_cash_kept_just_under_the_limit(analyse):
    f = analyse(deposits(49500, "CASH"))["SPLIT_PAYMENTS"]
    assert f["details"]["severity"] == "HIGH"
    assert f["summary"].startswith("6 cash payments between 42,500 and 50,000 from 1 Jun 2026 to 16 Jun 2026, 2,97,000")


@pytest.mark.parametrize("bank", [deposits(49500, "UPI"), deposits(20000, "CASH"), deposits(49500, "CASH", step=20)],
                         ids=["not cash", "small sums", "spread over months"])
def test_ordinary_payments_are_fine(analyse, bank):
    assert "SPLIT_PAYMENTS" not in analyse(bank)


def test_cash_deposits_in_a_bank_statement(analyse):
    rows = "".join(f"{n + 1:02d}/06/2026,BY CASH DEPOSIT,,4{n}900,0\n" for n in range(5, 10))
    f = analyse(f"Statement of Account No {X},,,,\nDate,Narration,Debit,Credit,Balance\n{rows}"
                f"12/06/2026,UPI/DR/1/SAI/sai@okhdfc,1000,,0\n")["SPLIT_PAYMENTS"]
    assert X in f["title"] and f["details"] == {**f["details"], "payments": 5, "cash": True}


def test_unknown_payment_mode_is_said(analyse):
    f = analyse(deposits(49500, "").replace(",Mode", ",Ref"))["SPLIT_PAYMENTS"]
    assert f["details"]["severity"] == "MEDIUM"
    assert any("does not say that these payments were cash" in line for line in f["explanation"])


def test_both_files_of_a_call_are_counted_once(analyse):
    """The record of each phone lists the same calls."""
    times = [START + timedelta(days=n) for n in range(6)]
    a = record(A, [(B, t, "T1") for t in times])
    b = record(B, [(A, t, "T1") for t in times]).replace(",OUT,", ",IN,")
    f = analyse(a, b)["SHORT_LIVED_PHONE"]
    assert f["details"]["calls"] == 6
