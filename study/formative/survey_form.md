# Formative survey: text for Google Forms (S6.6, docs/15 Part 1)

Build **three forms**, A, B and C, on the college Google account (D-0104). They are identical except for the scenario section (Section 5 below). Make form A first, then use **More, Make a copy** for B and C and replace only the scenario cards.

**Rules that the analysis script depends on:**
- Start every question title with its ID exactly as written here, followed by a full stop and a space: `Q7. Have you ever ...`. Scenario questions start with the card ID: `S5a. ...`, `S5b. ...`.
- Keep the answer options exactly as written. Do not add commas inside an option (Google Forms joins checkbox answers with commas).
- Settings: do **not** collect email addresses; limit to one response off; "Show progress bar" on.
- Export the answers of each form as CSV (Responses, the three dots, Download responses) and name the files `survey_A.csv`, `survey_B.csv`, `survey_C.csv`.

Question types: **MC** multiple choice (one answer), **CB** checkboxes (several), **LS** linear scale, **SA** short answer, **PA** paragraph, **GRID** multiple-choice grid. "Required" means the Google Forms "Required" switch is on.

---

## Section 1: Consent (title: "Finding places in the PJ block")

Description (paste as the section description, filling in the contact email):

> We are a BMSCE ISE capstone team studying how people find places inside campus buildings, to design a phone-based indoor navigation app. This survey takes about 10 minutes. Participation is voluntary, and you may stop at any time before submitting. We do not ask for your name. Responses are stored securely, used only for this research, and reported only in aggregate. Contact: TEAM EMAIL. Guide: Dr. H. S. Guruprasad.

| ID | Title | Type | Options | Required |
|---|---|---|---|---|
| Q0 | Q0. Consent | MC | I am 18 or older and I agree to take part; I do not agree | Yes |

Use "Go to section based on answer": "I do not agree" goes to **Submit form**; the other option continues.

## Section 2: About you

| ID | Title | Type | Options | Required |
|---|---|---|---|---|
| Q1 | Q1. What best describes you? | MC | First-year UG; 2nd to 4th-year UG; PG; Faculty; Non-teaching staff; Visitor (parent or guest or candidate); Other | Yes |
| Q2 | Q2. How long have you been coming to the PJ block? | MC | Never before today; Less than 1 month; 1 to 6 months; 6 to 12 months; More than 1 year | Yes |
| Q3 | Q3. How well do you know the PJ block's layout? | LS 1 to 5 | 1 = Not at all, 5 = Very well | Yes |
| Q4 | Q4. Your phone | MC | Android; iPhone; Other | No |
| Q4m | Q4m. Phone brand and model (optional) | SA | | No |
| Q5 | Q5. Have you used an AR app (for example Google Maps Live View, Snapchat lenses, Pokemon GO)? | MC | Never; Once or twice; Sometimes; Often | No |

## Section 3: Getting around

| ID | Title | Type | Options | Required |
|---|---|---|---|---|
| Q6 | Q6. In the last semester, how often did you have trouble finding a place in the PJ block? | MC | Never; Once; 2 to 5 times; More than 5 times | Yes |
| Q7 | Q7. Have you ever ended up on the wrong floor or wrong corridor because it looked like the one you wanted? | MC | Never; Once; A few times; Often | Yes |
| Q8 | Q8. What made finding places hard? (select all that apply) | CB | Floors look alike; Corridors look alike; Room numbers confusing; Missing or unclear signs; Did not know the room or office name; Did not know which floor; Lifts or stairs confusing; Place had moved or was closed; Crowds; Other | No |
| Q9 | Q9. What do you usually do when you cannot find a place? (select all that apply) | CB | Ask someone nearby; Read signs or notice boards; Call or WhatsApp someone; Google Maps; Walk around and search; Give up or come back later; Other | No |
| Q10 | Q10. The last time this happened, how much time did you lose? | MC | Less than 2 min; 2 to 5 min; 5 to 10 min; 10 to 20 min; More than 20 min; It has not happened | No |
| Q11 | Q11. Describe the last time you had trouble finding a place here. What were you looking for, and what went wrong? | PA | | No |

## Section 4: What do you need?

