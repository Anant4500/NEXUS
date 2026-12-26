# NEXUS: Implementation Plan

**Updated:** 26 December 2026
**Goal:** build and test on this PC first, then put NEXUS live on the internet, where each investigation team works together.
**Way of working:** one step at a time. Each step is finished, checked, saved and shown before the next one starts.

---

## 1. What the app must do

NEXUS is a shared workspace for criminal investigations.

1. An investigator **opens a case** and **adds the other investigators** working on it.
2. **Everyone on the team uploads evidence** to the same case: call lists, phone number lists, bank transactions, tower data, FIRs, statements and reports.
3. NEXUS **reads the files** and finds people, phones, vehicles, accounts, places and the links between them.
4. The **team reviews** what was found. Only accepted items become part of the case.
5. NEXUS **builds the graph** and finds connections, key people, contradictions, timelines and gaps.
6. The team **produces the investigation report**.

### Where the app stands against that

| Step | Today | Fixed in |
|---|---|---|
| Sign in and open the app | **Works** since step 3 | Done |
| Several investigators on one case | **Works** since step 4 | Done |
| Open a case | **Works** since step 3. It failed every time before | Done |
| Upload evidence | **Works** for PDF, text, CSV, Excel (`.xlsx`), scans and photos since step 5 | Done |
| Read call and phone lists | **Works** since step 5, also bank and tower files | Done |
| Review what was found | **Works** since step 5. Calls are grouped, and a list can be accepted in one step | Done |
| Graph | **Works** since step 5. Until then no case ever showed its graph: the boxes stayed invisible | Done |
| Run analysis | **Works** at any point in a case since step 6 | Done |
| Search | **Works** since step 6, also inside files and in every way of writing a number or name | Done |
| Investigation report | **Works** since step 7: a PDF, numbered and kept with its fingerprint | Done |
| Know what the others did | **Works** since step 8: the bell shows what happened in your cases | Done |

### How call and phone lists were read before step 5

All eight are read correctly now:

| File | Result |
|---|---|
| Headers `caller, callee`, numbers starting with 9 | Works |
| Same file, numbers starting with 7 or 8 | Phones found, **no calls linked** |
| Numbers written as `+91 98220 44117` | Phones found, **no calls linked** |
| Headers `A Party, B Party` | **Nothing found** |
| Headers `Calling Number, Called Number` | **Nothing found** |
| Phone list with `Name, Phone Number` | Names found, **phones ignored** |
| Phone list with `Subscriber Name, Mobile No` | **Nothing found** |
| 500 calls between 9 phones | **1,500 items to review by hand** instead of about 30 |

---

## 2. What replaces Supabase

| Supabase provided | Replacement |
|---|---|
| Database | **SQLite**, one file on this PC. PostgreSQL remains possible later |
| Login | **Built-in email and password login** |
| File storage | **A folder on this PC** |

SQLite was tested on a separate copy. With two small fixes, all document upload and case workflow tests passed.

---

## 3. The steps

### Step 1: Save the current work ✅ Done

Your uncommitted changes are saved on a new branch, `local-first`. `main` is unchanged.

### Step 2: Local database and file storage ✅ Done

- The database is one SQLite file, and uploads are stored beside it. Both are in `backend/local_data`, so backing up that folder backs up everything.
- Dates, linked deletes and several people saving at once now work correctly on SQLite.
- The old Supabase settings are kept in `backend/.env.supabase.local`, which Git ignores. The frontend's Supabase settings go in step 3, together with the login.
- Automated tests use a temporary database and can no longer touch real data.
- Fixed a mistake in the demo data that linked vehicles to people instead of places.

**Result:** the backend starts in about 5 seconds, connects to nothing outside this PC, and keeps its data after a restart.
### Step 3: Login and one-click start ✅ Done

Built for a public website from the start:

- Email and password login. Passwords are stored only as one-way hashes, and five wrong tries pause that email for 15 minutes.
- **New accounts need an administrator's approval.** Asking for an account gives no access by itself.
- **The first administrator is created on the server**, never by whoever signs up first.
- A Users page: approve requests, set roles, issue temporary passwords, and switch accounts off, which signs the person out at once.
- Signing out, sign-ins, failed tries and account changes are all recorded.
- `start.bat` starts everything on this PC. Three demo users are in `backend/local_data/demo-logins.txt`; demo users cannot be created on the live site.
- Supabase is gone from the app.
- Fixed: nobody could create a case from the app. Case numbers are now filled in automatically.

**Result:** checked in the browser: sign in, ask for an account, approve it, create a case, upload a call list and see it processed.

### Step 4: Case teams ✅ Done

