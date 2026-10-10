# 15: Formative Study and Survey Instruments

The formative study runs early (task **P1.5**, in parallel with mapping) and serves four purposes:
1. It **grounds the design** in real problems at the BMSCE block. The design requirements trace to FR/NFR IDs.
2. It produces **motivating numbers** for the paper's introduction: how often people end up on the wrong floor, and how often goals are phrased as needs.
3. It **seeds the NeedQA dataset** with real need phrasings.
4. It **identifies hotspots**: look-alike start points and hard-to-find places used later in the evaluation (docs/09).

It has four parts. Parts 1-3 involve people; Part 4 is done by the team alone.

| Part | Method | Participants | Effort |
|---|---|---|---|
| 1 | **Online questionnaire** | N ≈ 60-100 (target 80) students, visitors, staff | 10-12 min each |
| 2 | **Observed wayfinding sessions** (no app) | N ≈ 8-12 newcomers | 30-40 min each |
| 3 | **Staff interviews** ("who gives directions every day?") | N ≈ 5-8 (security, office, library, lab staff) | 15-20 min each |
| 4 | **Signage and look-alike audit** of the building | team only | ~1 day |

**Timeline (≈ 4 weeks, in parallel with P1):**
- Week 1: finalize the instruments, pilot with 5 people, get approval.
- Weeks 2-3: run all parts.
- Week 4: analysis and report.

**Tools:** Google Forms or Microsoft Forms (college account), QR-code posters, a printed observation sheet, pandas or a spreadsheet for analysis.

---

## Part 1: Online questionnaire

**Target respondents:** first-year students (newcomers), students from other departments or campuses, visitors (parents, interview candidates, guests on event days) and staff.

**Recruitment:** class and department WhatsApp groups, notice-board QR posters at the entrance, lifts and canteen, orientation and admission days (the best time to reach newcomers), and department events.

**Eligibility:** 18+; has visited the block at least once.

**Incentive (optional):** a lucky draw, e.g., 5 × ₹200 vouchers.

**Length:** about 10-12 minutes (plus 3-4 minutes if the optional Section G is included).

### Section A: Consent (first screen)
> We are a BMSCE ISE capstone team studying how people find places inside campus buildings, to design a phone-based indoor navigation app. This survey takes about 10 minutes. Participation is voluntary, and you may stop at any time before submitting. We do not ask for your name. Responses are stored securely, used only for this research, and reported only in aggregate. Contact: [team email] · Guide: Dr. H. S. Guruprasad.
>
> [ ] I am 18 or older and I agree to take part.

### Section B: About you
| # | Question | Response options |
|---|---|---|
| Q1 | What best describes you? | First-year UG · 2nd-4th-year UG · PG · Faculty · Non-teaching staff · Visitor (parent / guest / candidate) · Other |
| Q2 | How long have you been coming to this building? | Never before today · < 1 month · 1-6 months · 6-12 months · > 1 year |
| Q3 | How well do you know this building's layout? | 1 (not at all) … 5 (very well) |
| Q4 | Your phone | Android · iPhone · Other; brand/model (optional, free text) |
| Q5 | Have you used an AR app (e.g., Google Maps Live View, Snapchat lenses, Pokémon GO)? | Never · Once or twice · Sometimes · Often |

### Section C: Getting around
| # | Question | Response options |
|---|---|---|
| Q6 | In the last semester, how often did you have trouble finding a place in this building? | Never · Once · 2-5 times · More than 5 times |
| Q7 | Have you ever ended up on the **wrong floor or wrong corridor** because it looked like the one you wanted? | Never · Once · A few times · Often |
| Q8 | What made finding places hard? *(select all)* | Floors look alike · Corridors look alike · Room numbers confusing · Missing/unclear signs · Didn't know the room or office name · Didn't know which floor · Lifts/stairs confusing · Place had moved or was closed · Crowds · Other |
| Q9 | What do you usually do when you can't find a place? *(select all)* | Ask someone nearby · Read signs/notice boards · Call/WhatsApp someone · Google Maps · Walk around and search · Give up / come back later · Other |
| Q10 | The last time this happened, how much time did you lose? | < 2 min · 2-5 min · 5-10 min · 10-20 min · > 20 min |
| Q11 | Describe the last time you had trouble finding a place here. What were you looking for, and what went wrong? | Free text |

