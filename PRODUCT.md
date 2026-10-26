# BeliefNav: Product

This page describes BeliefNav as a product: who buys it, what they get, how we deliver it, how it earns money, and what the capstone MVP must show. The capstone (Steps 0 to 14 of `STEPS.md`) builds the MVP: two floors of the PJ block at BMSCE, delivered as option A of section 4. The full product is built after the capstone presentation. The research contributions (`docs/03`) belong to the paper, which is secondary; they are not the product's selling points.

---

## 1. The product in one paragraph
BeliefNav is indoor navigation for large buildings, on the visitor's own phone. A visitor opens the app, types or says what they need or where they want to go, and follows arrows drawn over the camera view to the right room, counter or service, across floors. The building needs no hardware: our team maps it once by walking through it with a phone. The app never sends a visitor to the wrong floor. When it is unsure, it says so and asks for one look at a nearby sign.

## 2. Customers
The buyer is the owner or administration of a large indoor space (facility manager, IT head, operations or marketing). The user is the visitor, who pays nothing.

| Segment | Who walks around lost | What they look for | What the owner gains |
|---|---|---|---|
| Colleges | New students, parents, guests on admission and exam days, visiting faculty | Classrooms, labs, department offices, faculty cabins, exam halls, printing, canteen | Fewer lost visitors, smoother admission and event days, a modern campus |
| Hospitals | Patients and attendants, often worried, elderly or unwell | Outpatient counters, departments, labs, pharmacy, billing, wards, restrooms, step-free routes | Fewer missed appointments and help-desk queues, better accessibility, staff time saved |
| Malls | Shoppers | Stores, food court, restrooms, ATMs, the right parking level | More footfall for tenants, a better visit |
| Airports | Travellers under time pressure | Check-in, security, gates, lounges, restrooms, food, baggage | On-time boarding, shorter queues at information desks, accessibility |

These spaces share the conditions where simple indoor navigation fails: many floors that look alike, large open areas, crowds, and visitors who have never been there before.

## 3. How a customer gets BeliefNav
1. **Enquiry and site survey.** Floors, area, sensitive zones (for example intensive care units or airport security areas), Wi-Fi coverage. We send a quote.
2. **Agreement.** Written permission to scan, the areas included, and the data terms.
3. **Mapping visit.** Our map makers walk every public floor with the map-maker app (capture mode), preferably outside busy hours.
4. **Map building.** Our servers build the 3D map, read the room plates, lay out the walking routes and produce a quality report.
5. **Review with the customer.** In Map Studio the customer checks names, departments, opening hours and accessibility notes, and hides what visitors should not see.
6. **Launch.** The building goes live in the app. QR posters at entrances and help desks tell visitors how to start.
7. **Maintenance.** Map updates when the building changes, guided by the change flags and visitor feedback in Map Studio; content updates, app updates, hosting and support.

The time and cost of steps 3 to 5 are measured on the PJ block in Steps 6 and 7. They set the price.

## 4. How the app reaches visitors
Both ways are built from one code base and use the same map bundles and server.

| | A. One BeliefNav app with location codes | B. A branded app per customer |
|---|---|---|
| What the visitor does | Installs BeliefNav once, then scans the building's QR poster or types its code. The app downloads that building's map (one bundle of at most 25 MB) | Installs the customer's own app, for example a college's navigator |
| Branding | The customer's name, logo and colours inside the app once the building is loaded | Everything is the customer's: name, icon, store listing |
| For us | One app to publish and maintain | One store listing per customer, each release reviewed per app |
| Suits | Most customers, events, smaller sites | Exclusive customers that want their own brand; later an SDK inside an app they already have |

Both options are offered. Option A is the standard; option B is for exclusive customers, at a higher price. The MVP uses option A. A location code points to a building's `building_id` and its current map version. The map store and client bundles are already organised per building and per version (`docs/08 §9`), and a visitor can keep several buildings on the phone and switch between them.

