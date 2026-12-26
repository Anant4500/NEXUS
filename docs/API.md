<!-- Written by scripts/write_reference.py. Do not edit by hand. -->

# The addresses of the backend

All 108 addresses start with `/api/v1`. The web app uses nothing else, so everything it can do can also be done by a program.

**Who may.** *Investigator* means investigators, supervisors and administrators, and so on upwards. On top of the role, every address with a `{case_id}` or `{document_id}` answers only to the team of that case, and to supervisors and administrators. Everybody else gets `404`, as if the case did not exist.

**Signing in.** `POST /auth/login` with `email` and `password` sets the cookie `nexus_session`. A program can send the same value as `Authorization: Bearer ...`.

**Errors** always look like this. `code` stays the same between versions; `message` can be shown to people.

```json
{"error": {"code": "CASE_NOT_FOUND", "message": "Case 7 does not exist.", "details": {}}}
```

**Every field** of every request and answer is described at `/docs` on a running development server. The live site does not show that page.

## Is the server up?

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/health` | Is everything running: database, file storage, file reader | everybody |
| `GET` | `/readyz` | Ready to answer (for a load balancer) | everybody |

## Signing in

| | Address | What it does | Who may |
|---|---|---|---|
| `POST` | `/auth/login` | Sign in | everybody |
| `POST` | `/auth/logout` | Sign out | everybody |
| `GET` | `/auth/me` | The signed-in user | signed in |
| `POST` | `/auth/password` | Change your own password | signed in |
| `GET` | `/auth/options` | What the sign-in page offers | everybody |
| `POST` | `/auth/signup` | Ask for an account | everybody |

## User accounts

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/users` | List users | supervisor |
| `POST` | `/users` | Create an account | administrator |
| `GET` | `/users/{user_id}` | One user | supervisor |
| `PATCH` | `/users/{user_id}` | Approve, change role or switch off | administrator |
| `DELETE` | `/users/{user_id}` | Turn down a waiting request | administrator |
| `POST` | `/users/{user_id}/reset-password` | Issue a temporary password | administrator |

## Cases and what is in them

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/cases` | List cases | signed in |
| `POST` | `/cases` | Open a new case | investigator |
| `GET` | `/cases/{case_id}` | One case, with its numbers and latest events | signed in |
| `GET` | `/cases/{case_id}/documents` | The files of a case | signed in |
| `GET` | `/cases/{case_id}/entities` | The accepted people, numbers, places and so on | signed in |
| `GET` | `/cases/{case_id}/entities/{entity_id}` | One of them, with everything the case knows about it | signed in |
| `POST` | `/cases/{case_id}/snapshots` | Save the case as it is now as a new version | investigator |
| `GET` | `/cases/{case_id}/snapshots` | The saved versions | signed in |
| `GET` | `/cases/{case_id}/snapshots/compare` | What changed between two versions | signed in |
| `GET` | `/cases/{case_id}/snapshots/{snapshot_id}` | One saved version | signed in |
| `GET` | `/cases/{case_id}/relationships` | The accepted links | signed in |
| `GET` | `/cases/{case_id}/evidence` | The evidence behind items and links | signed in |
| `GET` | `/cases/{case_id}/timeline` | Everything with a date, oldest first | signed in |
| `GET` | `/cases/{case_id}/locations` | The places, with coordinates where known | signed in |
| `GET` | `/cases/{case_id}/hypotheses` | Hypotheses written down for a demonstration case | signed in |
| `GET` | `/cases/{case_id}/contradictions` | Contradictions written down for a demonstration case | signed in |
| `GET` | `/cases/{case_id}/gaps` | Gaps written down for a demonstration case | signed in |

## The team of a case

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/cases/{case_id}/team` | Who is on the case | signed in |
| `POST` | `/cases/{case_id}/team` | Add someone | investigator |
| `GET` | `/cases/{case_id}/team/people` | People who could be added | investigator |
| `PATCH` | `/cases/{case_id}/team/{user_id}` | Make lead or member | investigator |
| `DELETE` | `/cases/{case_id}/team/{user_id}` | Remove someone, or leave | signed in |