### Section D: What do you need? (seeds NeedQA)
| # | Question | Response |
|---|---|---|
| Q12 | List up to **three things you needed to find or do** in this building recently (for example, "print my record", "drink water", "meet my HOD"). | 3 × free text |
| Q13 | When you look for something, do you think of a **place name** ("Library") or **what you need** ("somewhere to print")? | Place name · What I need · Both · Depends |
| Q14 | Which language would you use with such an app? | English · Kannada · Kanglish (mix) · Hindi · Other |

**Q15: Scenario cards.** Show 4 scenarios to each respondent. Make **three versions of the form (A/B/C)** with different cards, and alternate which link you share, so that all 12 scenarios get answers. For each card ask:
- (a) "What would you **type or say** to a navigation app?" (free text)
- (b) "Which place would you go to, if you know one?" (free text, optional)

| ID | Scenario (form version) |
|---|---|
| S1 (A) | It's 1:30 pm, you have a 20-minute break and you're hungry. |
| S2 (A) | You need to print 10 pages of an assignment that is due in 15 minutes. |
| S3 (A) | Your phone is at 5% and your lab starts in 30 minutes on another floor. |
| S4 (A) | You want a quiet place to study for an hour in the evening. |
| S5 (B) | You are a parent visiting for the first time and need to submit a form, but you don't know where. |
| S6 (B) | You feel unwell or dizzy during exam week. |
| S7 (B) | You need to refill your water bottle. |
| S8 (B) | You must meet a professor whose name you know, but not their cabin. |
| S9 (C) | You have a leg injury (or use a wheelchair) and need to reach the third floor. |
| S10 (C) | You need a restroom quickly. |
| S11 (C) | You need to photocopy your ID card or get a document attested. |
| S12 (C) | You need to pay a fee or collect a certificate. |

### Section E: Choosing between places
| # | Question | Response |
|---|---|---|
| Q16 | When several places could help (e.g., two canteens), how important is each? | 1-5 for each: distance · open right now · crowd/queue · quality/price · step-free access · a place I already know |
| Q17 | How useful is it if the app says "If the first place is closed, the next option is X, 40 m away"? | 1 (not useful) … 5 (very useful) |
| Q18 | How useful is it if the app uses the camera to **check whether a place is open or working** when you arrive? | 1 … 5 |

### Section F: Using an AR navigation app
| # | Question | Response |
|---|---|---|
| Q19 | How comfortable would you be holding your phone up to see arrows while walking indoors? | 1 (very uncomfortable) … 5 (very comfortable) |
| Q20 | If the app is **unsure which floor you are on**, what would you prefer? | (a) It asks me to point my camera at a nearby sign or door for 2-3 s · (b) It asks me a question ("What room number is on your left?") · (c) It asks me to tap which floor I'm on · (d) It guesses and corrects later · Other |
| Q21 | Should the app tell you when it is unsure of your location ("You may be on floor 2 or 3")? | Yes, always · Only if it changes the directions · No, just guide me |
| Q22 | Is it acceptable for the app to use camera images to find your location? | Yes, if processed only on my phone · Yes, if sent to a college server and deleted immediately · No · Not sure |
| Q23 | What would stop you from using such an app? *(select all)* | Battery use · Mobile data · Holding the phone up · Privacy · Not trusting the directions · I'd rather ask people · My phone isn't supported · Other |
| Q24 | Anything else you would want such an app to do? | Free text |

### Section G (optional): Sense of direction
Use the standard **Santa Barbara Sense of Direction Scale (SBSOD)**: 15 items on a 7-point scale (Hegarty et al., *Intelligence* 30, 2002). Copy the items from the published scale. The score is a covariate that describes the sample and is reused in the main user study.