- Each case has one or more **leads** and **team members**. Whoever opens a case leads it. A lead adds or removes people on the new Team tab, and a case always keeps at least one lead.
- Everyone on the team can upload, review, analyse and report. Only a lead, a supervisor or an admin can change the team or close the case.
- **Analysts can only read,** and only the cases they are added to. Before, they could read every case. Buttons they cannot use are hidden.
- The case shows who uploaded each file, who accepted or rejected each item, and a list of recent team activity. Open pages refresh by themselves.
- If two people decide the same item at once, the second is told who already decided it.
- Files can be deleted by the person who uploaded them or by a lead.
- **People outside the team get "does not exist"** for the case, its files, its history, its search results and its links to other cases. This closes the security holes from the blueprint report.
- Demo cases stay visible to everyone and have no team. Real and demo cases are never compared with each other.
- Also fixed: opening a file's review page left the whole screen blank, and search crashed every time. If any page fails now, the menu stays usable.

**Result:** checked in the browser with two investigators on one case, an admin, a read-only analyst, and an outsider who could not see it.

### Step 5: Evidence files ✅ Done

- **Call lists** are recognised from the column names that Airtel, Jio, Vi and others use, with title lines above the table, and with incoming calls credited to the phone that made them.
- **One form for every number:** `9822044117`, `+91 98220 44117` and `098220-44117` are the same phone. The same goes for vehicle and account numbers.
- **Phone lists** connect each number to its owner. **Bank files** link accounts with totals. **Tower files** link phones to places, with the coordinates from the file.
- **Excel files** (`.xlsx`), every sheet. The old `.xls` format is refused with advice on how to save it.
- **Rows are grouped:** one link per pair of phones with the number of calls, first and last call and total duration. "Show rows" opens the original rows of the file.
- **Accept all** decides a whole list in one step, after a confirmation.
- Accepted calls, transfers and tower records appear on the **timeline**, one entry per day and pair. It can be searched and filtered.
- **Scans and photos** are read with Tesseract, which NEXUS now finds on Windows by itself.
- If the columns are not recognised, NEXUS shows them and **the investigator chooses** what each one means. Wrong guesses can be corrected the same way.
- Rows that could not be used are counted and explained, never skipped silently.
- Limits are now 100,000 rows and 25 MB per file. A six-month call record (6,000 rows) is read in about two seconds.
- Also fixed: the graph was never visible in any case; times from evidence were shown 5½ hours late; links to a person not yet known were dropped without a word.

**Result:** checked in the browser with a call list, an Excel file with two sheets, a file with unknown columns and a scan, up to the graph, map and timeline.

### Step 6: Case workflow and search ✅ Done

- **Analysis at any time.** It uses whatever is accepted so far, also while other items still wait, after new uploads, and on the demo cases. Both analysis buttons now do the same, including the network part.
- **The case state follows the facts.** Uploading after an analysis, rejecting everything, or setting items aside no longer leaves a case stuck. A closed case takes nothing more.
- **Suspicious patterns** on the Intelligence tab, each with its rule and with harmless explanations to rule out: possible throwaway phones, money that returns to its starting account, payments split to stay under Rs 50,000, two phones that travel together, and days with unusually many calls. A phone is judged only when its own call record is in the case.
- **Bank statements** of a single account are read, including cash deposits and UPI ids in the description.
- **People and places in running text** are found by common Indian names and by the words around them, in English, Hindi, Marathi and Urdu. Names in other scripts get their usual English spelling, so they match the other files.
- **Search** finds `+91 98220 44117` as `9822044117`, `राजेश` as Rajesh, words in any order, and words inside files. Items nobody has reviewed yet are marked.
- **Scans in Hindi, Marathi and Urdu** are read. The picture is shown next to the text, so numbers can be compared. Every file can be opened in its original form.
- Also fixed: a page with several dates gave every sighting the first date; "Not a match" was ignored for people with the same name, who were then merged; CSV files without commas were refused at the upload; evidence found by the search opened the wrong place.

**Result:** checked in the browser with eight made-up files. All five patterns hidden in them were found, and none was reported in the harmless test files.

**Known limit:** in Urdu scans, vehicle numbers written in Latin letters can be misread. Compare them with the picture.

### Step 7: Investigation report ✅ Done

