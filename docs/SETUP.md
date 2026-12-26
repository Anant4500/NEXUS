# Setup

For whoever installs and looks after NEXUS.

1. [Installing](#installing)
2. [Accounts](#accounts)
3. [Scans and photos](#scans-and-photos)
4. [Your data and backups](#your-data-and-backups)
5. [Settings](#settings)
6. [PostgreSQL instead of SQLite](#postgresql-instead-of-sqlite)
7. [Updating](#updating)
8. [Checking](#checking)
9. [Going live](#going-live)
10. [When something does not work](#when-something-does-not-work)

---

## Installing

| Needed | Where from | |
|---|---|---|
| Python 3.10 or newer | [python.org](https://www.python.org/downloads/) | On Windows, tick *Add python.exe to PATH* |
| Node.js 18 or newer | [nodejs.org](https://nodejs.org/) | |
| Tesseract | [below](#scans-and-photos) | Only for scans and photos |

Then double-click `start.bat` (Linux and macOS: `./start.sh`). The first start installs the packages, sets up the database, adds the demonstration cases and creates the demo logins. After that NEXUS runs at **http://localhost:5173**.

Only this computer can open it. That is on purpose: until it has gone live properly, NEXUS should not be reachable from the network.

If you want to keep the Python packages apart from others on the computer, create a folder `.venv` first with `python -m venv .venv`. `start.bat` and `check.bat` use it when it is there.

## Accounts

There is no ready-made password anywhere in this project. Accounts are made like this; run the commands in the folder `backend`.

**The first administrator:**

```
python -m app.manage create-admin --email you@agency.gov.in --name "Your Name"
```

It asks for a password. This is done on the computer and not on the website, so that nobody can take the role by being the first visitor.

**Everybody else** is added by an administrator on the *Users* page, with a role and a temporary password, or asks for an account on the sign-in page and is approved there. What each role may do is in the [user guide](USER_GUIDE.md#9-who-may-do-what).

**Lost password.** An administrator gives a temporary one on the *Users* page. If the only administrator lost theirs:

```
python -m app.manage reset-password --email you@agency.gov.in
```

**Demo users.** `start.bat` creates three on the first start and writes their logins to `backend/local_data/demo-logins.txt`. This command gives them new passwords:

```
python -m app.manage demo-users
```

It refuses to work with `APP_ENV=production`.

## Scans and photos

Scanned pages are read with **Tesseract**, a free program that runs on this computer. Nothing is sent anywhere.

1. Install it. Windows: [the installer by UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki). Debian and Ubuntu: `apt install tesseract-ocr`.
2. Add the languages. English is included. For Hindi, Marathi and Urdu put `hin.traineddata`, `mar.traineddata` and `urd.traineddata` from [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) into the folder `tessdata` of Tesseract, on Windows usually `C:\Program Files\Tesseract-OCR\tessdata`. Debian and Ubuntu: `apt install tesseract-ocr-hin tesseract-ocr-mar tesseract-ocr-urd`.
3. Restart NEXUS. It finds Tesseract by itself. If it is in an unusual folder, set `TESSERACT_CMD`.

Without Tesseract everything else works, and a scan fails with a message that says why.

## Your data and backups

Everything is in **one folder**, `backend/local_data`:

| | |
|---|---|
| `nexus.db` | The database. `nexus.db-wal` and `nexus.db-shm` belong to it while NEXUS runs |
| `files/` | The uploaded files and the finished reports |
| `demo-logins.txt` | The logins of the demo users |

**Backup:** stop NEXUS and copy the whole folder. **Restore:** stop NEXUS, put the folder back, and start. Copying only `nexus.db` while NEXUS runs can miss the latest changes.

Treat a backup like the case files themselves: whoever has it can read everything in it. The folder is never part of the source code (`.gitignore`).

To start from nothing, stop NEXUS and move the folder away.

## Settings

NEXUS works without any settings. To change one, copy `backend/.env.example` to `backend/.env`, edit the line, and restart. The example explains each setting. The file `.env` may contain passwords and is never part of the source code.

| Setting | Without it | What for |
|---|---|---|
| `DATA_DIR` | `backend/local_data` | Where the data is |
| `DATABASE_URL` | SQLite in `DATA_DIR` | [PostgreSQL](#postgresql-instead-of-sqlite) |
| `SESSION_HOURS` | `12` | After how many hours people sign in again |
| `ALLOW_SIGNUP` | `true` | `false`: only administrators create accounts |
| `FIRST_ADMIN_EMAIL`, `FIRST_ADMIN_PASSWORD` | none | Creates the first administrator of a [hosted site](HOSTING.md) |
| `DEMO_CASES` | `true` | `false`: a new installation starts without the demonstration cases |
| `MAX_UPLOAD_MB` | `25` | Largest file |
| `EXTRACTION_MAX_ROWS` | `100000` | Most rows read from one list |
| `EXTRACTION_MAX_CHARS` | `200000` | Most characters read from one text |
| `OCR_ENABLED`, `OCR_DPI`, `TESSERACT_CMD` | on, `200`, found by itself | Reading scans |
| `STORAGE_BACKEND`, `STORAGE_ROOT`, `S3_…` | a folder | Keeping the files in an S3-compatible store. Use a private one |
| `WORKER_ENABLED`, `WORKER_…` | on | Reading files in the background |
| `MAP_TILE_URL`, `MAP_ATTRIBUTION` | OpenStreetMap | The streets behind the pins, see below |
| `CORS_ORIGINS`, `SECURITY_CSP` | strict when live | Which other websites may use NEXUS. Normally none |
| `LOG_FORMAT` | `text` | `json` for log collectors |
| `APP_ENV` | `development` | `production` on the live site |
| `LLM_…`, `GEMINI_…` | off | Use an outside AI model, see below |

**The map.** The server that sends the street map sees which area somebody looks at, though never the case, the names or the pins. For real cases use a map server of your own, or leave `MAP_TILE_URL` empty: then there are pins without streets.

**Outside AI models are off, and NEXUS does not need them.** If `LLM_PROVIDER` is set, the **text of uploaded files** is sent to that provider. If `GEMINI_API_KEY` is set, questions to the Copilot and the records that answer them are sent to Google. Do not switch either on for real cases without legal approval.

## PostgreSQL instead of SQLite

SQLite is one file, needs nothing, and is right for one computer. For a live site with several teams use PostgreSQL. Create an empty database and set:

```
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/nexus
```

The tables are created at the next start. Data from an existing SQLite file is not moved over. All tests so far ran on SQLite; the run on PostgreSQL is part of step 11.

## Updating

1. Make a [backup](#your-data-and-backups).
2. Get the new version and run `python -m pip install -r backend/requirements.txt` and `npm install`.
3. Start NEXUS. It brings the database up to date by itself.
4. Run `check.bat`.

If the rules of the analysis changed, cases show *Analysis out of date*. Run it again.

## Checking

`check.bat` or `python scripts/check.py` checks everything in two or three minutes, on temporary data. On a slow computer add `--one-by-one`. The tests need `python -m pip install -r backend/requirements-dev.txt` once.

| Alone | |
|---|---|
| `npm run build` | Builds the web app into `dist/` |
| `npm run check:pages` | Draws every page once |
| `python -m pytest tests` in `backend` | The automated tests |
| `python scripts/live_check.py` | A whole case on a fresh installation, with the settings of a live site |
| `python scripts/write_reference.py` | Writes the lists of [addresses](API.md) and [tables](DATABASE.md) again after a change |

Is a running NEXUS healthy? `http://127.0.0.1:8001/api/v1/health` shows the state of the database, the file storage and the background reader.

## Going live

**For showing the project, free:** [Hosting](HOSTING.md) explains it step by step. The `Dockerfile` puts everything into one container, with exactly the versions in `backend/constraints.txt`.

What to know:

- `npm run build` once, then only the backend runs. It also delivers the web app, so there is **one address** and no second server.
- `APP_ENV=production` switches on: cookies only over HTTPS, no access from other websites, no description pages for developers, no demo logins.
- NEXUS listens only on its own computer, unless `HOST=0.0.0.0` is set, as in the container. Something in front of it has to take care of HTTPS: the host, or a web server such as Caddy or nginx.
- Reading files can run in a process of its own: `WORKER_ENABLED=false` for the website, and `python -m app.workers.document_worker` next to it.
- **Licence of PyMuPDF.** NEXUS uses it to make the PDF reports and to read scanned PDFs. It is free under the AGPL, which asks you to offer the source code to the people who use the website. Whoever does not want that needs a commercial licence from Artifex. For showing the project, its public source code on GitHub serves that purpose. Before any other use, have it checked.
- Before real case data is entered, everything in [Safeguards](SAFEGUARDS.md#before-real-cases) has to be settled.

## When something does not work

| What you see | What to do |
|---|---|
| *Python is not installed*, although it is | Install it again and tick *Add python.exe to PATH*, then open a new window |
| *The backend stopped while starting* | The reason is above it in the window. Often an older NEXUS is still running: close its window |
| Port 8001 or 5173 is in use | Another program uses it. NEXUS needs both |
| *The web app has not been built yet* on port 8001 | Normal while developing: use port 5173, or run `npm run build` |
| A scan fails with *OCR is unavailable* | [Install Tesseract](#scans-and-photos) and restart |
| Hindi, Marathi or Urdu is read as nonsense | The language file is missing in `tessdata` |
| Nobody can sign in as administrator | `python -m app.manage reset-password …` |
| *Too many failed attempts* | Wait up to 15 minutes. A new password from an administrator, or a restart, ends it at once |
| A file stays at *Processing* | After 15 minutes it is given up and can be tried again |
