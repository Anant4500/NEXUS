"""Works a whole case on a real NEXUS, the way a team would.

    python scripts/live_check.py

Sets NEXUS up from nothing in a temporary folder, starts it with the settings
of the live site, and signs in as several people. They open a case, add a
colleague, upload and review files at the same moment, analyse, make a report,
and so on. Your own cases are not touched. Everything is removed at the end.

The web app has to be built first (npm run build); scripts/check.py does both.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")
SAMPLES = os.path.join(ROOT, "docs", "demo", "samples")
ADMIN = "head@agency.example"

passed: list[str] = []
failed: list[str] = []


def check(what: str, good: bool, detail: object = "") -> None:
    (passed if good else failed).append(what)
    print(f"  {'ok  ' if good else 'FAIL'}  {what}" + (f"   [{str(detail)[:300]}]" if detail and not good else ""), flush=True)


def part(title: str) -> None:
    print(f"\n{title}", flush=True)


class Answer:
    def __init__(self, status: int, body: bytes, headers) -> None:
        self.status, self.body, self.headers = status, body, headers

    @property
    def json(self):
        return json.loads(self.body) if self.body else None

    @property
    def error(self) -> str:
        try:
            return self.json["error"]["code"]
        except (ValueError, KeyError, TypeError):
            return ""


class Server:
    """A NEXUS of its own: empty data folder, live settings, free port."""

    def __init__(self) -> None:
        self.folder = tempfile.mkdtemp(prefix="nexus-live-check-")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.env = {**os.environ, "DATA_DIR": self.folder, "DATABASE_URL": "", "STORAGE_BACKEND": "local",
                    "STORAGE_ROOT": "", "APP_ENV": "production", "PORT": str(self.port), "PYTHONIOENCODING": "utf-8",
                    "LLM_PROVIDER": "", "GEMINI_API_KEY": "", "CORS_ORIGINS": "", "WORKER_ENABLED": "true"}
        self.log = open(os.path.join(self.folder, "server.log"), "ab")
        self.process: subprocess.Popen | None = None

    def start(self) -> None:
        self.process = subprocess.Popen([sys.executable, "run.py"], cwd=BACKEND, env=self.env,
                                        stdout=self.log, stderr=subprocess.STDOUT)
        end = time.time() + 60
        while time.time() < end:
            if self.process.poll() is not None:
                raise RuntimeError("NEXUS stopped while starting:\n" + self.tail())
            try:
                if self.send("GET", "/api/v1/readyz").status == 200:
                    return
            except OSError:
                pass
            time.sleep(0.2)
        raise RuntimeError("NEXUS did not start within a minute:\n" + self.tail())

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def remove(self) -> None:
        self.stop()
        self.log.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def tail(self, lines: int = 25) -> str:
        with open(os.path.join(self.folder, "server.log"), encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:])

    def send(self, method: str, path: str, data: bytes | None = None, headers: dict | None = None) -> Answer:
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                         headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=90) as r:
                return Answer(r.status, r.read(), r.headers)
        except urllib.error.HTTPError as e:
            return Answer(e.code, e.read(), e.headers)

    def create_admin(self, password: str) -> None:
        """The real command, with the password given instead of typed."""
        code = ("import os\nfrom app import manage\nmanage._ask_password = lambda: os.environ['CHECK_PASSWORD']\n"
                f"raise SystemExit(manage.main(['create-admin', '--email', '{ADMIN}', '--name', 'Head Of Unit']))")
        done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=90,
                              env={**self.env, "CHECK_PASSWORD": password})
        if done.returncode:
            raise RuntimeError("The first administrator could not be created:\n" + done.stdout + done.stderr)


class Person:
    """Somebody in front of a browser: signs in and keeps the cookie."""

    def __init__(self, server: Server, email: str, password: str) -> None:
        self.server, self.email, self.cookie, self.cookie_line = server, email, "", ""
        self.sign_in(password)

    def sign_in(self, password: str) -> Answer:
        r = self("POST", "/auth/login", {"email": self.email, "password": password})
        if r.status == 200:
            self.cookie_line = r.headers["Set-Cookie"]
            self.cookie = self.cookie_line.split(";")[0]
        return r

    def __call__(self, method: str, path: str, body=None, data: bytes | None = None,
                 kind: str = "application/json") -> Answer:
        if body is not None:
            data = json.dumps(body).encode()
        headers = {"Content-Type": kind}
        if self.cookie:
            headers["Cookie"] = self.cookie
        return self.server.send(method, "/api/v1" + path, data, headers)

    def get(self, path: str):
        r = self("GET", path)
        if r.status != 200:
            raise RuntimeError(f"GET {path} for {self.email}: {r.status} {r.body[:300]!r}")
        return r.json

    def upload(self, case: int, name: str, content: bytes) -> Answer:
        edge = uuid.uuid4().hex
        return self("POST", f"/cases/{case}/documents", data=(
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n\r\n'.encode()
            + content + f"\r\n--{edge}--\r\n".encode()), kind=f"multipart/form-data; boundary={edge}")

    def wait(self, case: int, seconds: int = 90) -> list[dict]:
        """Until every file of the case has been read."""
        end = time.time() + seconds
        while time.time() < end:
            files = self.get(f"/cases/{case}/documents")
            if all(f["processing_status"] in ("PROCESSED", "FAILED") for f in files):
                time.sleep(0.3)  # the state of the case follows right after the last file
                return files
            time.sleep(0.2)
        raise RuntimeError("The files were not read in time.")

    def decide(self, case: int, category: str, ids: list[int], action: str = "confirm") -> Answer:
        return self("POST", f"/cases/{case}/review/bulk", {"category": category, "action": action, "item_ids": ids})

    def accept_everything(self, case: int) -> None:
        for _ in range(2):
            for category, key, field in WAITING:
                ids = [x[field] for x in self.get(f"/cases/{case}/review/queue")[key]]
                for i in range(0, len(ids), 50):
                    self.decide(case, category, ids[i:i + 50])


WAITING = (("match", "potential_duplicates", "match_id"), ("entity", "new_entities", "id"),
           ("relationship", "candidate_relationships", "id"))


def together(*jobs) -> list:
    """Does all of it at the same moment."""
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [f.result() for f in [pool.submit(j) for j in jobs]]


def sample(*path: str) -> tuple[str, bytes]:
    with open(os.path.join(SAMPLES, *path), "rb") as f:
        return path[-1], f.read()


def web_app(server: Server) -> None:
    part("The web app")
    start = server.send("GET", "/")
    check("the start page is sent", start.status == 200 and b'id="root"' in start.body)
    check("every page of a case can be opened directly",
          server.send("GET", "/cases/4/graph").body == start.body == server.send("GET", "/login").body)
    parts = [x.split('"')[0] for x in start.body.decode().split('src="')[1:]] + [
        x.split('"')[0] for x in start.body.decode().split('href="')[1:]]
    broken = [x for x in parts if x.startswith("/") and server.send("GET", x).status != 200]
    check("everything the start page loads is there", len(parts) >= 3 and not broken, broken)
    check("pages may only load from NEXUS itself, and pictures of the map",
          "script-src 'self';" in start.headers["Content-Security-Policy"] and start.headers["X-Frame-Options"] == "DENY")
    check("the description for programmers is not public",
          b'id="root"' in server.send("GET", "/openapi.json").body and b'id="root"' in server.send("GET", "/docs").body)
    check("nothing is told without signing in", all(server.send("GET", "/api/v1" + p).status == 401 for p in (
        "/cases", "/cases/1", "/users", "/alerts", "/cases/1/graph", "/documents/1", "/cases/1/reports")))


def accounts(server: Server, password: str) -> tuple[Person, dict[str, Person]]:
    part("Accounts")
    head = Person(server, ADMIN, password)
    check("the first administrator can sign in", bool(head.cookie))
    check("the sign-in is kept safe in the browser",
          all(x in head.cookie_line for x in ("HttpOnly", "Secure", "SameSite=strict")), head.cookie_line.split(";", 1)[-1])
    people = {}
    for name, role in (("Priya Nair", "INVESTIGATOR"), ("Kiran Rao", "INVESTIGATOR"),
                       ("Outside Person", "INVESTIGATOR"), ("Anil Desai", "ANALYST")):
        first = name.split()[0].lower()
        made = head("POST", "/users", {"name": name, "email": f"{first}@agency.example", "role": role})
        temporary, own = made.json["temporary_password"], "Own-" + secrets.token_urlsafe(12)
        person = Person(server, f"{first}@agency.example", temporary)
        if first == "priya":
            check("a temporary password only lets you choose your own", person("GET", "/cases").error
                  == person("POST", "/cases", {"title": "X"}).error == "PASSWORD_CHANGE_REQUIRED")
        changed = person("POST", "/auth/password", {"current_password": temporary, "new_password": own})
        person.sign_in(own)
        if first == "priya":
            check("the own password works, the temporary one no longer", changed.status == 204
                  and person("GET", "/cases").status == 200 and person.sign_in(temporary).status == 401)
            person.sign_in(own)
        people[first] = person
    check("investigators cannot manage accounts", people["kiran"]("GET", "/users").status == 403
          and people["kiran"]("POST", "/users", {"name": "X Y", "email": "x@agency.example", "role": "ADMIN"}).status == 403)
    return head, people


def team(people: dict[str, Person]) -> int:
    part("A case and its team")
    priya, kiran, outside, anil = (people[x] for x in ("priya", "kiran", "outside", "anil"))
    made = priya("POST", "/cases", {"title": "Live check", "priority": "HIGH"})
    case = made.json["id"]
    check("an investigator opens a case, and leads it", made.status == 201
          and priya.get(f"/cases/{case}")["my_access"]["team_role"] == "LEAD")
    check("a colleague who is not on the team does not know of it", kiran("GET", f"/cases/{case}").status == 404
          and case not in [c["id"] for c in kiran.get("/cases")])
    for first in ("Kiran", "Anil"):
        found = priya.get(f"/cases/{case}/team/people?q={first}")
        added = priya("POST", f"/cases/{case}/team", {"user_id": found[0]["id"], "team_role": "MEMBER"})
        check(f"{first} is found by name and added", added.status == 201)
    check("now both see it", kiran("GET", f"/cases/{case}").status == 200 and anil("GET", f"/cases/{case}").status == 200)
    told = kiran.get("/alerts")["items"]
    check("the bell tells the new member", bool(told) and "added you to the team" in told[0]["title"])
    paths = ("", "/documents", "/entities", "/graph", "/timeline", "/evidence", "/reports", "/team", "/review/queue",
             "/audit", "/investigation/patterns", "/copilot/status")
    check("somebody outside the team gets nothing at all",
          all(outside("GET", f"/cases/{case}{p}").status == 404 for p in paths)
          and outside.upload(case, "x.txt", b"x").status == 404)
    return case


def evidence(people: dict[str, Person], case: int) -> None:
    part("Evidence, uploaded by two people at the same moment")
    priya, kiran, anil = (people[x] for x in ("priya", "kiran", "anil"))
    folder = os.path.join(SAMPLES, "patterns")
    names = [n for n in sorted(os.listdir(folder)) if not n.endswith(".png")]
    first, second = names[::2], names[1::2]
    sent = together(*[lambda n=n: priya.upload(case, *sample("patterns", n)) for n in first],
                    *[lambda n=n: kiran.upload(case, *sample("patterns", n)) for n in second])
    check(f"{len(names)} files arrive", all(r.status == 201 for r in sent), [(r.status, r.error) for r in sent])
    files = priya.wait(case)
    check("all of them are read", len(files) == len(names) and all(f["processing_status"] == "PROCESSED" for f in files),
          [(f["filename"], f["processing_status"]) for f in files])
    check("it is known who uploaded what", {f["filename"]: f["uploaded_by_name"] for f in files}
          == {**dict.fromkeys(first, "Priya Nair"), **dict.fromkeys(second, "Kiran Rao")})
    again = kiran.upload(case, *sample("patterns", names[0]))
    check("the same file a second time is noticed", again.status == 409, (again.status, again.error))
    check("a broken file is refused", kiran.upload(case, "x.pdf", b"not a pdf").status == 400
          and kiran.upload(case, "x.exe", b"MZ").status in (400, 415))
    check("an analyst cannot upload", anil.upload(case, "x.txt", b"x").status == 403)
    name, content = sample("patterns", names[0])
    file = next(f for f in files if f["filename"] == name)
    check("a file comes back exactly as it was", anil("GET", f"/cases/{case}/documents/{file['id']}/download").body == content)


def review(people: dict[str, Person], case: int) -> None:
    part("Review, by two people at the same moment")
    priya, kiran, anil = (people[x] for x in ("priya", "kiran", "anil"))
    queue = priya.get(f"/cases/{case}/review/queue")
    ids = [x["id"] for x in queue["new_entities"]]
    check("there is something to review", len(ids) > 10, len(ids))
    check("an analyst cannot decide", anil.decide(case, "entity", ids[:1]).status == 403)
    # both accept the same ten items at once
    both = together(lambda: priya.decide(case, "entity", ids[:10]), lambda: kiran.decide(case, "entity", ids[:10]))
    accepted = sum(r.json.get("applied", 0) for r in both if r.status == 200)
    check("an item accepted by both counts once", all(r.status == 200 for r in both) and accepted == 10,
          [(r.status, r.body[:120]) for r in both])
    together(lambda: priya.accept_everything(case), lambda: kiran.accept_everything(case))
    priya.accept_everything(case)
    left = priya.get(f"/cases/{case}/review/queue")
    check("nothing is left over", not any(left[k] for _, k, _ in WAITING), {k: len(left[k]) for _, k, _ in WAITING})
    entities = priya.get(f"/cases/{case}/entities")
    names = [(e["entity_type"], e["canonical_name"].casefold()) for e in entities]
    check("nobody is in the case twice", len(names) == len(set(names)), [n for n in names if names.count(n) > 1])
    links = priya.get(f"/cases/{case}/relationships")
    pairs = [(x["source_entity_id"], x["relationship_type"], x["target_entity_id"]) for x in links]
    check("no link is in the case twice", len(pairs) == len(set(pairs)))


def analysis(people: dict[str, Person], case: int) -> None:
    part("Analysis")
    priya, kiran, anil = (people[x] for x in ("priya", "kiran", "anil"))
    check("an analyst cannot start it", anil("POST", f"/cases/{case}/analysis/run", {}).status == 403)
    runs = together(lambda: priya("POST", f"/cases/{case}/analysis/run", {}),
                    lambda: kiran("POST", f"/cases/{case}/analysis/run", {}))
    check("two people starting it at once is no problem", all(r.status == 200 for r in runs),
          [(r.status, r.body[:200]) for r in runs])
    status = priya.get(f"/cases/{case}/analysis/status")
    check("the case is up to date", status["state"] == "up-to-date", status["state"])
    found = priya.get(f"/cases/{case}/investigation/patterns")["current_findings"]
    kinds = sorted(f["details"]["pattern_type"] for f in found)
    check("all five hidden patterns are found, each once", len(kinds) == len(set(kinds)) == 5, kinds)
    for f in priya.get(f"/cases/{case}/investigation/findings")["current_findings"]:
        if f["finding_type"] == "SUSPICIOUS_PATTERN" and not f["supporting_evidence_ids"]:
            check(f"the source is named: {f['title']}", False)
    graph = kiran.get(f"/cases/{case}/graph")
    check("the graph has its people and links", len(graph["nodes"]) > 20 and len(graph["edges"]) > 20,
          (len(graph["nodes"]), len(graph["edges"])))
    check("the timeline and the map are filled", len(kiran.get(f"/cases/{case}/timeline")) > 20
          and any(p["latitude"] for p in kiran.get(f"/cases/{case}/locations")))
    hit = kiran.get("/search?q=" + "%2B91%2090000%2022201")
    check("the search finds a number however it is written", "9000022201" in json.dumps(hit))
    said = kiran("POST", f"/cases/{case}/copilot/ask", {"question": "Who called 9000022201?"})
    check("the Copilot answers from the case and names its records", said.status == 200 and said.json["citations"])
    check("the bell tells the others", any("ran the analysis" in a["title"] for a in
                                         kiran.get("/alerts")["items"] + priya.get("/alerts")["items"]))


def report(server: Server, people: dict[str, Person], case: int) -> None:
    part("The report")
    priya, kiran, outside, anil = (people[x] for x in ("priya", "kiran", "outside", "anil"))
    made = together(lambda: kiran("POST", f"/cases/{case}/reports", {}), lambda: priya("POST", f"/cases/{case}/reports", {}))
    check("two reports at the same moment get two numbers", [r.status for r in made] == [201, 201]
          and sorted(r.json["number"] for r in made) == [1, 2], [(r.status, r.body[:200]) for r in made])
    one = made[0].json
    pdf = anil("GET", f"/cases/{case}/reports/{one['id']}/download")
    check("an analyst can download it", pdf.status == 200 and pdf.body[:5] == b"%PDF-")
    check("it is the report that was made", hashlib.sha256(pdf.body).hexdigest() == one["sha256"])
    check("nobody else can", outside("GET", f"/cases/{case}/reports/{one['id']}/download").status == 404
          and server.send("GET", f"/api/v1/cases/{case}/reports/{one['id']}/download").status == 401)
    check("an analyst cannot make one", anil("POST", f"/cases/{case}/reports", {}).status == 403)


def later(server: Server, people: dict[str, Person], case: int) -> None:
    part("Afterwards")
    priya, kiran, anil = (people[x] for x in ("priya", "kiran", "anil"))
    kiran.upload(case, "late.txt", b"On 2026-07-30 21:15, Imran Sheikh was seen at Swargate.\n")
    kiran.wait(case)
    kiran.accept_everything(case)
    check("new evidence makes the analysis out of date", priya.get(f"/cases/{case}/analysis/status")["state"] == "stale")
    check("running it again brings it up to date", priya("POST", f"/cases/{case}/analysis/run", {}).status == 200
          and priya.get(f"/cases/{case}/analysis/status")["state"] == "up-to-date")
    done = [x["action"] for x in priya.get(f"/cases/{case}/audit")["items"]] if isinstance(
        priya.get(f"/cases/{case}/audit"), dict) and "items" in priya.get(f"/cases/{case}/audit") else [
        x["action"] for x in next(v for v in priya.get(f"/cases/{case}/audit").values() if isinstance(v, list))]
    check("the record says who did what", {"ANALYSIS_RUN", "REPORT_CREATED"} <= set(done), sorted(set(done)))

    before = {p: priya.get(f"/cases/{case}{p}") for p in ("/entities", "/relationships", "/evidence", "/reports", "/documents")}
    server.stop()
    server.start()
    check("after a restart everything is still there, and people stay signed in",
          all(priya.get(f"/cases/{case}{p}") == was for p, was in before.items()))

    member = next(m for m in priya.get(f"/cases/{case}/team") if m["name"] == "Kiran Rao")
    priya("DELETE", f"/cases/{case}/team/{member['user_id']}")
    check("somebody taken off the team is out at once", kiran("GET", f"/cases/{case}").status == 404
          and kiran.upload(case, "y.txt", b"y").status == 404)
    check("and is told so", "took you off the team" in kiran.get("/alerts")["items"][0]["title"])
    closed = priya("POST", f"/cases/{case}/close", {})
    check("the lead closes the case", closed.status == 200, closed.body[:200])
    check("a closed case takes nothing more, but can be read", priya.upload(case, "z.txt", b"z").status in (403, 409)
          and priya("GET", f"/cases/{case}").status == 200)
    out = anil("POST", "/auth/logout")
    check("signing out ends the session", out.status in (200, 204) and anil("GET", "/cases").status == 401)


def main() -> int:
    began, password = time.time(), "Head-" + secrets.token_urlsafe(12)
    print("\nNEXUS live check: a fresh installation, a whole case, several people")
    server = Server()
    try:
        server.create_admin(password)
        server.start()
        web_app(server)
        _, people = accounts(server, password)
        case = team(people)
        evidence(people, case)
        review(people, case)
        analysis(people, case)
        report(server, people, case)
        later(server, people, case)
        part("The server")
        log = server.tail(100000)
        check("nothing went wrong behind the scenes", not any(
            x in log for x in ("Traceback", " ERROR ", "database is locked")), log[log.find("Traceback"):][:1500])
    except (RuntimeError, OSError, KeyError, IndexError, StopIteration, TypeError, ValueError) as exc:
        import traceback
        traceback.print_exc()
        failed.append(f"stopped early: {exc}")
        print(server.tail())
    finally:
        server.remove()
    print(f"\n{len(passed)} checks passed, {len(failed)} failed, in {time.time() - began:.0f} seconds.")
    for what in failed:
        print("  FAILED:", what)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
