# BeliefNav: User Experience Guide

This guide defines how BeliefNav looks, sounds and feels: the brand, the design tokens, every screen and state, the AR overlays, the accessibility modes, and how we write for the interface. The Android app follows it from Step 4 on; Map Studio follows section 13. When the app and this guide disagree, fix one of them in the same commit.

---

## 1. Principles

1. **Honest about doubt.** The app never draws a precise arrow when it is not sure. Each certainty level has its own look, sound and words. "Not sure yet" is a normal, calm state, not an error.
2. **Glance first.** People should not hold the phone up for a whole route. Voice and haptic cues carry the route between decision points; AR appears when the phone is raised or a decision is near.
3. **One app for everyone.** The default design meets accessibility guidelines. The low-vision mode and step-free routing adapt it; they are not separate apps (D-0022). A wheelchair mode follows the MVP and is shown as coming soon (D-0112).
4. **The camera view comes first.** Panels stay small and at the bottom. Nothing permanent covers the middle of the camera view.
5. **Plain words.** Short sentences, everyday words, distances rounded sensibly. No technical terms on screen ("hypothesis", "belief", "conformal" never appear).
6. **Calm.** No flashing, no alarm colours for normal uncertainty, motion that respects the system "remove animations" setting.

---

## 2. Brand

### 2.1 The mark
The logo is a **location pin holding three horizontal bars**. The bars are a tiny chart of the app's belief over three floors; the longest bar, in amber, is the most likely floor. It says "where am I, and how sure" in one shape (D-0025).

| File (`design/brand/`) | Use |
|---|---|
| `logo-mark.svg` | The mark on light backgrounds |
| `logo-mark-dark.svg` | The mark on dark backgrounds |
| `logo-mark-mono.svg` | One-colour uses (print, watermarks) |
| `logo-lockup.svg`, `logo-lockup-dark.svg` | Mark with the "BeliefNav" wordmark (slides, report, Map Studio header) |
| `app-icon.svg` | Launcher icon artwork (rounded square) |
| `adaptive-foreground.svg` | Android adaptive icon foreground; the background layer is plain teal `#0B5D73` |
| `png/` | Raster previews |
| `build_logo.py` | Regenerates every SVG (the wordmark is converted to vector paths from Noto Sans Bold) |

**Rules.** Keep clear space around the mark equal to the width of the shortest bar. Minimum size: 24 px for the mark, 120 px wide for the lockup. Do not recolour the amber bar, stretch the mark, or put the light mark on a busy photo.

### 2.2 Colours

| Token | Hex | Role | Contrast notes |
|---|---|---|---|
| `brand.teal` | `#0B5D73` | Primary: buttons, active route, committed state | 7.4:1 on white (passes AAA for text) |
| `brand.tealLight` | `#5CC3D6` | Primary on dark surfaces | 7.9:1 on `brand.ink` |
| `brand.amber` | `#F5A524` | Accent: "most likely", attention, uncertain state | 7.9:1 against `brand.ink`; **never** amber text on white (2.0:1) |
| `brand.ink` | `#12232B` | Text on light, dark surfaces | |
| `brand.paper` | `#FFFFFF` | Light surfaces | |
| `state.error` | `#B3261E` (dark theme `#F2B8B5`) | Real errors only (no permission, no network for a need search) | |
| `state.offline` | `#5F6B71` | Degraded or offline badge | |

**Never rely on colour alone.** Every state also has an icon and a word.

### 2.3 Typography
- **App:** Plus Jakarta Sans, bundled as one variable font (D-0212), on the Material 3 type scale: headings ExtraBold with slightly tight tracking, titles and labels Bold, body Medium. Body text at least 16 sp. Instructions over the camera at least 20 sp on a glass panel.
- **Wordmark and Map Studio headings:** Noto Sans Bold (the logo is already converted to paths).
- **Low-vision mode:** base size 22 sp, and every layout must still work at the system's 200 percent font scale.