- **Make a report** on the Reports tab of a case. If the analysis is out of date, it runs first by itself.
- **What is in the PDF:** a first page with what stands out, then team, files, people, phones, accounts and vehicles, a picture of the connections, calls, money, suspicious patterns, contradictions, timeline, who is in contact with whom, open questions, and how the report was made. A sample is in `docs/demo/sample_report.pdf`.
- **Every finding names its source:** the file and the rows, lines or pages. No internal numbers are printed.
- **It says what is missing:** items nobody has reviewed yet, files that could not be read, and an analysis that is out of date.
- **Hindi, Marathi and Urdu** quotes are printed in their own letters.
- **Kept unchanged.** Each report has a number, who made it, when, and a SHA-256 fingerprint. A PDF that was altered on the server is not handed out. Making and downloading are both in the audit trail.
- **Who may:** the team makes reports, analysts can only download, and people outside the team are told that nothing exists.
- Also fixed: evidence of items and of links with the same number was mixed up; a link stated by two files counted only one of them; "The same person also has" named a bank account among the phones; the same circle of payments was reported several times; two people saving files at the same moment could get an error; "Retry failed files" said it was finished before the files were read again.

**Result:** the made-up sample case gives a 9-page PDF in about a second; a case with 9,000 records gives 16 pages in two seconds.

**Known limits:** the report text is in English. Long lists are shortened to the most important entries, and the report says so. Copying Hindi, Marathi or Urdu text out of the PDF can give wrong letters, although they are printed correctly.

### Step 8: Remaining screens ✅ Done

- **Alerts.** The bell in the top bar tells each person what happened in the cases they are on the team of: files that are ready to review or could not be read, an analysis or a report made by a teammate, being added to a team or taken off it, a closed case. Administrators also hear of people who ask for an account. Nobody hears of a case they are not on. Each kind can be switched off under Settings.
- **Old addresses removed.** The backend's first generation of analysis addresses is gone, with the files behind it. No screen used them, and they knew nothing of cases and teams.
- **The built version works.** The light and dark theme and the streets on the maps were blocked there. The server also sends the right messages for missing pages and always hands out the newest version after an update.
- **Every screen checked** in the development and the built version. The built version was also checked in medium and phone-sized windows, and as investigator and analyst. No errors, nothing cut off, and analysts see no buttons they may not use.
- **Faults found on that walk and fixed:**
  - The Hypotheses, Contradictions and Gaps tabs were empty in real cases, although the analysis had found something.
  - A second analysis left hypotheses with their old score, marked "Stale" for good. Evidence impact and the Copilot counted every finding twice.
  - Two conflicts of the same person had the same title. Titles now name the places and the time.
  - The overview showed the oldest events as "latest".
  - Going from one case straight to another could leave the first case on the screen.
  - The map opened in the wrong place and showed only some of its pins.
  - Real cases carried the banner "made-up data". It is now only on the demo cases.
  - Settings had switches that did nothing. They are gone.
  - The case list and evidence impact were slow in large cases.
  - Internal codes and numbers were shown in many places. They are now plain words.
- **Done early:** the separate Investigations section, an older copy of Cases that was never connected, is removed.

**Result:** 692 automated tests pass. Analysing a case with 9,000 records again takes about 3 seconds instead of 6.

**Known limits:** a case cannot be closed or reopened from the screens yet. The audit trail records who did what, but it is not protected against somebody who can change the database itself.

### Step 9: Full test ✅ Done

- **One command checks everything:** double-click `check.bat`. It takes about two minutes, works on temporary data only, and NEXUS may keep running meanwhile. It builds the web app, runs all automated tests, and then installs a fresh NEXUS with the settings of the live site and works a whole case on it as five people, partly at the same moment (55 checks).
- **The automated tests** use the new login and a database of their own (since steps 2 and 3). New: none is skipped any more, none depends on luck or on the order, and each of the 108 addresses of the backend is tested.
- **Old check scripts removed.** Six scripts that asked for logins and addresses that no longer exist. The check above replaces them.
- **Two investigators worked a case in the browser,** on a fresh installation, from the first sign-in to the report. Found and fixed:
  - **The Copilot and the path search could turn a link around:** "9000022202 owns Sameer Katkar", or the wrong person as the caller. Every link is now told the way it was recorded.
  - Two people starting the analysis at the same moment stored every finding twice.
  - The overview still said "0 entities, upload your first document" after everything was done. An open case now follows the work of the whole team by itself, and closes when somebody is taken off the team.
  - Half of all findings were noise: a call and its place in the same row of a call record were reported as a coincidence.
  - The Reports tab hid the suspicious patterns behind that noise, and always said that there were no hypotheses and no gaps.
  - The graph was too small to read and did not show who called whom. It now has arrows and names that fit.
  - A temporary password gave full access until it was changed; only the screen insisted on changing it.
  - An upload could fail when somebody else was deleting a file at that moment.
  - Uploads of two people taking turns gave one alert for every single file.
- **The same files always give the same result,** word for word. This is now tested too.

