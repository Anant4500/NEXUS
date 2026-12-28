# NEXUS
 
A shared workspace for criminal investigations. Several investigators open one case, upload their evidence files, and see how the people, phones, accounts, vehicles and places in them are connected.
 
Started as a college team project. I've developed it on my own since December 2026.
 
![The home page of NEXUS](docs/images/home.jpg)
 
![A case in NEXUS](docs/images/overview.jpg)
 
> **All people, numbers and cases in this project are invented,** and it should stay that way for now. NEXUS runs on your own computer today. Do not put real case data into it before it has gone live properly (step 11 of the [plan](IMPLEMENTATION_PLAN.md), and [Safeguards](docs/SAFEGUARDS.md)).
 
## Quick start
 
You need [Git](https://git-scm.com/downloads), [Python](https://www.python.org/downloads/) 3.10 or newer and [Node.js](https://nodejs.org/) 18 or newer. Nothing else has to be installed or signed up for.
 
**Windows**
 
```bat
git clone https://github.com/Anant4500/NEXUS.git
cd NEXUS
start.bat
```
 
**Linux, macOS**
 
```bash
git clone https://github.com/Anant4500/NEXUS.git
cd NEXUS
./start.sh
```
 
The first start installs what is missing and takes a few minutes. Then the browser opens the home page at **http://localhost:5173**; choose *Sign in* there. Keep the black window open while you use NEXUS, and close it to stop.
 
**Signing in.** The first start creates three demo users with random passwords. They are written to `backend/local_data/demo-logins.txt` on your computer and are not part of this project's files. More on accounts: [Setup](docs/SETUP.md#accounts).
 
Eight demonstration cases are there to try things out. The **Demo** button at the top leads through one of them.
 
## What it does
 
1. **Work as a team.** Whoever opens a case adds the colleagues who work on it. Nobody else can see the case, or even that it exists, except supervisors and administrators, who see all cases.
2. **Upload evidence.** Call records, phone lists, bank statements and tower data as CSV or Excel; FIRs, statements and reports as PDF or text; scans and photos. English, Hindi, Marathi and Urdu.
3. **Review what was found.** NEXUS suggests people, numbers, places and links, each with the place in the file it comes from. **Only what an investigator accepts becomes part of the case.**
4. **See the connections.** A graph, a map and a timeline of the case.
5. **Run the analysis.** Key people, hidden connections, suspicious patterns such as money circles and throwaway phones, contradictions, gaps, and competing explanations. Fixed rules, no guessing: each result shows its rule and its evidence.
6. **Make the report.** A numbered PDF with the source of every statement and a fingerprint that shows later changes. [Look at one](docs/demo/sample_report.pdf).
 
There is also a search over everything, including the text of the files, a Copilot that answers questions about a case, and a bell that tells you what your colleagues did.
 
NEXUS gives leads to check. It never proves anything, and never says that somebody is guilty.
 
## Read more
 
| Document | For |
|---|---|
| [User guide](docs/USER_GUIDE.md) | Investigators: how to work with NEXUS, with pictures |
| [Setup](docs/SETUP.md) | Whoever runs NEXUS: installation, accounts, settings, backups, problems |
| [Hosting](docs/HOSTING.md) | Putting NEXUS on the internet, free, to show it |
| [The analysis](docs/ANALYSIS.md) | Everybody who relies on a result: each rule and its exact limits |
| [Safeguards](docs/SAFEGUARDS.md) | What protects the data, what does not yet, and what real use requires |
| [Architecture](Project_Architecture_Blueprint.md) | Developers: how it is built, and why |
| [Addresses of the backend](docs/API.md), [Database](docs/DATABASE.md) | Developers: complete lists, written by the program itself |
| [Plan](IMPLEMENTATION_PLAN.md) | What was built in which step, and what comes next |
| [Earlier reports](docs/history/README.md) | How NEXUS looked before. No longer true, kept for the record |
 
## Check that everything works
 
Double-click `check.bat`, or run `python scripts/check.py`. In two or three minutes it builds the web app, draws every page, runs all automated tests, and works through a whole case on a freshly installed NEXUS. It uses temporary data only and never touches your cases. The tests need two more packages once:
 
```
python -m pip install -r backend/requirements-dev.txt
```
 
## What is where
 
```
start.bat, start.sh     starts NEXUS on this computer
check.bat               checks everything
Dockerfile              everything in one container, for hosting
src/                    the web app (React)
backend/app/            the server (Python, FastAPI)
  api/v1/                 the addresses the web app calls
  services/               reading files, review, analysis, reports, Copilot
  models/                 the database tables
backend/alembic/        the changes to the database, applied at every start
backend/tests/          the automated tests
backend/local_data/     your data: database, files, demo logins. Never shared
data/                   makes the invented data of the demonstration cases
docs/                   the documents, and example files to try (docs/demo)
scripts/                start, check, and the lists in docs/
```
 
Everything you put into NEXUS is in `backend/local_data`. Copy that folder and you have a backup.
 