### Section H: Follow-up (separate, optional form)
"Would you like to try the app later in a 60-90 minute study (small thank-you voucher)? If yes, leave an email or phone number."
- Use a **separate form**, so contact details are never linked to survey answers.

---

## Part 2: Observed wayfinding sessions (baseline, no app)

**Goal:** measure how newcomers find places today. These numbers become the baseline and the motivation: time, wrong turns, wrong floors, and whether people know which floor they are on.

**Participants:** 8-12 people who have never or rarely been in the block (first-years in their first weeks, students from other departments or colleges, visitors). Informed consent; 18+.

**Procedure (30-40 min):**
1. Consent. Ask "How well do you know this building?" (1-5).
2. **Floor-awareness probe.** Bring the participant to a pre-chosen look-alike spot (from the Part 4 audit) without telling them the floor, then ask: "Which floor do you think you are on? How sure are you (1-5)?"
3. **Three tasks** in counterbalanced order, using only the participant's usual strategies (signs, asking people, phone):
   - **T1, same-floor need:** "You need drinking water."
   - **T2, cross-floor named place:** "Find [a real office, e.g., the department office on another floor]."
   - **T3, multi-option need:** "You need to print one page."
4. **Think-aloud:** "Please say what you're looking at and thinking." The observer follows 2 m behind, **does not help** (except for safety), and records on the observation sheet.
5. **Post-task interview (5 min):** "What was hardest? What did you look at? What would have helped?"

**Observation sheet (one per task):**
| Field | Record |
|---|---|
| Participant ID / task / start location / start time | |
| Floor-awareness answer + confidence (probe) | |
| Success (Y/N), time to destination (s) | |
| Wrong turns (count), wrong-floor entries (count), hesitations > 5 s (count) | |
| Help requests (count, from whom) | |
| Signs or landmarks used (list); signs misread or missing | |
| Route sketch on a printed floor plan | |
| Notable think-aloud quotes | |

**Photos:** only of signs and spaces, never of people's faces.

---

## Part 3: Staff interviews

**Who:** security guards at the entrance and lifts, department office staff, library staff, lab assistants. They answer visitors' questions every day.

**Guide (15-20 min, semi-structured):**
1. What do visitors or new students **most often ask you to find**? (Collect a ranked top-10 list.)
2. Which places are the **hardest to find**, and why?
3. Do people often go to the **wrong floor or wing**? Where does that happen most?
4. Do the questions change with **time** (admission season, exams, mornings vs. evenings)?
5. Which places **close, move or stop working** often (printers, counters, water points)?
6. What information do people need that is not on any sign?
7. Anything else that would help visitors?

**Outputs:**
- A frequency-weighted list of real needs, which feeds NeedQA and the availability priors.
- Problem hotspots, which become evaluation start points.

---

## Part 4: Signage and look-alike audit (team)

The team walks every floor and records:
- **Room plates:** text and format (e.g., "ISE-304"), which side of the door, mounting height. Measure the **character height (mm)** of 3-5 plates per floor with a ruler. This sets the legibility model in docs/07 §3.4a.
- **Directional signs** (arrows + destinations), **floor indicators** at stairs and lifts, and notice boards.
- **Look-alike zones:** places that look identical across floors or wings. Mark them on the floor plan and photograph them (no people).
- Plain or blank corridor stretches, glass, reflective lift doors, dim areas (localization risk).

**Outputs:**
- A text-anchor coverage map.
- Legibility parameters.
- An aliasing-hotspot list, used for experiment P1.4 and the aliased-start protocol (docs/09 §3.4).

---