### 2.4 Icons, shape and motion
- Material Symbols, rounded style, 24 dp (32 dp in low-vision mode).
- Line icons, 2 dp stroke with round ends, drawn for the app (`res/drawable/ic_*.xml`); the core Material icons fill the gaps.
- Corner radius 16 dp on icon tiles, 22 dp on fields and buttons, 24 dp on cards, 30 dp on the guidance sheet, full pill on chips and bars (echoing the logo bars).
- Motion: 150 to 250 ms standard easing. Disabled when the system asks for reduced motion. AR content never animates in a way that hides a correction; large corrections use the explicit "re-aligning" state.

---

## 3. Design tokens and themes

Themes are built from Material 3 roles with the brand colours as the seed. Three themes ship. **Midnight Glass** (the dark theme) is the app's look and the default whatever the phone's setting (D-0212); Settings offers Light and "Follow the phone"; low-vision mode uses High contrast.

| Role | Light | Midnight Glass (dark, default) | High contrast (low-vision mode) |
|---|---|---|---|
| `primary` | `#0B5D73` | `#5CC3D6` | `#FFE14D` |
| `onPrimary` | `#FFFFFF` | `#04262E` | `#000000` |
| `secondary` (accent) | `#8A5A00` (text-safe amber) | `#F5A524` | `#FFFFFF` |
| `secondaryContainer` | `#FFDDB0` | `#2B2414` | `#333333` |
| `surface` (the ground) | `#FFFFFF` | `#0A1419` | `#000000` |
| `onSurface` | `#12232B` | `#E8F2F5` | `#FFFFFF` |
| `surfaceContainer` (glass panels) | `#F1F6F7` | `#111D23` | `#000000` |
| `outline` | `#6F7A7F` | `#7A8E95` | `#FFFFFF` |
| `outlineVariant` (glass edges) | `#D3DEE1` | `#263840` | `#FFFFFF` |
| `error` | `#B3261E` | `#F2B8B5` | `#FF6E6E` |

**Glass.** Panels are `surfaceContainer` with a 1 dp `outlineVariant` edge; a featured panel takes a 12 percent tint of `primary` or `secondary` with a 40 percent edge of the same colour. Over the camera, panels are `surface` at 78 to 88 percent opacity (opaque in high contrast), so the corridor shows through. Midnight Glass draws a soft teal glow at the top right of each screen and a faint amber one at the left; the other themes draw none.

Spacing uses a 4 dp grid (4, 8, 12, 16, 24, 32). Touch targets are at least 48 dp (56 dp in low-vision mode). Tokens are defined once in Kotlin (`app/ui/theme`) and once in Map Studio (`src/theme`), both generated from a single `design/tokens.json` (`python3 design/build_tokens.py`), which also holds the container and variant roles not listed above. A unit test checks that every text role meets WCAG contrast (4.5:1, and 7:1 in high contrast).

---

## 4. Navigation map of the app

```
Onboarding (first run only)
  -> Home
       -> Need results and plan  -> Guidance -> Arrival / verification
       -> Named search results   -> Guidance
       -> Settings (modes, voice, units, privacy, about)
Developer menu (hidden): Capture mode, Study mode, Diagnostics, Internet route
```

Internet route (D-0227) says whether server calls go over the campus Wi-Fi or through the quick tunnel, shows the tunnel's address the phone keeps, and takes a pasted one (`https://<name>.trycloudflare.com`) or forgets it. Its note says that Cloudflare can read what passes through the tunnel.

---

## 5. Screens

Wireframes are schematic; the real layout follows the tokens above.

### 5.1 Onboarding (three short pages, then preferences)
1. **What it does.** "Tell BeliefNav what you need. It finds places that can help and guides you there with the camera." The logo, one sentence, Next.
2. **How it behaves.** "When it is not sure where you are, it says so, and may ask you to point the camera somewhere." Small illustration of a prompt.
3. **Permissions, explained before asking.** Camera (to see where you are), location (Android needs it for Wi-Fi scans), microphone (only if you speak your need). Each with a one-line reason.
4. **Preferences.**
   - "How do you get around?" Walking / I avoid stairs, plus a greyed-out "Wheelchair (coming soon)" that cannot be chosen (D-0112).
   - "Would larger text and spoken guidance help?" Yes / No.
   - Each answer sets a mode (section 9) and can be changed later.