## Evidence files and their review

| | Address | What it does | Who may |
|---|---|---|---|
| `POST` | `/cases/{case_id}/documents` | Upload a file | investigator |
| `GET` | `/documents/{document_id}` | One file, and how its reading went | signed in |
| `GET` | `/cases/{case_id}/documents/{document_id}/download` | The original file | signed in |
| `DELETE` | `/cases/{case_id}/documents/{document_id}` | Delete a file (its uploader, or the lead) | investigator |
| `GET` | `/documents/{document_id}/status` | How far the reading is | signed in |
| `POST` | `/documents/{document_id}/process` | Read the file, or try again | investigator |
| `GET` | `/documents/{document_id}/extraction` | What was found in the file | signed in |
| `GET` | `/documents/{document_id}/table` | How a CSV or Excel file was read, with its first rows | signed in |
| `PUT` | `/documents/{document_id}/columns` | Say what the columns mean and read the file again | investigator |
| `GET` | `/documents/{document_id}/extraction/relationships/{rel_id}/rows` | The original rows of the file behind a grouped link | signed in |
| `POST` | `/documents/{document_id}/extraction/candidates/{candidate_id}/accept` | Accept a found item | investigator |
| `POST` | `/documents/{document_id}/extraction/candidates/{candidate_id}/reject` | Reject a found item | investigator |
| `POST` | `/documents/{document_id}/extraction/candidates/{candidate_id}/defer` | Decide later | investigator |
| `POST` | `/documents/{document_id}/extraction/relationships/{rel_id}/accept` | Accept a found link (both ends must be accepted) | investigator |
| `POST` | `/documents/{document_id}/extraction/relationships/{rel_id}/reject` | Reject a found link | investigator |
| `POST` | `/documents/{document_id}/extraction/matches/{match_id}/accept` | Yes, this is the same person or number | investigator |
| `POST` | `/documents/{document_id}/extraction/matches/{match_id}/reject` | No, this is somebody or something else | investigator |

## Working on a case

| | Address | What it does | Who may |
|---|---|---|---|
| `POST` | `/cases/{case_id}/process` | Read all waiting files, and retry the failed ones | investigator |
| `POST` | `/cases/{case_id}/analysis/run` | Run the whole analysis | investigator |
| `POST` | `/cases/{case_id}/analysis/recalculate` | Run it again, only when it is out of date | investigator |
| `GET` | `/cases/{case_id}/lifecycle` | Where the case stands | signed in |
| `POST` | `/cases/{case_id}/close` | Close the case for good (its lead or a supervisor) | investigator |
| `POST` | `/cases/{case_id}/review/bulk` | Accept or reject several items at once | investigator |
| `GET` | `/cases/{case_id}/analysis/status` | Is the analysis up to date, and what is still waiting? | signed in |
| `GET` | `/cases/{case_id}/processing/status` | How far the reading of the files is | signed in |
| `GET` | `/cases/{case_id}/summary` | The numbers of a case | signed in |
| `POST` | `/cases/{case_id}/graph/build` | Build the graph again | investigator |
| `GET` | `/cases/{case_id}/graph` | The graph, with the source of every link | signed in |
| `GET` | `/cases/{case_id}/audit` | Who did what in this case | signed in |
| `GET` | `/cases/{case_id}/review/queue` | Everything that waits for a decision | signed in |

## The network

| | Address | What it does | Who may |
|---|---|---|---|
| `POST` | `/cases/{case_id}/graph/analyze` | Analyse the network | investigator |
| `GET` | `/cases/{case_id}/graph/findings` | What the network analysis found | signed in |
| `POST` | `/cases/{case_id}/graph/findings/{finding_id}/review` | Mark a finding as reviewed | investigator |
| `POST` | `/cases/{case_id}/graph/findings/{finding_id}/dismiss` | Dismiss a finding (it is kept) | investigator |
| `GET` | `/cases/{case_id}/graph/metrics` | How well connected each item is | signed in |
| `GET` | `/cases/{case_id}/graph/bridges` | Items that hold parts of the network together | signed in |
| `GET` | `/cases/{case_id}/graph/clusters` | Groups that are connected with each other | signed in |
| `GET` | `/cases/{case_id}/graph/cross-case` | The same people and numbers in other cases one may see | signed in |
| `GET` | `/cases/{case_id}/graph/paths` | How two items are connected | signed in |