## 5. How it earns money
- **Map-making fee**, once per building, by area and number of floors.
- **Yearly fee** for hosting, app maintenance, map and content updates within an agreed limit, and support.
- **Extras:** remapping after a renovation, a branded app (option B), integrations with the customer's systems.
- **Free for visitors.**

Price levels are set from the PJ block measurements: map-maker hours per 1,000 m², server cost per building, and expected support load.

## 6. What we tell customers
- Works on visitors' own phones. Android first; iPhone after the capstone.
- No beacons, no wiring, nothing installed. Setup is a walk-through by our team.
- Never sends a visitor to the wrong floor. When it is unsure, it asks for one look at a sign.
- Visitors can say what they need ("I need the pharmacy") or type a room, department or person.
- Checks on arrival. If the counter is closed, it guides the visitor to the next option.
- Accessible: screen reader support, spoken guidance, a large-text mode and step-free routes.
- Private: camera images are processed in memory and never stored (`PRIVACY.md`).

Evidence so far is in `EXPERIMENTS.md` (simulation and device tests). Building-scale numbers come from Step 6 onward and become the figures in sales material.

## 7. Competition
Approaches a customer may compare us with:

| Approach | How it works | Where BeliefNav differs |
|---|---|---|
| Beacon or Wi-Fi positioning platforms | Hardware installed and surveyed in the building, then kept running | Nothing installed; setup is a walk |
| Static indoor maps, directories and kiosks | A floor map or a screen at the entrance, with no live position | Live position and arrows on the visitor's own phone, across floors |
| Camera-based AR navigation | Visual positioning against a scanned map | Look-alike floors handled without guessing; needs as well as room names; arrival checks |
| Accessibility navigation apps | Audio guidance built for blind and low-vision users | One app for everyone, with accessibility modes built in |

Named competitors in each row, with their prices and coverage in India, are researched before the first pitch outside BMSCE.

## 8. What the capstone MVP shows
The MVP covers one college building: **floors 5 and 6 of the PJ block** at BMSCE (D-0099), mapped by us and delivered through option A. Two look-alike floors are enough to show the core promise (never the wrong floor) and the whole service. The capstone presentation shows it live:
1. A visitor scans the BMSCE code and the map of the two floors downloads.
2. Search by room or person, and by need.
3. AR guidance across floors, including the moment where the app is unsure and asks for one look at a sign.
4. The arrival check, and the switch to the next option when a place does not work.
5. The map-making service: a short capture, the map built on the server, a correction in Map Studio, and the new map version arriving on the phone.
6. One slide on the research contributions, which are for the paper.

## 9. Product changes to the MVP
Already in place: plain product language in the app's text (no research terms), per-building versioned map bundles, per-device API keys, privacy by design. The changes below are scheduled with the team as sub-tasks of the steps named.

| Area | Change | Step |
|---|---|---|
| Starting the app | A "Scan the QR code or enter the building code" screen before onboarding; it downloads and verifies the building's bundle. A list of saved buildings to switch between | Bundle side in Step 7 (S7.8); app in Step 10 |
| Branding | The building's name, logo and colours, delivered in its bundle, on Home and during guidance | Step 10 |
| Two apps from one code base | The visitor app, and a map-maker app (capture mode, diagnostics) for our staff only | Step 10 (Android build flavours) |
| Text | Onboarding, Home and the store listing written for visitors of any building; nothing specific to BMSCE in code | Steps 10 and 14 |
| Map Studio | A customer reviewer role, separate from our map makers | Step 8 |
| Server | Many buildings per server; codes issued per building; the map chosen by `building_id` | Steps 7 (S7.8) and 9 |
| Network | A public, login-protected address for the server, which any customer needs (D-0081) | Before Step 10 |

## 10. After the capstone
- Cloud hosting for many buildings, with the cost per building measured.
- Faster map making, with a target in map-maker hours per 1,000 m².
- Map updates in parts, without a full rescan.
- The iPhone app.
- A customer portal: content, opening hours, visitor analytics, update requests.
- Languages: Kannada and Hindi first.
- Company setup, contracts and data-protection paperwork under India's DPDP Act 2023.