### 5.2 Home
```
+--------------------------------------+
| BeliefNav                    (gear)  |
|                                      |
|  What do you need?                   |
|  [ I need to print my assignment  ]  |
|  (mic)                               |
|                                      |
|  Or go to a place                    |
|  [ Room, office or person         ]  |
|                                      |
|  Suggestions: water, printer,        |
|  restroom, quiet seat, canteen       |
|                                      |
|  Building: BMSCE block  (map v12)    |
+--------------------------------------+
```
- The live layout (Midnight Glass, D-0212): the mark, "BeliefNav", a building pill (tap to change building) and a settings button on top; "You are in PJ block, BMSCE." and the large question; the glass need field with the microphone inside it (a search button once text is typed); a bento of quick needs (a tall teal tile for drinking water, then washroom and office tiles, and a wide amber tile to meet a lecturer); the place field with its results as glass rows; the demo walk and the map version at the bottom.
- Need field and named search are separate on purpose: names work offline from the bundle; needs use the server.
- Suggestion chips come from the formative study's most common needs.
- If the server is unreachable, the need field shows "Need search is offline. You can still search by room or name." The field stays, so the next search tries the server again. The note also clears by itself: while it shows, the phone checks the server's health every 10 s on Wi-Fi (D-0225), or through the quick tunnel off the campus Wi-Fi (D-0227). Meanwhile the phone matches the need to the installed map's place and person names, and the results say so (D-0213); only without a map does the results screen show the note with a "Search by room or name" button.
- Quick needs show only what the building's places can meet (in PJ: drinking water, washroom, the department office for forms and fees, a place to sit). "Meet a lecturer" opens the place search for the lecturer's name.

### 5.3 Need results and plan
```
+--------------------------------------+
| < I need to print my assignment      |
|                                      |
| Places that can help                 |
| (one of these should work)           |
|                                      |
| 1  Library printer        Likely     |
|    Floor 2 . 60 m . open till 8 pm   |
| 2  Copy counter           Possible   |
|    Ground floor . 110 m . closes 5   |
| 3  ISE office             Possible   |
|    Floor 3 . 25 m . staff may help   |
|                                      |
| Plan: try 1, then 2 if needed        |
| About 85 m of walking expected       |
|                                      |
|            [ Start ]                 |
+--------------------------------------+
```
- Likelihood is shown in words with a filled-pill indicator ("Likely", "Possible", "Unlikely"), never a raw percentage on the main screen. Tapping a row shows details ("why this place", hours, access).
- The header line "one of these should work" carries the coverage promise in plain words; the exact level (for example 90 percent) is in the details sheet.
- **Clarifying question** replaces the list when needed: "A full meal, or a quick snack?" as large chips.
- **Empty set:** "I could not find a place for that. The help desk on the ground floor can help." with a route button.
- The list follows the plan's visiting order, so "try 1, then 2" reads down the list.
- **No position yet** (no guidance in the last two minutes): rows show the floor only, and the walking line reads "Distances show once the app knows where you are." When guidance first knows the position, the plan is worked out again from there and the route follows the new order without a new screen (D-0204).
- **Map updated:** "The building map was updated. Try again in a moment." with "Try again", while the app fetches the new map.

### 5.4 Guidance (one screen, several states)
The camera fills the screen. A floating glass sheet, inset 10 dp from the edges, holds the instruction beside a direction tile (the turn, straight, stairs or lift icon on teal; a tick on amber at arrival), the destination with its distance, and three equal buttons: Pause, Steps and End (End filled). The status chip is a glass pill with the floor bars. The sheet takes at most about a third of the screen and scrolls.

```
+--------------------------------------+
| [status chip]          [minimap]     |
|                                      |
|            camera view               |
|        (AR content when allowed)     |
|                                      |
|--------------------------------------|
|  Turn right in 12 m                  |
|  Library printer . 48 m              |
|  [ Pause ]  [ Steps ]  [ End ]       |
+--------------------------------------+
```

The status chip and the main instruction change with the guidance state (section 6).

### 5.5 Camera prompt (overlay on guidance)
- An arrow at the screen edge points to the target direction, with a short label: "the sign above the door".
- A ring fills as the phone turns toward the target; a haptic tick and a soft sound when aligned.
- After 300 ms aligned: "Hold still" for the high-resolution capture, then "Thanks".
- Always skippable ("Skip"). A prompt not followed within 10 s goes away, and the next one waits a few seconds.