## What the analysis found

| | Address | What it does | Who may |
|---|---|---|---|
| `POST` | `/cases/{case_id}/investigation/analyze` | Analyse the case (without the network part) | investigator |
| `GET` | `/cases/{case_id}/investigation/status` | Is the analysis up to date? | signed in |
| `GET` | `/cases/{case_id}/investigation/findings` | All findings | signed in |
| `GET` | `/cases/{case_id}/investigation/findings/{finding_id}` | One finding with the evidence behind it | signed in |
| `GET` | `/cases/{case_id}/investigation/contradictions` | Records that cannot both be right | signed in |
| `GET` | `/cases/{case_id}/investigation/patterns` | Suspicious patterns in call, tower and bank records | signed in |
| `GET` | `/cases/{case_id}/investigation/gaps` | What the evidence does not cover | signed in |
| `GET` | `/cases/{case_id}/investigation/hypotheses` | Possible explanations, with their scores | signed in |
| `POST` | `/cases/{case_id}/investigation/hypotheses` | Write down a hypothesis of one's own | investigator |
| `GET` | `/cases/{case_id}/investigation/evidence-impact` | How much rests on each piece of evidence | signed in |
| `GET` | `/cases/{case_id}/investigation/evidence/{evidence_id}/impact` | The same for one piece of evidence | signed in |
| `POST` | `/cases/{case_id}/investigation/evidence/{evidence_id}/simulate-impact` | What would remain without it (nothing is changed) | investigator |
| `GET` | `/cases/{case_id}/investigation/timeline` | What stands out in time | signed in |
| `GET` | `/cases/{case_id}/investigation/geospatial` | What stands out in places | signed in |
| `POST` | `/cases/{case_id}/investigation/findings/{finding_id}/review` | Mark a finding as reviewed | investigator |
| `POST` | `/cases/{case_id}/investigation/findings/{finding_id}/dismiss` | Dismiss a finding (it is kept) | investigator |
| `POST` | `/cases/{case_id}/investigation/hypotheses/{hypothesis_id}/review` | Mark a hypothesis as reviewed | investigator |
| `POST` | `/cases/{case_id}/investigation/hypotheses/{hypothesis_id}/dismiss` | Dismiss a hypothesis (it is kept) | investigator |

## Copilot

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/copilot` | What the Copilot can do | signed in |
| `GET` | `/cases/{case_id}/copilot/status` | Is an AI model used for the wording? | signed in |
| `GET` | `/cases/{case_id}/copilot/suggestions` | Questions that fit this case | signed in |
| `POST` | `/cases/{case_id}/copilot/ask` | Ask a question about the case | investigator |
| `POST` | `/cases/{case_id}/copilot/impact` | What would remain without one piece of evidence | investigator |
| `POST` | `/cases/{case_id}/copilot/nlq/search` | Search the accepted records of a case | signed in |
| `GET` | `/cases/{case_id}/search` | The same, for a link | signed in |

## PDF reports

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/cases/{case_id}/reports` | The reports made so far, newest first | signed in |
| `POST` | `/cases/{case_id}/reports` | Make a PDF report of the case as it is now | investigator |
| `GET` | `/cases/{case_id}/reports/{report_id}/download` | The PDF, exactly as it was made | signed in |

## Search

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/search` | Search cases, people, numbers, files and findings | signed in |

## Alerts, and the map

| | Address | What it does | Who may |
|---|---|---|---|
| `GET` | `/alerts` | What happened in my cases | signed in |
| `POST` | `/alerts/seen` | I have looked at them | signed in |
| `PUT` | `/alerts/settings` | Which kinds I do not want | signed in |
| `GET` | `/map` | Where the street map comes from | signed in |
