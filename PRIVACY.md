# Privacy and data handling

BeliefNav uses a camera inside a building where people work and study. This document says what data the system collects, where it goes, how long it is kept and who can see it. It applies to the app, the server, Map Studio, the datasets and every experiment. Approvals and ethics review are arranged by the team when Steps 6 and 14 need them (D-0028); this file is the technical side.

---

## 1. Principles
1. **Collect the minimum.** Only what a feature or a stated experiment needs.
2. **Nothing kept by default.** Query images are processed in memory and dropped (D-0014).
3. **Consent before keeping.** Images, recordings and personal logs are kept only in study mode or capture mode, with recorded consent.
4. **Local first.** On-device processing where possible (OCR, belief, decisions).
5. **No third-party AI services.** Every model runs on the project's own server. No provider API keys exist anywhere in the system.
6. **Blur before release.** Faces and screens are blurred in anything released.

## 2. What each part handles

| Part | Data | Stored? | Where, how long |
|---|---|---|---|
| App, user mode | Camera frames, ARCore poses, OCR text, Wi-Fi scan results (hashed BSSIDs), need text or speech (speech is recognised on the phone and never sent anywhere, D-0064) | No images. Anonymous counters only | Phone memory while running |
| App, study mode | Event log (belief states, prompts, plans, actions, timings), optional ARCore recording, participant code (random, such as P-7K2Q), locked condition, consent time and text version (`study.json`) | Yes, with consent; nothing is written before consent | Phone (`studies/` in the app folder) until exported, then the server's study folder until the study ends; pseudonymized |
| App, capture mode, verification frames (D-0202) | The frame of each Yes or No tap with its place and question; team members only in view | Yes, as experiment data for the arrival verifier (S12.5) | Phone `sessions/`, then the laptop and server `$BELIEFNAV_DATA/sessions/`; kept with the experiment like study data, not deleted with the mapping sessions |
| App, capture mode | Images or MP4, poses, IMU, Wi-Fi (BSSIDs), depth, operator annotations | Yes | Phone, then laptop archive disk and server `$BELIEFNAV_DATA/sessions/`; deleted from the server after the map version is checked (`docs/11 §2.6`) |
| Server, online API | Query JPEGs, OCR strings, need text, request metadata | Images: no (unless the request carries a study consent flag). Request log without images: yes | Server request log, rotated after 90 days unless part of an experiment |
| App and server, feedback (S14.8, D-0221) | Arrival answers ("Works" or "Does not work" at a place of a need's plan: place, question kind, answer); a survey only after the person agrees on the feedback page (two ratings, which of three kinds of change was seen, one suggestion of at most 280 characters, the destination); counts of localization queries and failures per map area | Yes, without the device, its key, the time of day or any image; only the UTC day is kept. Settings, "Ask for feedback after arrival", stops the page and hides its link | `$BELIEFNAV_DATA/feedback/<building_id>/` on the server, deleted after 90 days; read in Map Studio by signed-in accounts |
| Server, map store | Keyframes, features, 3D points, text anchors, place graph | Yes | `$BELIEFNAV_DATA/maps/`, current and previous versions |
| Map Studio | Reviewer edits, user accounts, annotations | Yes | Server database |
| Speech input | Audio | No | Android `SpeechRecognizer`, on-device where available |
| ARCore (Google Play Services for AR) | Camera frames and motion sensors, processed by Google's ARCore service on the phone | Governed by Google's Privacy Policy; the About screen says so, as ARCore's terms require | Google |
| App, diagnostics | Capability report: phone model, Android and ARCore versions, camera modes, frame rates, intrinsics, thermal state | Yes, a JSON file with no images and no personal data | Phone app folder `reports/`, copied to `$BELIEFNAV_DATA/device/` |
| App, device tests (T1, T3) | Text read from signs by ML Kit on the phone, frame rates, heat, battery and memory | Yes, JSON reports with no images; ML Kit's terms let Google collect API usage metrics, never the images | Phone app folder `reports/`, copied to `$BELIEFNAV_DATA/device/` |
| App, live localization test (S10.1) | Per request: the ARCore camera pose, intrinsics, image size and the server's answer (map poses, floors, scores, timings); the map bundle download | Yes, a JSON report with no images; the query images go to the server in memory only and are dropped there | Phone app folder `reports/`, copied to `$BELIEFNAV_DATA/device/` |
| App, live guidance with "Save guidance event logs" on (Developer, team phones only) | The engine's input and output: ARCore camera poses about 8 times a second, request metadata and the server's answers, text read from signs on the phone (ML Kit), user actions, belief summaries and decisions; also during the home rehearsal, whose answers are simulated | Yes, JSON-lines event logs with no images; the switch is off by default and only the Developer menu shows it | Phone app folder `reports/`, copied to `$BELIEFNAV_DATA/device/` |
| App, live guidance with "Record camera images during guidance" on (Developer, D-0183) | A capture session as in capture mode: camera images (5 per second), poses, IMU, Wi-Fi (BSSIDs), device samples; for the S10.7 registration walk | Yes; the switch is off whenever the app starts, and is used only on the team phone with team members as the only people in view | Phone `sessions/`, then the laptop and server `$BELIEFNAV_DATA/sessions/`, kept like capture sessions |

## 3. Rules for code
- The server never writes a query image to disk unless `study_mode && consent` is true for that request (`CONTRIBUTING.md` rule 7). Uploads are capped at `ApiConfig.max_upload_bytes` (2 MB) and held in memory up to that cap, so the web framework never spools an image to a temporary file; larger requests and requests without a length are refused.
- BSSIDs are hashed with a per-building salt before they leave the phone in user mode.
- Off the campus Wi-Fi the phone's calls go through a Cloudflare quick tunnel (D-0227). Cloudflare ends the TLS at its edge, so query images, need text and the device key pass through Cloudflare's servers on their way to ours; Cloudflare carries them and runs no model on them (principle 5 holds). On the campus Wi-Fi no third party sits on the path. Map Studio is not served through the tunnel.
- Logs never contain raw images, names, phone numbers or email addresses. Participant IDs are random codes; the code-to-person sheet is paper only.
- Secrets (API keys, tokens, certificates) live in `.env` files or the system keyring on the machine that needs them, never in git. The pre-commit hook blocks common key patterns.
- The phone authenticates with a per-device API key, typed in once on the phone and kept only encrypted with an AES key held in the Android Keystore, in private app storage; it is never logged, shown again or built into the APK (D-0173). Map Studio users with personal accounts. Studio passwords are kept only as salted scrypt hashes in `~/.config/beliefnav/studio-accounts.json` (mode 600); one-time passwords are written once to a mode-600 file on the server and changed at first sign-in; sign-in tokens are held in memory only (D-0133). After 5 failed sign-ins within 15 minutes for one user name or one client address, sign-in is refused for 15 minutes (HTTP 429) and logged; admin and mapmaker accounts, which edit and publish, sign in and work only on the server itself (Chrome Remote Desktop), while reviewers may also use a laptop on the campus Wi-Fi (D-0163). From the Wi-Fi an admin or mapmaker name is refused before its password is checked, with the same answer whatever the password, and the try counts against the address only, so it cannot lock the account on the server (D-0171).
- Room labels name the staff on each door plate. Their designation, qualification and areas of expertise come from the college's public faculty pages (`$BELIEFNAV_DATA/building/<building_id>/faculty_<date>.json`, with the source URLs). No e-mail addresses, phone numbers or photographs of staff are stored in the map (D-0140).

## 4. Scanning days
- Scan with the college's permission, in public and common areas.
- Post notices on scanning days.
- Avoid scanning people's screens and faces where possible; blur later anyway.

## 5. Datasets (BMSCE-MF, NeedQA-BMSCE)
- Release only with the college's written permission.
- Automatic face and screen blurring plus manual spot checks before release.
- Fallbacks if image release is not allowed: restricted access under a data-use agreement, or release of poses, features, annotations and blurred keyframes only.
- Need texts are checked for personal information before release.

## 6. User study and formative study
- Informed consent and the right to withdraw at any time, with deletion of that person's data.
- Pseudonymized logs; questionnaires stored without names.
- Compliance with India's Digital Personal Data Protection Act 2023 for personal data.
- Approvals and the consent package are arranged by the team (D-0028).

## 7. Data deletion
- Raw sessions: deleted from the server after the map version is built and checked; kept on the archive disk until the dataset release, then deleted unless released.
- Test sessions recorded outside the college (the Step 4 sessions recorded at a teammate's home): only in `$BELIEFNAV_DATA/sessions/` on the server for pipeline tests, never shared, and deleted from the server when Step 7 closes (D-0094).
- Feedback records and localization counts: whole day files deleted by the server after 90 days (`FeedbackConfig.retention_days`, D-0221). A suggestion that names a person is deleted by hand from its day file.
- Study data: kept until the paper's analysis is final and the artifact is published, then reduced to what the release needs.
- On request from a participant: delete their records within one week and note the deletion (without personal details) in the study log.