After a lift ride the screen asks "Which floor did you get off at?" with one large button per floor the lift serves and "Not sure", and speaks the question. It stays at least 10 s, then goes away on an answer, after 30 s, or when the app is sure of the floor.

### 5.6 Arrival and verification
- Near the place: "Checking the library printer..." with a small camera viewfinder hint.
- Confirmed: "You have arrived. The printer is here." with "Works" and "Does not work" buttons.
- Failed: "The counter looks closed. Next: vending machine, 40 m." The route updates without a new screen. At the last place of the plan the note stays and ends with "No other place in the plan. The help desk can help."
- Unsure, or no answer from the server: one question with Yes and No, such as "Is the counter open?" (a room) or "Is the water dispenser here?" (any other place). Yes counts as "Works", No as "Does not work". The question is spoken in voice mode.
- A room asked for by name is not checked: the person reads the door plate.
- Each "Works" or "Does not work" (and each Yes or No) at a place of a need's plan also goes to the server, without anything that identifies the phone, so places that keep failing show up in Map Studio (docs/06 §2.6b).

### 5.6a Thank-you card and feedback page
When live guidance ends at the destination ("Works", or "Does not work" at the last place), the feedback page opens by itself at most once a day. On other arrivals a thank-you card opens instead of Home: "You have arrived at CR 506" and "Thank you for using BeliefNav." with **Done**, or, when no place of the plan worked, "Sorry, no place in the plan worked out" and "The help desk can help." with **Go to the help desk** and **Done**. Under them a small link, "Help us improve this map", opens the feedback page; it is hidden while Settings, Privacy, "Ask for feedback after arrival" is off.

The feedback page asks first: "Help improve this map?" with "Four quick questions; answer as many as you like. No photos and nothing that identifies this phone are sent; answers are kept for 90 days." The buttons are "Yes, share", "Not now" and "Don't ask again". Only after "Yes, share" come the questions:
1. "How easy was it to find your way?" and 2. "How clear were the directions?", each with five buttons from 1 (poor) to 5 (great); TalkBack reads each as "Rating 4 of 5" with its question.
3. "Was anything different from the app?" with tick boxes "A place moved or closed", "A path or door was blocked", "A name or sign was wrong" and "No, all as shown"; ticking "No" clears the others. These answers feed Map Studio (section 13).
4. "Anything else to improve?", a text field of at most 280 characters.

"Send" needs at least one answer; "Skip" leaves. A short "Thank you" follows, then Home. During the home rehearsal the page shows but sends nothing, since the rehearsal's answers are simulated. "Don't ask again" turns the Settings switch off.

### 5.7 Settings
Mobility (walking, avoid stairs; wheelchair shown as coming soon), vision (larger text and spoken guidance, high contrast), voice (speed, on or off), haptics, units (metres), privacy (what is sent, what is kept, and "Ask for feedback after arrival"), about (version, map version, licences). Developer menu after seven taps on the version.

### 5.8 Capture mode (operators)
Large tap targets for **Floor number**, **Stairs start**, **Stairs end**, **Lift door**, **Entrance**, **Point of interest** (with voice note). A live strip shows tracking state, recording time, frames per second, storage left and phone temperature. A **Verification frames** panel (map-maker app) labels frames for the arrival check: pick a place of the installed map and a question (Open? There? Working? Free seat?), point the camera, tap Yes or No; each tap keeps that frame, and the panel counts the yes and no frames kept. A clear "tracking lost: walk back slowly" banner. End of session shows a summary (duration, drops, floors tagged).

### 5.9 Study mode (experimenters)
Consent screen, participant ID entry, condition chosen and locked by the experimenter, task start and stop buttons, export. Participants never see condition names.

---

## 6. Guidance states

Each state from `ARCHITECTURE.md §10` has a fixed presentation.