## 11. Product risks
| Risk | Effect | Response |
|---|---|---|
| No permission to scan, especially in hospitals and airports | No map | Written agreement first; public areas only; the site's rules apply to our map makers |
| Glass atriums, open halls and crowds in malls and airports | Weaker camera positioning | Extra mapping passes; text and Wi-Fi evidence; measured in the first pilots |
| The building changes (shops, wards, counters) | Stale maps | Change flags in Map Studio from visitors' "Does not work" answers and from failed position fixes per area (S14.8), then Map Studio edits or a partial re-scan; the maintenance contract |
| Server cost per visitor | Lower margin | Measured in Step 9; more work moved onto the phone over time |
| A store listing per customer (option B) | Maintenance load | Option A by default |

## 12. Improvement ideas
Proposed on 2026-10-13; the team picks which ones to schedule. Claude's suggestion for the MVP: ideas 1, 2 and 3, with idea 5 started at once.

| # | Idea | Why it matters | Effort | When |
|---|---|---|---|---|
| 1 | QR codes with the destination filled in: "scan to be guided to Ward 7" on an appointment slip, an admission letter or a reception sign | Visitors skip searching; for hospitals the token slip guides the patient | Small: one link format, the app opens it | MVP |
| 2 | A plain map and step list besides AR, and a pocket mode that vibrates at turns | Many visitors will not hold a phone up while walking (elderly, crowds, safety); less camera time also eases the A56's heat | Medium: same positioning, new screens | MVP |
| 3 | Coverage feedback in the map-maker app: covered and weak corridors shown live, before leaving the building | Mapping visits are the main cost, and a missed corridor means another trip | Small to medium | MVP, helps Step 6 |
| 4 | Insights for owners: top searches and needs nobody could meet, aggregated, with no personal data | A reason to keep paying every year, from data only the need search collects | Small: server logs and one report | MVP or soon after |
| 5 | A baseline at BMSCE before launch: direction questions at the help desk on an admission or event day, and the time visitors take to find rooms | Gives the first case study ("direction questions fell by X%") | People work, with the formative study in Step 6 | Now |
| 6 | Entry without installing: the QR opens a light web page with a 2D route and a link to the app for AR | One-time hospital and airport visitors often do not install apps | Medium | After the capstone |
| 7 | Positioning on the phone from the image fingerprints already in the bundle | Lower server cost per visitor; works in basements and lift lobbies without a network | Large | After the capstone |
| 8 | Kannada and Hindi | Essential for hospitals | Medium | After the capstone, early |
| 9 | An owner portal for live changes: closures, new hours | Keeps arrival checks right; the owner keeps the content current | Medium | After the capstone |
| 10 | Campuses with several buildings: outdoor routes between blocks and from parking, handing over to Google Maps outdoors | Colleges and hospitals are often campuses | Medium | After the capstone |
| 11 | Integrations for option B customers: hospital appointment systems that open the app with the destination, airport gate changes that reroute | Premium value for exclusive customers | Large | After the capstone |

Two things the product does not do: it is not marketed for emergencies or evacuation (a wrong route in a fire is a serious liability; the nearest exit may be shown as information only), and sales material quotes no accuracy figures until the building tests have measured them.

## 13. Open decisions
- Which improvement ideas of section 12 join the MVP.
- Price levels.
- The first customer after BMSCE.
- When the iPhone app comes.
- The product and company name: BeliefNav, or a new one.

## 14. Research and the paper
The research contributions C1 to C4 (`docs/03`, `PROJECT.md` §8; C5 is not pursued, D-0214) are reported in the capstone report; no paper venue is chosen (D-0219). In the capstone presentation they take one slide. They explain why the product works in look-alike buildings, but customers buy the outcomes in section 6.
