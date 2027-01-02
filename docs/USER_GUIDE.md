# User guide

For investigators. It follows a case from the first file to the report.

1. [Signing in](#1-signing-in)
2. [Opening a case and adding the team](#2-opening-a-case-and-adding-the-team)
3. [Uploading evidence](#3-uploading-evidence)
4. [Reviewing what was found](#4-reviewing-what-was-found)
5. [Running the analysis](#5-running-the-analysis)
6. [Graph, map and timeline](#6-graph-map-and-timeline)
7. [Making the report](#7-making-the-report)
8. [Search, Copilot and alerts](#8-search-copilot-and-alerts)
9. [Who may do what](#9-who-may-do-what)
10. [When something does not work](#10-when-something-does-not-work)

All names, numbers and cases in the pictures are invented.

---

## 1. Signing in

Choose *Sign in* on the home page, and enter your e-mail address and password.

- **No account yet?** Choose *Request access* on the sign-in page. An administrator has to approve it first. An administrator can also create the account for you.
- **You got a temporary password?** NEXUS asks you to choose your own the first time. It needs at least 10 characters.
- **Forgotten it?** Ask an administrator for a new temporary password. Nobody can look up the old one.
- After 5 wrong attempts you have to wait, for up to 15 minutes. After 12 hours you are asked to sign in again.

## 2. Opening a case and adding the team

Choose **New case** on the left and give it a title. A case number is made for you unless you type one. Whoever opens the case is its **lead**.

Then open the **Team** tab and add your colleagues.

![The team of a case, and the alerts](images/team.jpg)

- Only the people on this list, supervisors and administrators can see the case. For everybody else it does not exist, not even in the search.
- A lead can add and remove people and make somebody else a lead. Every case keeps at least one.
- *Recent activity* shows who did what.

Everybody on the team can upload, review and analyse at the same time. What a colleague does shows on your screen within a quarter of a minute.

## 3. Uploading evidence

Open the **Documents** tab and choose **Upload document**. You can pick several files at once.

![The files of a case](images/documents.jpg)

| What you have | File types |
|---|---|
| Call records (CDR), phone lists, bank statements and transfers, tower data | CSV, Excel (`.xlsx`) |
| FIRs, statements, reports, notes | PDF, text (`.txt`) |
| Scans and photos of documents | PNG, JPG, TIFF, and scanned PDFs |

A file can have up to 25 MB and 100,000 rows, and a PDF up to 300 scanned pages. Old Excel files (`.xls`) have to be saved as `.xlsx` first. The same file is stored only once per case, whoever uploads it.

**Lists.** Column names differ from company to company, and NEXUS knows the usual ones. Numbers can be written in any way: `9822044117`, `+91 98220 44117` and `098220-44117` are the same phone. If NEXUS cannot tell what the columns mean, the file shows **Columns not recognised**. Open it, choose a meaning for each column you need, and press **Read the file again**. You can also correct columns that were read wrongly, as long as nothing from the file has been accepted or rejected.

**Scans.** English, Hindi, Marathi and Urdu, if the reading program is installed for them. The original picture is shown next to the text that was read. Compare them: poor scans are read with mistakes.

**Deleting.** You can delete files you uploaded, and a lead can delete any file of the case. What still waits for review from that file goes with it. What was already accepted **stays in the case**, but its source can no longer be opened. Deleting cannot be undone.

## 4. Reviewing what was found

This is the most important step. **Nothing NEXUS finds is part of the case until one of you accepts it.** The **Review** tab lists everything that waits, from all files.

![The review list](images/review.jpg)

Each row shows what was found, in which file, and the words around it. For calls and payments you can also open the original rows of the list.

| Button | What it does |
|---|---|
| **Confirm** | It becomes part of the case |
| **Reject** | It does not. It is remembered, so that everybody can see the decision |
| **Defer** | Decide later |
| **Accept all** | Accepts the whole section at once. Good for call lists, where hundreds of calls between two phones are one row |

- **Potential duplicate entities.** "R. Kumar" and "Rajesh Kumar" may be the same person. NEXUS shows why it thinks so. *Accept match* joins the two, *Not a match* keeps them apart. NEXUS never joins people by itself.
- **Relationships** can be accepted only when both ends are accepted.
- If a colleague has just decided the same item, NEXUS tells you and changes nothing.

> Accept a name only when the file really says it. Everything afterwards (graph, patterns, report) is built on what you accept.

## 5. Running the analysis

Press **Run analysis** on the Overview, Review, Intelligence or Reports tab. You can do this at any time. It uses what has been accepted so far, and tells you when newer data makes it out of date.

The **Intelligence** tab has everything it found, the most important first.

![Suspicious patterns with the evidence behind them](images/patterns.jpg)

Open a row to see the numbers, **the rule** that was applied, what you should **rule out** first, and the evidence behind it with file and row.

| Tab | What you find there |
|---|---|
| **Intelligence** | Suspicious patterns, key people, hidden connections, what stands out in time and place |
| **Contradictions** | Records that cannot both be right, for example one person in two places at the same time |
| **Hypotheses** | Competing explanations with what supports each. You can write down your own |
| **Gaps** | What the evidence does not cover |
| **Impact** | How much of the case rests on one piece of evidence, and what would remain without it |

Mark a result with **Review** when you have looked into it, or **Dismiss** it when it is harmless. Dismissed results stay in the record. Your mark is kept when the analysis runs again and finds the same. When a result has changed, for example because more payments belong to it, it is open again.

The exact rules and limits are in [The analysis](ANALYSIS.md).

> A pattern is a reason to look, never a proof. Many have an innocent explanation: a new phone looks like a throwaway phone, and a family has the same home.

## 6. Graph, map and timeline

**Graph.** Every accepted person, phone, account, vehicle and place, and how they are connected. Thicker lines stand for more calls, payments or records.

![The graph of a case](images/graph.jpg)

Click an item to see its links, or a line to see the calls and files behind it. *Neighbours* and *2 steps* show only the surroundings of an item, and the *Path Explorer* further down shows how two people are connected through others. You can move the boxes.

**Map.** Towers and other places with known coordinates. A place without coordinates is in the list but has no pin.

![The map of a case](images/map.jpg)

**Timeline.** All dated events, oldest first. Search it for a number, a name or a place.

![The timeline of a case](images/timeline.jpg)

Times are shown as they are written in the files.

## 7. Making the report

Open the **Reports** tab and press **Make a report**. If the analysis is out of date it runs first. After a few seconds you can download a PDF.

![The reports of a case](images/reports.jpg)

It has the files, people, phones, a picture of the connections, calls, money, patterns, contradictions, a timeline and the open questions. Each statement names its source.

| | |
|---|---|
| ![First page of a report](images/report-page-1.jpg) | ![Calls in a report](images/report-page-6.jpg) |

- Every report has a number and is **kept unchanged**. For newer data, make a new one.
- The **fingerprint** below it tells you whether a copy was changed. On Windows, `certutil -hashfile report.pdf SHA256` shows the fingerprint of a file. It must be the same.

**Snapshots** are something else: a saved state of the case inside NEXUS. Compare two of them to see what was added in between.

## 8. Search, Copilot and alerts

**Search** (`Ctrl` + `K`) goes through all cases you may see: people, numbers, files and the text inside them, findings, and items nobody has reviewed yet. You can write a number or name in any way; `राजेश` also finds Rajesh.

**Copilot** answers questions about one case, in English, Hindi, Marathi or Urdu.

![A question to the Copilot](images/copilot.jpg)

Try "How is … connected to …?", "What happened to …?", "What contradictions are there?" or "Summarize the case". It uses accepted records only and lists them below the answer. The first line says how it understood your question. If that is wrong, ask it in other words. When it cannot answer, it says so.

**Alerts.** The bell shows when files are ready to review, when a colleague ran the analysis or made a report, and when you were added to a case. Choose what you want to hear about under *Settings*.

## 9. Who may do what

An administrator gives each account a role.

| | Analyst | Investigator | Supervisor | Administrator |
|---|:---:|:---:|:---:|:---:|
| See the cases they are on, search, download files and reports | ✓ | ✓ | ✓ | ✓ |
| Open cases, upload, review, analyse, make reports, ask the Copilot | | ✓ | ✓ | ✓ |
| Manage a team | | as lead | ✓ | ✓ |
| See **every** case | | | ✓ | ✓ |
| See the list of users | | | ✓ | ✓ |
| Approve accounts, change roles, switch accounts off | | | | ✓ |

NEXUS records who uploaded, deleted, accepted, rejected and analysed what, and who made or downloaded a report. The record is on the Reports tab of the case.

## 10. When something does not work

| What you see | What to do |
|---|---|
| A file shows **FAILED** | Open it, the reason is at the top. Then *Retry*, or save the file in another format |
| **Columns not recognised** | Open the file and choose what the columns mean ([above](#3-uploading-evidence)) |
| *… is a scan and OCR is unavailable on this server* | Ask whoever runs NEXUS to install the reading program ([Setup](SETUP.md#scans-and-photos)) |
| The numbers in an Excel list end in `E+09` | Excel shortened them and the digits are lost. Format the column as text, enter the numbers again, and save |
| *Analysis out of date* | New data was accepted. Run the analysis again |
| A person is missing in the graph | Look in the Review tab, they probably wait there. Items without any link are at the bottom of the graph |
| *Case not available*, but a colleague sees it | You are not on its team. Ask its lead |
| *No connection to NEXUS* | The program is not running, or your network is down |
