# NEXUS: Implementation Plan

**Updated:** 25 December 2026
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
| Sign in and open the app | **Broken.** The Supabase project no longer exists | Steps 2 and 3 |
| Several investigators on one case | **Missing.** An investigator sees only cases they created | Step 4 |
| Upload evidence | Works for PDF, text, CSV and images. Excel is refused | Step 5 |
| Read call and phone lists | **Mostly fails** (see below) | Step 5 |
| Review what was found | Works, but large call lists create far too many items | Step 5 |
| Graph | Works from accepted data | Step 5 improves its input |
| Run analysis | **Fails** on cases that are not in exactly the expected state | Step 6 |
| Search | **Crashes every time** | Step 6 |
| Investigation report | On screen only. There is no file to download or print | Step 7 |

### How call and phone lists are read today

Tested by running sample files through the current reader:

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
### Step 3: Login and one-click start

- Email and password accounts: sign up, log in, log out, change password.
- The first account on a new installation becomes the admin.
- Remove Supabase from the login pages and the code.
- Add `start.bat`, which starts everything and opens the browser.

**You will see:** double-click `start.bat`, create your account, and use the app.

### Step 4: Case teams

- Each case has a **lead** and **team members**. The lead adds or removes investigators from a Team tab.
- Everyone on the team can upload, review, analyse and report. Only the lead, a supervisor or an admin can change the team or close the case.
- The case shows who uploaded each file and who accepted or rejected each item.
- If two people review the same item at once, the second is told it is already decided.
- People outside the team cannot see the case, its files, its search results or its links. This includes fixing the security bugs from the blueprint report.
- Admins get a Users page for roles.

**You will see:** two accounts working on one case, and a third account that cannot see it.

### Step 5: Evidence files

- **Call lists:** recognise common headers (A Party, Calling Number, Caller and others), all Indian mobile numbers, and formats with `+91` or spaces.
- **Phone lists:** connect each number to its owner's name.
- **Bank transactions and tower data:** link accounts, and link phones to places and times.
- **Excel files** (`.xlsx`) as well as CSV.
- **Group repeated calls:** one link per pair of phones with the number of calls, first and last call, and total duration, instead of one item per row. Every original row stays available as evidence.
- Add calls to the case timeline.
- If a file's columns are not recognised, show them and let the user choose what each one means.
- Raise the limit of 2,000 rows per file, which is too small for call records.

**You will see:** all eight sample files above read correctly.

### Step 6: Case workflow and search

- Run analysis whenever the case has accepted data, including on the demo cases.
- Allow new uploads and processing after an analysis, and handle a case where everything was rejected.
- Repair search across people, phones, documents and cases.

**You will see:** upload, review, graph and analysis working from start to finish without errors.

### Step 7: Investigation report

- Download a **PDF report** for a case: summary, team, evidence list, key people and phones, graph picture, call analysis, timeline, contradictions, gaps, and the source of every finding.
- Record who generated each report and when.

**You will see:** a finished PDF for a case.

### Step 8: Remaining screens

- Make the separate Investigations area and network analysis screens open again, clearly labelled **Sample data**.
- Check every menu item in both development and built mode.

### Step 9: Full test

- Move the automated tests to the new login and a temporary database, and repair the tests that are themselves broken.
- Run everything, then walk through the whole workflow in a real browser with two investigators.

### Step 10: Documentation

- Rewrite the README and setup files, remove old demo passwords, and update the blueprint report.

---

## 4. Choices to confirm

Defaults are used unless you say otherwise. Each only matters when its step begins.

| Question | Default | Needed by |
|---|---|---|
| Will investigators use **different computers**? | The app runs on this PC only. An optional setting shares it on the local network | Step 3 |
| Who may add people to a case? | The case lead, supervisors and admins | Step 4 |
| Can team members delete evidence? | Only the person who uploaded it, or the lead | Step 4 |
| What do your call and phone lists look like? | Common telecom formats. **A sample header row from a real file would help**; the data itself is not needed | Step 5 |

---

## 5. Limits to know about

- **Scanned documents** need a free program, Tesseract, which is not installed. PDFs with real text and all spreadsheet files work without it.
- **SQLite** suits one PC or a small team on one network. A large team should move to PostgreSQL.
- **Map backgrounds** need internet. Everything else works offline.
