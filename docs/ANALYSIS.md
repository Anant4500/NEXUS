# The analysis: every rule and its limits

For everybody who relies on a result, or has to explain one.

**The principles**

- **Accepted data only.** The analysis sees what an investigator accepted, and nothing else. Items that wait for review or were rejected play no part.
- **Fixed rules, no artificial intelligence.** The same data always gives the same results. Nothing is learned, estimated or sent to an outside service.
- **Every result can be checked.** It names the rule, the numbers and the evidence behind it, down to the row of the file.
- **Leads, not proof.** NEXUS never says that somebody is guilty, that a record is false or that two people are the same. It decides nothing; people do.
- **Limits are fixed numbers.** Somebody who makes 9 calls on a day is not reported, somebody who makes 10 may be. A result that is missing therefore proves nothing either.

The numbers below are the ones in the code. An automated test compares them.

1. [Finding items in the files](#1-finding-items-in-the-files)
2. [Is it the same person?](#2-is-it-the-same-person)
3. [Suspicious patterns](#3-suspicious-patterns)
4. [Contradictions](#4-contradictions)
5. [The network](#5-the-network)
6. [Time and place](#6-time-and-place)
7. [Gaps](#7-gaps)
8. [Hypotheses](#8-hypotheses)
9. [Impact of a piece of evidence](#9-impact-of-a-piece-of-evidence)
10. [The Copilot](#10-the-copilot)
11. [What it cannot do](#11-what-it-cannot-do)

---

## 1. Finding items in the files

**Lists** (CSV, Excel). The meaning of each column comes from its header, or from its values when the header does not help: a column full of mobile numbers is a phone column. What stays unclear is left to the investigator. A link is made only when the columns state it. All calls from one phone to another become one link that knows how many there were, when, and in which rows. Rows that could not be used are counted and reported, and so are columns that were not understood. Payments of a bank statement that do not name the other side count in the totals of the account, unless a list of transfers has the same payment. Calls with service and company numbers (short numbers, sender names of SMS) are left out, and this is reported too.

**Text** (PDF, text, scans). Phones, vehicles, accounts and case numbers are found by their form. A name counts as a person only for a reason: it is a common Indian first name or surname, or the words around it say so ("accused …", "… s/o …", "… aged 34"). Dates may be written as 05/07/2026, 05-07-2026, 5 July 2026 or 2026-07-05, the day before the month, and times as 21:15, 2115 hrs or 9.15 pm next to the date. A sighting counts for contradictions only when it has a time. In Hindi, Marathi and Urdu, a person who is already in the case is recognised when all parts of the name sound the same. Links are found only in a few clear sentence forms, such as "X called Y", "X was seen at Y" or "vehicle … registered to X".

Each item carries a **confidence**. It says how reliable *this way of finding* is, not how true the statement is.

| Confidence | Found by |
|---|---|
| 98% | The exact form of a case number |
| 95% | The form of a phone or vehicle number |
| 90% | A name that is already accepted in the case |
| 80% | The form of an account number, or an event with a date and time |
| 60 to 75% | The words around a name, or the ending of a company name |
| 70 to 90% | Links, depending on the rule |

## 2. Is it the same person?

For each new item, NEXUS compares its name with the accepted items of the same kind and shows up to three suggestions. It never joins anything by itself.

| Similarity | When |
|---|---|
| 100% | The names are the same, also across scripts: राजेश कुमार and Rajesh Kumar |
| 82% | One uses an initial: R. Kumar and Rajesh Kumar |
| 75% | One word differs by a single letter: Rav and Rao |
| 55 to 90% | At least half of the words are the same |

Something in common raises the similarity: the same phone or vehicle by 20 points, the same account or e-mail address by 15, the same place by 10. It then stays below 100%.

**Numbers are never "similar".** One different digit is a different phone, account or vehicle.

## 3. Suspicious patterns

At most 5 of each kind are shown, the clearest first. Each names harmless explanations worth ruling out.

| Pattern | The rule | Marked *Look at this first* when |
|---|---|---|
| **Split payments** | At least 5 payments between 42,500 and 50,000 into one account within 30 days. Payments known not to be cash do not count | All of them are cash |
| **Money circle** | Money returns to the account it started from through 3 to 5 accounts, at least 10,000 in every step, and each step possible after the one before | Always |
| **Throwaway phone** | At most 3 contacts, used for at most 25 days, at least 5 calls or messages | Its owner has other phones |
| **Seen together** | Two phones at the same place within 60 minutes, on at least 3 days and at 2 different places | They called each other fewer than 10 times |
| **Unusual day** | At least 10 calls and messages on a day, and at least 2.5 standard deviations above the other days. The phone needs at least 7 days with calls | Never |

*Throwaway phone* and *unusual day* look only at phones **whose own call record** is in the case. In the record of phone A, every other phone seems to talk to A alone; judging those would accuse everybody A ever called.

Why 50,000: banks ask for a PAN for cash deposits above this sum, so sums are sometimes split to stay below it.

## 4. Contradictions

Two accepted records that cannot both be right. NEXUS does not say which one is wrong. At most 15 are shown.

| Rule | When | Serious when |
|---|---|---|
| **Too far for the time** | The same person or phone at two places, one after the other, and the time between is shorter than the distance at 100 km/h | It would need more than double that speed |
| **Two places at once** | The same person or phone at two places at the same time | Always |
| **Statements that differ** | Two statements place the same person at different places within 15 minutes | Within 5 minutes |
| **Owning each other** | A owns B, and B owns A | Never |

Distances are straight lines between coordinates. **For phones, 5 km are taken off,** because a tower covers an area: a phone between two towers seems to jump without moving. From call and tower lists, every single row is compared with the next one of the same phone. Their times are kept to the minute, so one minute is added to be fair. A phone that seems to jump between the same two places several times on a day is reported once for that day. Records without a time or coordinates are never reported.

## 5. The network

The network has the accepted items as points and the accepted links as lines. It needs at least 3 items and 2 links.

| Result | The rule |
|---|---|
| **Highly connected** | The 5 items with the most direct links |
| **Bridge** | An item that holds parts of the network together: 45% how many of the shortest ways lead through it, 35% into how many parts the network would fall without it, 20% in how many cases it appears, each compared with the highest value in the network. Reported from 0.25, with at least 2 links, at most 10 |
| **Hidden connection** | Two items without a direct link, connected through one or two others. Pairs of people first, at most 10 |
| **Group** | Items connected with each other and with nothing else, at most 15. From 8 members on, closer subgroups are shown when there are any |
| **Other cases** | The same person, number or place, by kind and name, accepted in another case **that you may see** |

The *Path Explorer* shows the shortest ways between two items, up to 4 steps and 5 ways.

"Well connected" is not "important". A taxi driver or a food delivery phone can be the most connected item of a case.

## 6. Time and place

| Result | The rule | At most |
|---|---|---|
| **Same moment** | Two events at the same time, from different files | 5 |
| **Close in time** | Two events of the same item within 30 minutes, from different files | 5 |
| **Sequence** | The first 6 events of the item with the most dated events (at least 3) | 1 |
| **Quiet time** | More than 12 hours without any event | 5 |
| **Same place** | Two or more items at the same place (less than 50 metres) | 10 |
| **Nearby** | Two places less than 2 km apart, with something at each | 10 |
| **Movement** | One item at two or more places | 10 |

A mobile tower covers an area of up to several kilometres. "At the tower" is not "at the address".

## 7. Gaps

What the accepted data does **not** cover. At most 5 of each kind.

| Gap | The rule |
|---|---|
| **No evidence** | An item with at least 3 links, but without evidence of its own |
| **No direct link** | Two items connected only through one or two others, each with at least 2 links |
| **Quiet time** | As in [time and place](#6-time-and-place) |
| **Unknown identity** | A person with at least 2 links, known by name alone |

## 8. Hypotheses

Competing explanations side by side: for each of the first 3 contradictions ("the records can both be right" and "one record is wrong"), and for one pair of people who are connected only through others. You can add your own; they are scored in the same way.

**Score** = 30% evidence + 20% links + 20% consistency + 15% known source + 15% breadth

| Part | Full marks |
|---|---|
| Evidence | 4 pieces that support it |
| Links | 3 accepted links that support it |
| Consistency | Nothing speaks against it. Two contradicting records make it zero |
| Known source | All its evidence comes from a file |
| Breadth | 5 items involved |

Below 0.34 is *low*, from 0.67 *high*, in between *medium*. When two explanations are less than 0.15 apart, NEXUS says that the data cannot tell them apart.

The score says how well the **data in this case** supports an explanation. It is not the probability that it is true.

## 9. Impact of a piece of evidence

How much of the case rests on one record. Half of the score is what hangs on it in the network (50% links, up to 3; 30% items, up to 3; 20% events, up to 2). One quarter each is whether a finding and whether a hypothesis is based on it, and these two count half at most.

*What would remain without it* works on a copy. A link disappears there only when this record is its **only** source. Nothing in the case is changed.

The impact says nothing about how credible a record is.

## 10. The Copilot

It recognises twelve kinds of questions by their words, in English, Hindi, Marathi and Urdu: summary, profile, connection between two, who is connected to, timeline, contradictions, gaps, hypotheses, evidence, places, what if a record is removed, and search. It looks the answer up in the accepted records and lists them below. Its first line says how it understood the question.

The percentage next to an answer says how much data it rests on. The formula is shown with it.

By default no AI model is involved. If `GEMINI_API_KEY` is set ([Setup](SETUP.md#settings)), a model may rewrite the wording, never the facts, and the answer says so. If its text contains a name or record that is not in the case, or words such as "proves" or "guilty", it is thrown away and the plain answer is shown.

## 11. What it cannot do

- **It knows only what was uploaded and accepted.** A call that is in no file did not happen for NEXUS.
- **Phones are not people.** Somebody else may have used the phone, and SIM cards change hands.
- **It does not judge credibility.** A false statement that was accepted counts like a true one.
- **Text is read by rules.** Unusual names, unclear sentences and poor scans are missed. Read the important files yourself.
- **It was made and tested with invented data.** How often its patterns are right in real cases has not been measured.
- **Times** are taken as they are written in the files. If two files use clocks that differ, the results are wrong accordingly.
