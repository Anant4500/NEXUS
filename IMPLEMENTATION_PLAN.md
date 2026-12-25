# NEXUS: Plan to Get the App Working Locally

**Written:** 25 December 2026
**Goal:** NEXUS runs fully on this PC with one command, needs no Supabase or other online account, and its main features work from login to report.
**Based on:** [Project_Architecture_Blueprint.md](Project_Architecture_Blueprint.md) section 18, plus checks run on this PC for this plan.

---

## 1. Why the app does not work today

| # | Problem | How it was confirmed |
|---|---|---|
| 1 | **The Supabase project no longer exists.** Login, the database and file storage all depend on it. | Its web address does not resolve, and the database server reports the project is not found |
| 2 | **The whole Investigations area fails.** `VITE_USE_MOCK_API=false` makes it call endpoints the backend never had. The network analysis screens sit inside it, so they are unreachable too. | `/api/investigations`, `/api/activity` and `/api/notifications` return 404 |
| 3 | **Search always crashes.** It reads three fields that do not exist: `Evidence.is_verified`, `GraphFinding.stale` and `Location.address`. | Reproduced; `api/v1/search.py` lines 168, 249 and 286 |
| 4 | **"Run analysis" fails on every demo case that has data.** | Reproduced (blueprint issue 6) |
| 5 | **There is no Windows start command.** `start.sh` expects a Linux-style Python environment. | Code reading |

**What already works:** the frontend builds, and all required Python and Node packages are installed.

**Data:** nothing can be recovered from Supabase. The local database files contain only synthetic demo data, which the app recreates by itself.

---

## 2. What replaces Supabase

| Supabase provided | Replacement | Why |
|---|---|---|
| PostgreSQL database | **SQLite**, one file at `backend/nexus.db` | Nothing to install or run. PostgreSQL is not installed on this PC. Setting `DATABASE_URL` still allows PostgreSQL later |
| Login | **Built-in email and password login** in the FastAPI backend | Works offline. `bcrypt` and `PyJWT` are already installed |
| File storage | **A local folder**, `backend/storage/` | The code already supports it; it only needs switching on |

**This was tested, not assumed.** SQLite caused real failures in the earlier report. A prototype with two small fixes (consistent UTC dates, and foreign keys switched on) was run against the existing tests:

| Test group | Before | With the fixes |
|---|---|---|
| Documents | 24 of 26 passed | 26 of 26 |
| Case workflow (stage 6) | 2 of 3 | 3 of 3 |
| Entity matching | 6 of 7 | 7 of 7 |
| Full lifecycle (stage 7) | 1 of 3 | 2 of 3; the last failure is the document-access bug fixed in phase 4 |
| Production foundation | Never finished | Finishes, 20 passed. Three failures need the OCR program; the other two are to be checked in phase 6 |

---

## 3. Decisions made in this plan

Change any of these before work starts.

| Topic | Choice |
|---|---|
| First account | The first person to sign up on a new installation becomes **ADMIN** |
| Later sign-ups | Become **INVESTIGATOR**, who see only their own cases and the demo cases |
| Changing roles | A small **Users** page for admins |
| Forgotten password | A command on this PC, because there is no email service |
| Who can reach the app | Only this PC. Today the development server is open to the local network |
| Investigations area | Runs on its built-in sample data with a clear **Sample data** label. Real work happens under **Cases** |
| Old Supabase settings | Copied to `backend/.env.supabase.local`, which Git ignores, then removed from the active settings |
| Existing uncommitted changes | Saved as the first commit on a new branch, `local-first`, so nothing is lost and `main` stays untouched |

---

## 4. The work

### Phase 1: Local database and files

1. Create the `local-first` branch and commit the current state.
2. Add a UTC date type and use it for all 40 date columns. Turn on foreign keys, write-ahead logging and a lock timeout for SQLite.
3. Make `backend/nexus.db` the default database, with a path that does not depend on the folder the app starts from.
4. Add migration `0005`: restore a password hash column on `user`, add a session version, and remove `supabase_id`.
5. Make migration `0004` skip databases without Supabase's special roles, where it would otherwise fail.
6. Switch storage to the local folder and remove the Supabase-specific settings. The general S3 option stays.

*Main files: `core/database.py`, `core/config.py`, `core/storage.py`, `models/models.py`, `alembic/versions/`*

**Done when:** the backend starts with no internet connection and creates and fills its own database.

### Phase 2: Built-in login