**Result:** 714 automated tests and 55 live checks pass.

**Known limits:** all of this was tested with SQLite on this PC. The tests run on PostgreSQL in step 11, before the site goes live. A case analysed before this step shows "Analysis out of date" once, because the analysis has changed; run it again.

### Step 10: Documentation ✅ Done

- **New documents, in plain words:** the [README](README.md), a [user guide](docs/USER_GUIDE.md) for investigators with pictures, [Setup](docs/SETUP.md), [The analysis](docs/ANALYSIS.md) with every rule and its exact limits, and [Safeguards](docs/SAFEGUARDS.md): what protects the data, what does not yet, and what real cases require.
- **The [blueprint](Project_Architecture_Blueprint.md)** describes NEXUS as it is today. The old one still had Supabase in it.
- **The lists of [addresses](docs/API.md) and [tables](docs/DATABASE.md)** are now written by the program itself (`scripts/write_reference.py`).
- **The documents cannot become wrong unnoticed.** `check.bat` compares their links, settings, limits, lists and version with the program.
- **Tidied up.** 21 old reports moved to [docs/history](docs/history/README.md); old passwords removed from all files; three old database files taken out of the repository; parts of the web app that nothing used, with 45 packages; one version number everywhere, 0.10.0.
- **Found while writing it down, and fixed:**
  - **Impossible movements were hardly ever found in long call records.** Only the first ten pairs of records of a phone were compared. Now every record is compared with the next one. For phones, 5 km are allowed for the range of a tower, so that a phone lying between two towers does not seem to jump.
  - The evidence behind a finding showed only internal numbers. It now shows names, links, files and rows.
  - The Overview counted some waiting items twice, so it did not agree with the Review tab.
  - The side panel of the graph used technical words, and did not show what kind of item was selected.

**Result:** 745 automated tests and 55 live checks pass.

**Known limits:** cases analysed before this step show "Analysis out of date" once, because the rules have changed; run it again.

### Step 11: Go live

**Decided on 26 December 2026:** NEXUS is hosted free, on Railway, to show the project with made-up data. That needs no paid domain, no PostgreSQL and no credit card. **Prepared and tested on this PC:** a container with everything in it, within Railway's limits; the first administrator from the settings; exact package versions; [the guide](docs/HOSTING.md). **Still to do:** the Railway account and the upload.

The points below are for real use with real cases, later:

- Choose where to host NEXUS and its web address.
- Use **PostgreSQL** on the live site instead of the SQLite file, so that many people can work at once. The app already supports both; the full check must first pass on PostgreSQL, above all the parts where several people work at once.
- Turn on HTTPS, production settings and automatic daily backups of the database and the evidence files.
- Install Tesseract with its language files on the server.
- The source code moved to a new, clean repository on 26 December 2026. The old database files are in none of its versions. Older versions still show a few passwords for local test databases and invented logins; they open nothing.
- Decide which of the missing protections in [Safeguards](docs/SAFEGUARDS.md#what-is-not-there) are built before going live: above all a second factor, encryption, and a record that shows who opened what and cannot be changed.
- Leave the demo cases out (`DEMO_CASES=false`), and create your real administrator.
- **Decide about the licence of PyMuPDF**, the part that makes the PDFs and reads scanned PDF pages. It is free under the AGPL, which can oblige you to give NEXUS's source code to its users. Otherwise buy its commercial licence, or replace it.
- **Decide about the maps.** The streets come from OpenStreetMap, which sees which area somebody looks at, but never the case, the names or the pins. For real cases, use a map server of your own or show the pins without streets (`MAP_TILE_URL`).
- Check security once more on the live address before any real case goes in.

**You will need:** an account with a hosting provider (this costs money each month) and a domain name.

---

## 4. Choices to confirm

Defaults are used unless you say otherwise. Each only matters when its step begins.

| Question | Default | Needed by |
|---|---|---|
| Where will NEXUS be hosted? Must the data stay in India? | Decided together when we get there | Step 11 |
| Who may add people to a case? | The case lead, supervisors and admins | Step 4 |
| Can team members delete evidence? | Only the person who uploaded it, or the lead | Step 4 |
| What do your call and phone lists look like? | Common telecom formats. **A sample header row from a real file would help**; the data itself is not needed | Step 5 |

---

## 5. Limits to know about

- **Scanned documents** need Tesseract with the right language files. English, Hindi, Marathi and Urdu are installed on this PC. The live server will need them too.
- **SQLite** is for building and testing on this PC. The live site will use PostgreSQL.
- **Map backgrounds** need internet.
- **Real case data** should not go into NEXUS before step 11 is finished.