| ID | Title | Type | Options | Required |
|---|---|---|---|---|
| Q12a | Q12a. Something you needed to find or do in the PJ block recently (for example "print my record", "drink water", "meet my HOD") | SA | | No |
| Q12b | Q12b. Another thing you needed to find or do | SA | | No |
| Q12c | Q12c. A third thing you needed to find or do | SA | | No |
| Q13 | Q13. When you look for something, do you think of a place name ("Library") or what you need ("somewhere to print")? | MC | Place name; What I need; Both; Depends | Yes |
| Q14 | Q14. Which language would you use with such an app? | MC | English; Kannada; Kanglish (mix); Hindi; Other | Yes |

## Section 5: Scenarios (different in each form)

Section description: "Imagine each situation below. Write what you would type or say to a navigation app on your phone. If you already know a place that would help, name it."

For each card add two questions: `SNa` (SA, Required) and `SNb` (SA, not required).
- `SNa. [scenario text] What would you type or say to a navigation app?`
- `SNb. Which place would you go to, if you know one?`

| Form | Card | Scenario text |
|---|---|---|
| A | S1 | It is 1:30 pm, you have a 20-minute break and you are hungry. |
| A | S2 | You need to print 10 pages of an assignment that is due in 15 minutes. |
| A | S3 | Your phone is at 5% and your lab starts in 30 minutes on another floor. |
| A | S4 | You want a quiet place to study for an hour in the evening. |
| B | S5 | You are a parent visiting for the first time and need to submit a form, but you do not know where. |
| B | S6 | You feel unwell or dizzy during exam week. |
| B | S7 | You need to refill your water bottle. |
| B | S8 | You must meet a professor whose name you know, but not their cabin. |
| C | S9 | You have a leg injury (or use a wheelchair) and need to reach another floor. |
| C | S10 | You need a restroom quickly. |
| C | S11 | You need to photocopy your ID card or get a document attested. |
| C | S12 | You need to pay a fee or collect a certificate. |

## Section 6: Choosing between places

| ID | Title | Type | Options | Required |
|---|---|---|---|---|
| Q16 | Q16. When several places could help (for example two canteens), how important is each of these? | GRID | Rows: Distance; Open right now; Crowd or queue; Quality or price; Step-free access; A place I already know. Columns: 1; 2; 3; 4; 5 (1 = not important, 5 = very important) | No |
| Q17 | Q17. How useful is it if the app says "If the first place is closed, the next option is X, 40 m away"? | LS 1 to 5 | 1 = Not useful, 5 = Very useful | No |
| Q18 | Q18. How useful is it if the app uses the camera to check whether a place is open or working when you arrive? | LS 1 to 5 | 1 = Not useful, 5 = Very useful | No |

## Section 7: Using an AR navigation app

| ID | Title | Type | Options | Required |
|---|---|---|---|---|
| Q19 | Q19. How comfortable would you be holding your phone up to see arrows while walking indoors? | LS 1 to 5 | 1 = Very uncomfortable, 5 = Very comfortable | No |
| Q20 | Q20. If the app is unsure which floor you are on, what would you prefer? | MC | It asks me to point my camera at a nearby sign or door for 2 to 3 s; It asks me a question such as "What room number is on your left?"; It asks me to tap which floor I am on; It guesses and corrects later; Other | No |
| Q21 | Q21. Should the app tell you when it is unsure of your location ("You may be on floor 5 or 6")? | MC | Yes always; Only if it changes the directions; No just guide me | No |
| Q22 | Q22. Is it acceptable for the app to use camera images to find your location? | MC | Yes if processed only on my phone; Yes if sent to a college server and deleted immediately; No; Not sure | No |
| Q23 | Q23. What would stop you from using such an app? (select all that apply) | CB | Battery use; Mobile data; Holding the phone up; Privacy; Not trusting the directions; I would rather ask people; My phone is not supported; Other | No |
| Q24 | Q24. Anything else you would want such an app to do? | PA | | No |

## Section 8 (optional): Sense of direction

If the team includes it, add the 15 items of the Santa Barbara Sense of Direction Scale (Hegarty et al., *Intelligence* 30, 2002) as one GRID question titled `G. Sense of direction`, with the items copied word for word from the published scale as rows and the columns 1 to 7 (1 = strongly agree, 7 = strongly disagree). The items are not reproduced here; copy them from the paper.

## Confirmation message

> Thank you. If you would like to try the app later in a 60 to 90 minute study (small thank-you voucher), you can leave your contact on this separate form: FOLLOW-UP LINK. It is not linked to your answers.

## Follow-up form (separate)

One form, not linked to the survey: `Name or nickname` (SA), `Email or phone` (SA, required), `Best days and times` (SA). Its responses stay on the college account and are deleted after the main study (docs/15, Ethics).