| State | Status chip | Main instruction | AR content | Sound | Haptic | TalkBack announcement |
|---|---|---|---|---|---|---|
| Locating | grey, "Finding where you are" | "Hold the phone up and look along the corridor" | none | none | none | "Finding where you are" |
| Ambiguous | amber, "Floor 2 or 3?" | the prefix or the prompt | none | none | none | "Not sure yet. Floor 2 or 3" |
| Prompting | amber | "Point the camera at the sign on your left" | edge arrow, alignment ring | soft tick when aligned | tick when aligned | "Turn left until you feel a tick" |
| Robust guide | amber | "Walk straight about 15 m" | chevrons on the floor, anchored to you | short cue at start | one pulse | "Walk straight about 15 metres. This is right on either floor" |
| Committed | teal, "Floor 3" with a check icon | next turn and distance | ribbon, turn arrow, distance label | turn cue before turns | double pulse before turns | "Floor 3. Turn right in 12 metres" |
| Re-aligning | teal outline, "Adjusting" | keep the last instruction | ribbon fades, then returns | none | none | "Adjusting the arrows" |
| Verifying | teal | "Checking the printer" | target highlight | none | none | "Checking whether the printer is here" |
| Arrived | teal | "You have arrived" | none | arrival chime | long pulse | "You have arrived at the library printer" |
| Degraded | grey, "Offline" | last instruction with "Limited" note | ribbon only if committed before | none | none | "Offline. Guidance is limited" |

Rules: the chip never says "error" for uncertainty; amber means "not sure yet", not "danger".

---

## 7. AR overlay rules

| Element | Default | Low-vision mode |
|---|---|---|
| Route ribbon | 0.35 m wide, 5 cm above the floor, arrows every 2 m, fades beyond 25 m; teal with a white edge so it reads on any floor colour | 0.5 m wide, yellow with a black edge |
| Turn arrow | at the next decision node, 0.6 m tall | 0.9 m tall |
| Distance label | billboard text with a dark rounded backing | larger text, high contrast |
| Uncertainty | ribbon width and opacity follow the committed position error | same |
| Prefix cue (ambiguous) | white chevrons anchored to the user's AR frame, never world-locked | yellow chevrons |
| Prompt indicator | edge arrow and label, alignment ring | larger arrow, spoken direction |
| Through-wall hint | dashed, at most 3 m, only when depth is on | same |

AR is drawn only in the **Committed** state (world-locked) or as user-anchored cues in **Ambiguous** and **Robust guide**. Corrections are rate-limited; large ones use the Re-aligning state.

---

## 8. Writing for the interface

- **Short and concrete.** "Turn right in 12 m", not "In approximately twelve metres, please make a right turn."
- **Say what to do, then why** (only if the why helps): "Point the camera at the sign on your left. It tells me the floor."
- **Uncertainty in everyday words.** "Not sure yet: floor 2 or 3." "One of these should work." "Likely", "Possible", "Unlikely".
- **Distances:** under 20 m to the nearest metre, then to the nearest 5 m. Spoken as "about 15 metres".
- **No blame.** "I could not see enough. Try pointing at a door sign." not "Localization failed."
- **No technical terms**, no percentages on main screens, no exclamation marks.
- **Strings in resources only**, full sentences per string (no concatenation), plurals with Android quantity strings, so translation is possible later (D-0021).

---

## 9. Accessibility modes

General requirements in every mode: TalkBack labels on every control, logical focus order, live-region announcements for state changes, 48 dp targets, contrast at least 4.5:1 for text (the themes above exceed it), no information by colour alone, captions for every sound cue, and everything usable at 200 percent font scale.

### 9.1 Low-vision mode
- High-contrast theme, 22 sp base text, 56 dp targets, 32 dp icons.
- **Audio first:** every instruction, prompt and state change is spoken; earcons for "turn now", "aligned" and "arrived". Speech rate adjustable.
- **Stronger haptics** with distinct patterns (section 10).
- **Read the sign:** a button that reads aloud the text the camera currently sees (on-device OCR): the newest sign the phone read within the last 3 seconds, or a hint to point the camera at the sign.
- AR elements drawn larger and in yellow on black edges (section 7).
- Need input by voice is offered first.
- The minimap is hidden by default (it is not useful at low vision); a spoken "Where am I?" button gives floor, nearby room and next instruction.