1. Add `security/passwords.py` and `security/tokens.py`. Passwords are hashed with bcrypt. Tokens last 12 hours and are signed with a random secret generated on first run and kept out of Git.
2. Add sign up, log in, log out, change password and "is this a new installation?" endpoints.
3. Limit repeated failed logins, and give the same error for a wrong email and a wrong password.
4. Remove automatic account creation and email matching. **This closes blueprint issues 3 and 4.**
5. Use one identity check for both APIs instead of two copies.
6. Add the password reset command.
7. Delete `security/supabase_auth.py`.

**Done when:** an account can be created and used, a wrong password is refused, and logging out ends the session.

### Phase 3: Frontend login and one-command start

1. Replace `src/lib/supabase.js` with a small local session module, and update the three API clients.
2. Rewrite `authService.js`, then update the login and sign-up pages. Show form errors on the page and a first-run message.
3. Remove the `@supabase/supabase-js` package, `test_login.js` and `test_signup.js`.
4. Add **`start.bat`** for Windows. It sets up what is missing, starts both parts and opens the browser. Update `start.sh` to match.
5. Limit the development server to this PC.

**Done when:** double-clicking `start.bat` opens the app and you can sign up and reach the dashboard. **This is the first point at which the app is usable.**

### Phase 4: Access control

1. Add one `require_document_access` check and use it on every document route, including delete. *(Issue 1)*
2. Hide findings that involve cases the viewer cannot open. Apply the same rule to search and the copilot. *(Issue 2)*
3. Make analysts read-only on both APIs. *(Issue 5)*
4. Add the admin Users page and role endpoints. The last admin cannot be removed.

**Done when:** a second investigator gets "not found" on every route for someone else's case, checked by an automated test over all routes.

### Phase 5: Broken features

1. **Case workflow:** allow analysis whenever confirmed data exists, allow new processing after a completed analysis, and handle "everything rejected". Give demo cases the correct starting state. *(Issue 6)*
2. **Search:** use fields that exist, and add tests, since there are none today.
3. **Investigations area:** turn on sample data, add the label, and confirm that every network analysis screen opens.
4. **Built version:** serve `/cna-api` from the backend, and allow map tiles in the security header. *(Issues 7 and 8)*
5. **Demo data:** add a setting to turn it off. *(Issue 10)*

**Done when:** every menu item opens without an error, in both development and built mode.

### Phase 6: Tests and full check

1. Move the test accounts to the new login, and make tests always use a temporary database, never the real one.
2. Repair the 14 tests that are themselves broken, and the ones that only pass in a certain order.
3. Run the full suite and the frontend checks.
4. Walk through the app in a real browser using the checklist below.

### Phase 7: Clean up the documentation

1. Rewrite the README setup section, both `.env.example` files, and the database and API docs. Remove the old shared demo passwords.
2. Stop tracking the three `.db` files in Git. They stay on disk.
3. Update the blueprint and remove the issues that are fixed.

---

## 5. Final checklist

All of these are done in a browser on this PC, with no internet except for map backgrounds.

- [ ] `start.bat` starts the app from a clean state
- [ ] Sign up, log out, log in; a wrong password is refused
- [ ] Create a case and upload a PDF, a text file and a CSV
- [ ] Processing finishes and candidates appear for review
- [ ] Accept and reject candidates; accepted ones appear in the graph
- [ ] Run analysis; findings, contradictions, gaps and hypotheses open
- [ ] Timeline, map, copilot, snapshots and reports open
- [ ] Search finds a person, a case and a document
- [ ] All network analysis screens open
- [ ] A second investigator cannot see the first one's case or documents
- [ ] Restart the app; all data is still there
- [ ] No `supabase` reference remains in the running code

---

## 6. Limits to know about

- **Scanned documents need one more program.** Reading text from images needs Tesseract, which is not installed. PDFs with real text, text files and CSVs work without it. It can be installed later with:

  ```powershell
  winget install UB-Mannheim.TesseractOCR
  ```

- **SQLite suits one PC.** For several users on a network, move to PostgreSQL by changing `DATABASE_URL`.
- **Map backgrounds need internet.** They come from OpenStreetMap.
- **The Investigations area remains sample data.** Connecting it to real cases would be a separate project. The Cases area already covers the same work with real data.
- **Not included:** the performance work and duplicate engines in blueprint issues 11 to 13. They do not stop the app working.

---

## 7. Order and effort

Phases run in order. Phases 1 to 3 make the app usable, 4 and 5 make it correct, and 6 and 7 prove and document it.

With Claude doing the work, expect roughly an hour in total, including tests. Each phase ends with its own check and commit, so the work can stop safely after any phase.
