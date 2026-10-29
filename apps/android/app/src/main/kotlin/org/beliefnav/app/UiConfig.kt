package org.beliefnav.app

/** Every threshold of the app's presentation layer (CONTRIBUTING.md rule 3). */
data class UiConfig(
    /** Distances below this are shown to the metre, above it to [coarseStepM] (UX.md section 8). */
    val fineDistanceLimitM: Double = 20.0,
    val coarseStepM: Double = 5.0,
    /** Turns smaller than this read as "straight". */
    val straightMaxDeg: Double = 30.0,
    /** Turns larger than this read as "turn around". */
    val aroundMinDeg: Double = 135.0,
    /** A floor appears in the "Floor 4 or 5?" chip when its belief weight is at least this. */
    val chipFloorMinWeight: Double = 0.1,
    /** Satisfaction probability words of the results list (UX.md 5.3). */
    val likelyMin: Double = 0.6,
    val possibleMin: Double = 0.3,
    /** Demo walk playback speed (1 is real time). */
    val demoSpeed: Double = 1.0,
    /** Taps on the version number that unlock the developer menu (UX.md 5.7). */
    val developerTaps: Int = 7,
    /** "Where am I?" names the nearest place within this distance on the same floor (UX.md 9.1). */
    val nearbyPlaceMaxM: Double = 10.0,
    /** "Read the sign" speaks text the phone read at most this long ago. */
    val signFreshS: Double = 3.0,
    /** A failed arrival check's note stays this long while guidance goes on to the next place (UX.md 5.6). */
    val checkNoteS: Double = 8.0,
    /** The start screen's QR reader: one camera frame this often, scaled to this long side (D-0185). */
    val qrScanPeriodMs: Long = 300,
    val qrScanLongSide: Int = 960,
    /** "Thanks" stays this long after a camera prompt's capture (UX.md 5.5). */
    val promptThanksS: Double = 1.5,
    /** The live prompt state is republished when the turn left changes by this much, or the ring by [promptRingStep]. */
    val promptTurnStepDeg: Double = 1.0,
    val promptRingStep: Double = 0.02,
    /** The feedback card's suggestion (UX.md 5.6a): the server's FeedbackConfig.suggestion_max_chars. */
    val feedbackMaxChars: Int = 280,
    /** "Thank you" stays this long after the card is sent. */
    val feedbackThanksS: Double = 1.5,
)