### 9.2 Wheelchair and step-free mode
The MVP ships step-free routing ("I avoid stairs"); the wheelchair mode below follows the MVP and the app lists it as coming soon (D-0112).
- **Routing:** stairs removed; lifts and ramps preferred; corridors narrower than the configured width and doors flagged inaccessible are avoided; accessible restrooms and step-free entrances ranked higher in need results.
- **Glance first, hands free:** voice and haptic cues carry the route; AR is optional. The app works with the phone held low or mounted on the chair; the "raise the phone" hints are replaced by "point the phone forward".
- **Prompts** use a wheelchair effort model: turning the chair costs more time than turning a phone, so prompts prefer small angles and walking-free actions.
- **Lift guidance:** "Take the lift to floor 2" with the lift's location; the one-tap floor question after a ride is shown with large buttons.
- **Camera height:** the map is scanned at chest height; a seated-height pass must be tested before the mode ships, so localization works from a lower viewpoint.

### 9.3 Combining modes
Both modes can be on at once. Mode choices are stored locally and never sent to the server, except the routing constraint (`step_free`) attached to need and route requests.

---

## 10. Sound and haptics vocabulary

| Event | Sound | Haptic pattern |
|---|---|---|
| Turn coming (about 5 m) | two rising notes | two short pulses |
| Turn now | one clear note | one long pulse |
| Prompt aligned | soft tick | one short tick |
| Wrong way / off route | low two-note fall | three short pulses |
| Arrived | three-note chime | one long pulse |
| Need result ready | soft pop | none |

Sounds are short (under 400 ms), distinct in pitch and rhythm, and always paired with speech in low-vision mode. Haptics use the Android `VibrationEffect` predefined effects where available.

---

## 11. Accessibility and UX checks per step

| When | Check |
|---|---|
| Step 4 | Accessibility Scanner on every screen; TalkBack walkthrough of the main flow; 200 percent font scale; three themes; team review of every screen (all four members) |
| Step 10 | Glance mode on real routes; phone-down test; low-vision mode with eyes covered on a known route (team only) |
| Step 14 | Sessions with low-vision and wheelchair users; fixes; final decision on a Kannada interface |

---

## 12. Kannada readiness
All strings live in `res/values/strings.xml`. A `values-kn` translation can be added without code changes. Layouts must allow longer text (Kannada strings are often longer), and the font must render Kannada script (Noto Sans Kannada ships with Android). The decision to ship it is taken in Step 14 (D-0021).

---

## 13. Map Studio

Map Studio is a desktop web app for reviewers, admins and annotators. It shares the colour tokens and the logo.

```
+------------------------------------------------------------------+
| (logo) Map Studio   Building: BMSCE block   Draft v13   [Publish] |
+---------------+----------------------------------+----------------+
| Floors        |                                  | Inspector      |
|  G 1 2 3 4    |     3D point cloud / 2D plan     |  Selected:     |
| Layers        |     with graph, rooms, objects   |  Room ISE-304  |
|  graph        |                                  |  name, aliases |
|  text anchors |                                  |  hours, access |
|  places       |                                  |  affordances   |
| Review queue  |                                  |  best view     |
|  23 to check  |                                  |  [Accept]      |
+---------------+----------------------------------+----------------+
```

- Left: floors, layers, the review queue. Centre: the 3D or 2D view. Right: the inspector for the selected item.
- The 3D view shows the floor's map points on a dark ground with the navigation graph in teal, kept visible through walls. Its tools: a ceiling cut (points kept up to 0.8 to 3.5 m above the floor, 2.2 m at first, so the corridors show from above), photo or height colours, depth shading that outlines walls and doors, and Save image (a PNG at twice the screen's pixels, for reports).
- The Feedback tab (every role, S14.8) shows one map version at a time: change flags first ("Check Drinking water, floor 5: 3 of 4 visitors said it does not work", "Re-scan near CR 506, floor 5: 15 of 30 position fixes failed"), then the arrival answers by place, the position fixes by area, the two rating means with their counts, how many visitors found each change ("A place moved or closed: 2; No, all as shown: 5"), and the reported changes and suggestions with their day and place.
- Keyboard first for fast review: `A` accept, `R` reject, `E` edit, `N` next, `G` toggle graph, `1` to `9` switch floors.
- Every edit goes into a draft; the header shows draft or published, and Publish shows a diff first.
- Same principles: plain words, no colour-only meaning, 4.5:1 contrast, works at 200 percent browser zoom.
