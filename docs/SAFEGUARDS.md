# Safeguards

What protects the data and the people in it today, what is still missing, and what has to be settled before real cases. Written plainly, so that nobody relies on something that is not there.

> **NEXUS is not ready for real case data.** It has been tested with invented data on one computer. No outside expert has checked its security, and no lawyer its use.

## What is there

**Who can see what**

- Every person has an account of their own, and an administrator approves each one.
- A case is visible only to its team, and to supervisors and administrators. Everybody else gets "does not exist", also in search and in links to other cases.
- Analysts can only read. Only a lead, a supervisor or an administrator changes the team.
- The rules are checked by the server for every request, not only hidden on the screen.

**Signing in**

- Passwords have at least 10 characters and are stored only as bcrypt hashes. Easy ones are refused.
- After 5 wrong attempts for an e-mail address there is a pause of up to 15 minutes.
- A sign-in ends after 12 hours. A changed password or a switched-off account ends it at once, on every device.
- The sign-in cookie cannot be read by scripts and is not sent by other websites. The database holds only a hash of it.
- Other web pages can neither read from NEXUS nor change anything in it, also not pages that run on the same computer.
- The first administrator is created on the server, never on the website.

**The files**

- Only known file types are accepted, their content has to match the name, and they are limited to 25 MB.
- Files made to stop the server are refused: pictures that unpack to more than 80 million dots, and PDFs with more than 300 scanned pages.
- In a closed case no file can be deleted and nothing accepted or rejected any more.
- Every file and every report has a SHA-256 fingerprint, taken on arrival. Reports are kept unchanged.
- Browsers and proxies are told to keep no copies of case data.

**The results**

- Nothing becomes part of a case without a person who accepts it. Nothing is joined, decided or reported automatically.
- Every result shows its rule and its source, and harmless explanations to rule out.
- Neutral wording: "worth a look", never "guilty". Automated tests watch over it.
- No outside AI model is used unless somebody switches it on.

**The record**

- NEXUS writes down who signed in, who uploaded, deleted, accepted, rejected and analysed what, who changed a team or an account, and who made or downloaded a report.

## What is not there

| Missing | What it means |
|---|---|
| **A record that cannot be changed** | Whoever has access to the database can change the record of who did what, and nobody would notice. It helps the team; it is not evidence |
| **A record of reading** | Opening a case and opening or downloading an evidence file is not written down |
| **Encryption of the stored data** | Whoever gets the folder `backend/local_data` or a backup can read everything. Until this is solved, encrypt the whole disk (BitLocker) |
| **A second factor for signing in** | A stolen password is enough |
| **Protection against harmful files** | Uploads are not scanned for viruses |
| **Protection against a flood of requests** | Somebody on the internet can keep the server busy with sign-in attempts for ever new addresses. The web server in front of NEXUS has to limit that |
| **Deleting on schedule** | Nothing is removed after a time limit. There is no button that erases a case or a person, or closes a case |
| **Automatic backups** | Somebody has to make them ([Setup](SETUP.md#your-data-and-backups)) |
| **A map of its own** | The map server sees which area somebody looks at. It can be switched off |
| **Protection against bias** | If one group of people is recorded more often, it shows up more often in the results. NEXUS cannot see this |

NEXUS is **not connected** to CCTNS, ICJS or any other police system.

## Before real cases

This list is for the people responsible, not for the program. It is no legal advice.

1. **Legal basis.** Who may collect, combine and keep this data, and for what purpose? In India this includes the Digital Personal Data Protection Act, 2023 and the exemptions it gives investigating agencies, the Bharatiya Nagarik Suraksha Sanhita, 2023 for call and bank records, and the rules of your own service.
2. **Evidence in court.** Electronic records need a certificate (section 63 of the Bharatiya Sakshya Adhiniyam, 2023). Keep the **original files** and their chain of custody outside NEXUS. What NEXUS shows is a working aid, not a piece of evidence.
3. **Where it runs.** Decide on the country, the provider, and who can reach the server.
4. **An independent security test,** and repairs of what it finds.
5. **The missing points above.** Decide for each whether it is built, solved in another way, or accepted in writing.
6. **Rules for people.** Who gets which role, who checks the record, how long a case is kept, and what happens when data is lost.
7. **Training.** Everybody who uses it has read what the [analysis](ANALYSIS.md) can and cannot do.
8. **A trial** with a closed case whose outcome is known. Count what NEXUS found, what it missed, and whom it suspected wrongly.

Points 3 to 5 are part of step 11 of the [plan](../IMPLEMENTATION_PLAN.md).