## Analysis plan
| Data | Analysis |
|---|---|
| Closed questions (Q1-Q10, Q13-Q14, Q16-Q23) | Descriptive statistics with 95% CIs. Newcomers vs. experienced users compared with χ² or Mann-Whitney tests. Likert items reported as distributions (medians, not means) |
| Free text (Q11, Q12, Q15, Q24, interviews, think-aloud) | Reflexive thematic analysis (affinity diagram → themes). A **need-category codebook** with the classes used later for Mondrian calibration: basic · academic/admin · medical/safety · comfort · named person/office. Two coders on 25% of items; report Cohen's κ for the category codes |
| Observation sessions | Success rate, median time, wrong turns and wrong-floor entries per task, floor-awareness accuracy and confidence |
| Staff interviews | Ranked needs list; hotspot list |

**Key numbers for the paper** (to fill in after the study):
- % who have experienced wrong-floor confusion (Q7) and median time lost (Q10);
- % who think in needs vs. place names (Q13), and % of need-style phrasings in Q12/Q15;
- floor-awareness accuracy at look-alike spots (Part 2 probe);
- preference split for disambiguation methods (Q20): camera prompt vs. question vs. tap;
- % wanting uncertainty disclosure (Q21); privacy acceptability (Q22).

---

## From findings to design requirements
Fill in the evidence column with the measured results, and keep the links to the SRS.

| DR | Design requirement (expected) | Evidence (to fill) | Linked requirements (docs/04) |
|---|---|---|---|
| DR1 | Detect and resolve look-alike floors/corridors; never show confident wrong directions | Q7, Q8, Part 2 probe, Part 4 | FR-LOC-05…09, NFR-INT-01/03 |
| DR2 | Accept needs (not only room names) in English and Kanglish | Q12-Q15 | FR-NEED-01/02 |
| DR3 | Show options with opening hours and a backup plan | Q16-Q17, Part 3 | FR-NEED-04, FR-NAV-02 |
| DR4 | Disambiguation must be quick and low-effort; offer the preferred method | Q20, Part 2 | FR-ACT-01…03 |
| DR5 | Be honest about uncertainty when it affects directions | Q21 | FR-AR-04, FR-LOC-09 |
| DR6 | Privacy: process images on the phone or delete them immediately on the server | Q22 | NFR-PRIV-01 |
| DR7 | Battery- and data-conscious operation | Q23 | NFR-BAT-01 |
| DR8 | Step-free routes for users with mobility needs | S9 responses, Part 3 | FR-NAV-01 |
| DR9 | Verify on arrival whether a place is open or working | Q18, Part 3 | FR-VER-01…03 |

**NeedQA seeding:** aim for **≥ 300 need phrasings** from Q12 + Q15 + the staff lists. The answers to Q15(b) ("which place would you go to") give candidate satisfying places that annotators later complete into full sets (docs/09 §2.3).

---

## Ethics and data protection
- **Approval:** guide and HOD, plus the institutional ethics committee if the college has one. Keep the approval letter for the paper.
- **Consent:** written in the form (Part 1) or signed (Parts 2-3). Participation is voluntary and participants may stop at any time.
- **Minimal data** (DPDP Act 2023 principles): no names or phone numbers in the survey (follow-up contact goes in a separate form), no location tracking, and no photos of faces.
- **Storage:** a restricted college drive, encrypted. Delete contact details after the study.
- **Reporting:** aggregate results only. Anonymize quotes.

## Pilot checklist (before launch)
- [ ] Five people complete the form. Time ≤ 12 minutes; no confusing questions.
- [ ] Scenario cards are clear and realistic for BMSCE.
- [ ] The QR poster and links work on Android and iPhone.
- [ ] Observation sheet tested on one practice session.
- [ ] Approval obtained.

---

## Other questionnaires used later (main user study, docs/09 §6)
These come later and are separate from the formative survey:
- **SUS** (System Usability Scale): 10 items, after each condition.
- **NASA-TLX** (raw): workload, after each condition.
- **Trust in Automation** (Jian et al., 2000).
- **SEQ** (Single Ease Question): after each task.
- **Uncertainty-transparency items** (custom, 5 items, piloted first).
- **SBSOD** as a covariate (it can be reused from Section G).
