"""Example payloads for every contract (written to ``fixtures/payloads``).

Each model has at least one example, and optional fields appear in at least
one example so that the Kotlin models are exercised on them too. All values
are fixed: the files only change when the contracts change.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

from beliefnav_core import frames as fr
from beliefnav_core.config import PHONE_COMPONENTS
from beliefnav_core.schemas import api, belief, capture, eventlog, maps, study
from beliefnav_core.schemas.common import SCHEMA_VERSION, Schema

IST = timezone(timedelta(hours=5, minutes=30))
CREATED = datetime(2026, 10, 11, 9, 30, tzinfo=UTC)
BUILDING = "bmsce_ise"
VERSION = "bmsce_ise-v0.1-0f3a9c21"
SHA_A = "a" * 64
SHA_B = "0123456789abcdef" * 4
REQ_1 = UUID("6f1c2d3e-4a5b-4c6d-8e7f-001122334455")
REQ_2 = UUID("6f1c2d3e-4a5b-4c6d-8e7f-001122334456")
REQ_3 = UUID("6f1c2d3e-4a5b-4c6d-8e7f-001122334457")
T0 = 1_000_000_000_000


def _flat(t) -> list[float]:
    return fr.to_row_major(t)


# A camera 1.4 m above the floor, turned 30 degrees, and its map pose under a
# 4-DoF alignment of (2.0, 0.0, -3.0, 0.5 rad).
T_A_CGL = fr.se3(fr.rot_y(0.52) @ fr.rot_x(-0.1), [1.2, 1.4, -0.8])
T_M_A = fr.pose4_to_matrix([2.0, 0.0, -3.0, 0.5])
T_M_CCV = fr.compose(T_M_A, T_A_CGL, fr.F4)
COV6 = [0.0] * 36
for i, v in enumerate([1e-4, 1e-4, 1e-4, 4e-4, 4e-4, 9e-4]):
    COV6[7 * i] = v
COV4 = [0.0] * 16
for i, v in enumerate([0.04, 0.01, 0.04, 0.003]):
    COV4[5 * i] = v

OCR = [
    api.OcrString(text="ISE-204", conf=0.93, box=[212.0, 140.0, 301.0, 171.0]),
    api.OcrString(text="EXIT", conf=0.88, box=[20.0, 30.0, 64.0, 50.0]),
]


def _localize_meta_full() -> api.LocalizeMeta:
    return api.LocalizeMeta(
        map_version=VERSION,
        device_id="a56-01",
        request_id=REQ_1,
        priority=api.Priority.ACTIVE,
        t_ns=T0 + 2_500_000_000,
        intrinsics=api.Intrinsics(fx=498.2, fy=498.6, cx=319.4, cy=240.9, w=640, h=480),
        T_A_Cgl=_flat(T_A_CGL),
        gravity_Cgl=list(fr.gravity_in_camera(T_A_CGL)),
        ocr=OCR,
        wifi=[
            api.WifiObservation(
                bssid_hash="9c1e7a", rssi=-61.0, freq=5180, age_ms=1200
            ),
            api.WifiObservation(
                bssid_hash="44f0b2", rssi=-78.0, freq=2437, age_ms=1200
            ),
        ],
        prior=api.LocalizePrior(floors=[2, 3], places=["F2-C-07", "F3-C-07"]),
        previous_request_id=REQ_2,
    )


def _localize_meta_minimal() -> api.LocalizeMeta:
    return api.LocalizeMeta(
        map_version=VERSION,
        device_id="a56-01",
        request_id=REQ_2,
        priority=api.Priority.NORMAL,
        t_ns=T0,
        intrinsics=api.Intrinsics(fx=498.2, fy=498.6, cx=319.4, cy=240.9, w=640, h=480),
        T_A_Cgl=_flat(fr.se3(fr.rot_y(0.0), [0.0, 1.4, 0.0])),
        gravity_Cgl=[0.0, -1.0, 0.0],
    )


def _hypothesis(
    floor: int, place: str, p: float, inliers: int
) -> api.LocalizeHypothesis:
    shift = fr.se3(fr.rot_y(0.0), [0.0, 3.6 * (floor - 2), 0.0])
    return api.LocalizeHypothesis(
        T_M_Ccv=_flat(fr.compose(shift, T_M_CCV)),
        cov6=COV6,
        floor=floor,
        place_node=place,
        inliers=inliers,
        inlier_ratio=round(inliers / 400, 4),
        retrieval_sim=0.81,
        alias_margin=0.02 if floor == 3 else -0.02,
        reproj_px=1.7,
        p_correct=p,
    )


def _localize_response() -> api.LocalizeResponse:
    return api.LocalizeResponse(
        request_id=REQ_1,
        map_version=VERSION,
        latency_ms=api.LocalizeLatency(
            retrieval=12.5, matching=41.0, pnp=14.2, total=88.4
        ),
        calibrator=api.FixCalibrator(
            p_correct_version="logistic-v1", prior_correct=0.746
        ),
        hypotheses=[
            _hypothesis(3, "F3-C-07", 0.62, 212),
            _hypothesis(2, "F2-C-07", 0.31, 187),
        ],
    )


def _localize_empty() -> api.LocalizeResponse:
    return api.LocalizeResponse(
        request_id=REQ_2,
        map_version=VERSION,
        latency_ms=api.LocalizeLatency(
            retrieval=11.0, matching=60.3, pnp=0.0, total=93.1
        ),
        hypotheses=[],
        reason=api.EmptyReason.LOW_TEXTURE,
    )


def _need_request() -> api.NeedRequest:
    return api.NeedRequest(
        request_id=REQ_3,
        session_id="s-20261011-01",
        map_version=VERSION,
        text="I need to print my assignment",
        time_local=datetime(2026, 10, 12, 10, 15, tzinfo=IST),
        belief=[
            api.BeliefPlace(place_node="F3-C-07", floor=3, weight=0.66),
            api.BeliefPlace(place_node="F2-C-07", floor=2, weight=0.34),
        ],
        constraints=api.NeedConstraints(step_free=True),
        clarification_answer="black and white",
    )


def _need_ok() -> api.NeedResponse:
    return api.NeedResponse(
        request_id=REQ_3,
        status=api.NeedStatus.OK,
        candidates=[
            api.NeedCandidate(
                scene_node="F1-R-XEROX",
                name="Xerox counter",
                floor=1,
                s_semantic=0.94,
                a_avail=0.9,
                p_satisfy=0.846,
                explanation="Prints and photocopies; open until 17:00.",
                dist_m=48.5,
            ),
            api.NeedCandidate(
                scene_node="F2-R-LIB",
                name="Library",
                floor=2,
                s_semantic=0.71,
                a_avail=0.8,
                p_satisfy=0.568,
                explanation="Has a printer for students.",
                dist_m=22.0,
            ),
        ],
        conformal=api.ConformalInfo(
            alpha=0.1, qhat=0.42, set=["F1-R-XEROX", "F2-R-LIB"], need_class="basic"
        ),
        plan=api.NeedPlan(
            order=["F2-R-LIB", "F1-R-XEROX"], expected_cost_m=61.3, fallback="F0-R-HELP"
        ),
    )


def _need_clarify() -> api.NeedResponse:
    return api.NeedResponse(
        request_id=REQ_3,
        status=api.NeedStatus.CLARIFY,
        clarifying_question="Do you need colour printing?",
        options=["Yes, colour", "No, black and white"],
    )


def _verify_meta() -> api.VerifyMeta:
    return api.VerifyMeta(
        request_id=REQ_1,
        map_version=VERSION,
        scene_node="F1-R-XEROX",
        question_template=api.QuestionTemplate.OPEN,
        ocr=[api.OcrString(text="XEROX", conf=0.97, box=[100.0, 80.0, 220.0, 120.0])],
        prior=0.846,
    )


def _verify_response() -> api.VerifyResponse:
    return api.VerifyResponse(
        request_id=REQ_1,
        p_yes=0.91,
        answer=api.VerifyAnswer.YES,
        evidence="The shutter is up and a person is at the counter.",
        next=api.VerifyNext.ARRIVED,
        p_after=0.97,
    )


def _hyp(
    i: int, floor: int, place: str, w: float, mean: list[float]
) -> belief.Hypothesis:
    return belief.Hypothesis(
        id=i,
        comp=belief.Gaussian4(
            mean=belief.Pose4(tx=mean[0], ty=mean[1], tz=mean[2], yaw=mean[3]), cov=COV4
        ),
        weight=w,
        floor=floor,
        place_node=place,
        born_ts=T0,
        last_support_ts=T0 + 2_500_000_000,
        source=belief.HypothesisSource.SERVER,
    )


def _belief_ambiguous() -> belief.BeliefSummary:
    return belief.BeliefSummary(
        hypotheses=[
            _hyp(1, 3, "F3-C-07", 0.66, [2.0, 7.2, -3.0, 0.5]),
            _hyp(2, 2, "F2-C-07", 0.34, [2.0, 3.6, -3.0, 0.5]),
        ],
        entropy_bits=0.925,
        committed=False,
        integrity_flag=belief.IntegrityFlag.AMBIGUOUS,
    )


def _belief_committed() -> belief.BeliefSummary:
    return belief.BeliefSummary(
        hypotheses=[_hyp(1, 3, "F3-C-07", 0.99, [2.0, 7.2, -3.0, 0.5])],
        entropy_bits=0.081,
        committed=True,
        committed_id=1,
        integrity_flag=belief.IntegrityFlag.OK,
    )


def _nav_graph() -> maps.NavGraph:
    n = maps.NavNode
    e = maps.NavEdge
    return maps.NavGraph(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        floors=[2, 3],
        nodes=[
            n(
                id="F2-ST-A",
                floor=2,
                xyz=[10.0, 7.2, 0.0],
                kind=maps.NavNodeKind.STAIRS,
            ),
            n(
                id="F3-ST-A",
                floor=3,
                xyz=[12.0, 10.8, 0.0],
                kind=maps.NavNodeKind.STAIRS,
            ),
            n(
                id="F3-D-304",
                floor=3,
                xyz=[20.0, 10.8, 2.0],
                kind=maps.NavNodeKind.DOOR,
                scene_node="F3-R-304",
            ),
        ],
        edges=[
            e(
                id="E-ST-A",
                u="F2-ST-A",
                v="F3-ST-A",
                length_m=6.5,
                accessible=False,
                width_m=1.6,
                floor_change=1,
                kind=maps.EdgeKind.STAIRS,
                L_mean=0.35,
            ),
            e(
                id="E-F3-1",
                u="F3-ST-A",
                v="F3-D-304",
                length_m=8.2,
                bidirectional=True,
                accessible=True,
                width_m=2.4,
                floor_change=0,
                kind=maps.EdgeKind.WALK,
                L_mean=0.72,
            ),
        ],
    )


def _scene_graph() -> maps.SceneGraph:
    return maps.SceneGraph(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        nodes=[
            maps.SceneNode(
                id="F3",
                kind=maps.SceneKind.FLOOR,
                floor=3,
                xyz=[15.0, 10.8, 0.0],
                nav_node="F3-ST-A",
                label="Third floor",
                updated_at=CREATED,
            ),
            maps.SceneNode(
                id="F3-R-304",
                kind=maps.SceneKind.ROOM,
                parent="F3",
                floor=3,
                xyz=[22.0, 10.8, 4.0],
                extent=[6.0, 3.2, 5.0],
                nav_node="F3-D-304",
                label="ISE-304",
                aliases=["Room 304", "Seminar hall"],
                caption="A seminar room with a projector and about sixty chairs.",
                affordances=["lecture", "projector", "seating"],
                text_anchor_ids=["TA-0031"],
                class_hist={"chair": 58, "projector": 1},
                n_obs=143,
                best_view=maps.BestView(
                    keyframe_id="kf-001234", box=[40.0, 22.0, 600.0, 460.0]
                ),
                embedding_idx=17,
                knowledge=maps.Knowledge(
                    hours=[
                        maps.OpeningHours(
                            days=[1, 2, 3, 4, 5], open="08:30", close="17:30"
                        )
                    ],
                    timetable_id="ISE-304",
                    services=["projector"],
                    access=maps.Access.STAFF,
                    availability_prior=0.6,
                ),
                verified=True,
                verified_by="annotator-2",
                updated_at=CREATED,
            ),
        ],
    )


def _text_anchors() -> maps.TextAnchorSet:
    return maps.TextAnchorSet(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        anchors=[
            maps.TextAnchor(
                id="TA-0031",
                text_raw="ISE - 304",
                text_norm="ISE304",
                kind=maps.TextKind.ROOM_CODE,
                floor=3,
                xyz=[19.6, 12.6, 2.1],
                normal=[-1.0, 0.0, 0.0],
                n_obs=12,
                legibility_m=2.3,
                char_height_m=0.025,
                ocr_conf=0.95,
            )
        ],
    )


def _view_signatures() -> maps.ViewSignatureSet:
    return maps.ViewSignatureSet(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        descriptor_dim=4,
        signatures=[
            maps.ViewSignature(
                node="F3-C-07",
                bin=2,
                descriptor=[12, -7, 127, -128],
                localizability=0.83,
                alias_score=0.91,
                text_ids=["TA-0031"],
                n_points=412,
            ),
            maps.ViewSignature(
                node="F3-C-07",
                bin=3,
                descriptor=[0, 0, 5, -5],
                localizability=0.12,
                alias_score=0.97,
                n_points=35,
            ),
        ],
    )


def _floor_raster() -> maps.FloorRaster:
    return maps.FloorRaster(
        floor=3,
        width_px=800,
        height_px=600,
        metres_per_px=0.05,
        origin_x_m=-5.0,
        origin_z_m=-10.0,
        floor_y_m=10.8,
    )


def _public_places() -> maps.PublicPlaceSet:
    return maps.PublicPlaceSet(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        places=[
            maps.PublicPlace(
                scene_node="F1-R-XEROX",
                name="Xerox counter",
                aliases=["Printing", "Photocopy"],
                kind=maps.SceneKind.POI,
                categories=["printing"],
                floor=1,
                nav_node="F1-D-XEROX",
            )
        ],
    )


def _client_calibration() -> maps.ClientCalibration:
    return maps.ClientCalibration(
        schema_version=SCHEMA_VERSION,
        map_version=VERSION,
        calibrator_version="cal-2026-10-11",
        ocr_eps_read=0.05,
        ocr_eps_mis=0.01,
        wifi_tau_db=8.0,
        floor_answer_reliability=0.93,
    )


def _map_manifest() -> maps.MapManifest:
    return maps.MapManifest(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        created_at=CREATED,
        floors=[2, 3],
        files={"nav_graph.json": SHA_A, "text_anchors.json": SHA_B},
        models={"megaloc": SHA_B},
        calibrators={"fix_correctness": "cal-2026-10-11"},
    )


def _bundle_manifest() -> maps.BundleManifest:
    return maps.BundleManifest(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        created_at=CREATED,
        floors=[2, 3],
        files={"nav_graph.json": SHA_A, "view_signatures.bin": SHA_B},
        size_bytes=14_231_552,
    )


# Capture session (docs/08 §3)

SESSION_ID = "20261011T093000Z-SM-A566E"
IMAGE_K = api.Intrinsics(fx=1317.0, fy=1318.6, cx=972.8, cy=554.3, w=1920, h=1080)


def _capture_session(ended: bool) -> capture.CaptureSession:
    return capture.CaptureSession(
        schema_version=capture.CAPTURE_SCHEMA_VERSION,
        session_id=SESSION_ID,
        kind=capture.SessionKind.MAPPING,
        building=BUILDING,
        start_floor=5,
        device=capture.CaptureDevice(
            manufacturer="samsung",
            model="SM-A566E",
            android_release="16",
            sdk_int=36,
            build_id="BP4A.251205.006",
            soc="s5e8855",
        ),
        arcore_sdk="1.56.0",
        arcore_apk="1.56.262080393",
        app_version="0.1.0",
        camera=capture.CaptureCamera(
            cpu_image=capture.Size(width=1920, height=1080),
            texture=capture.Size(width=1920, height=1080),
            fps_min=30,
            fps_max=30,
        ),
        path=capture.CapturePath.JPEG,
        image_every_frames=6,
        jpeg_quality=90,
        depth=True,
        depth_every_frames=6,
        imu_rate_hz=200,
        clock_period_s=60.0,
        started_at=CREATED,
        ended_at=CREATED + timedelta(minutes=30) if ended else None,
        operator="SD" if ended else None,
    )


def _capture_frame(tracking: bool) -> capture.CaptureFrame:
    return capture.CaptureFrame(
        t_ns=T0,
        T_A_Cgl=_flat(T_A_CGL),
        tracking=capture.TrackingState.TRACKING
        if tracking
        else capture.TrackingState.PAUSED,
        failure=None if tracking else "INSUFFICIENT_FEATURES",
        image_intrinsics=IMAGE_K,
        texture_intrinsics=IMAGE_K,
        image=f"{T0}.jpg" if tracking else None,
        depth=str(T0) if tracking else None,
        # A depth image one camera frame older than the frame that read it.
        depth_t_ns=T0 - 33_333_333 if tracking else None,
    )


def _capture_summary() -> capture.CaptureSummary:
    return capture.CaptureSummary(
        session_id=SESSION_ID,
        duration_s=1800.0,
        frames=54_000,
        dropped_frames=3,
        max_gap_ms=71.2,
        monotonic=True,
        tracking_share=0.991,
        tracking_losses=2,
        longest_loss_s=1.8,
        images=9_004,
        skipped_images=0,
        depth_frames=9_000,
        imu_samples=1_080_000,
        imu_rates=capture.ImuRates(accel_hz=200.0, gyro_hz=200.0, mag_hz=100.0),
        wifi_scans=620,
        annotations=14,
        floors=[5, 6],
        clock_samples=31,
        max_thermal_status=2,
        gl_work_ms_p95=3.1,
        gl_work_ms_max=11.4,
        bytes=3_100_000_000,
    )


def _study_session(ended: bool) -> study.StudySession:
    task = study.StudyTask(
        task_id="T1-printer",
        started_at=CREATED + timedelta(minutes=5),
        t_start_ns=T0,
        ended_at=CREATED + timedelta(minutes=9) if ended else None,
        t_end_ns=T0 + 240_000_000_000 if ended else None,
        outcome=study.TaskOutcome.COMPLETED if ended else None,
    )
    return study.StudySession(
        schema_version=study.STUDY_SCHEMA_VERSION,
        session_id="20261011T093000Z-SM-A566E",
        participant_id="P-7K2Q",
        condition=study.StudyCondition.FULL,
        consent=study.Consent(
            text_version="draft-0", given_at=CREATED + timedelta(minutes=2)
        ),
        device="SM-A566E",
        app_version="0.1.0",
        started_at=CREATED,
        ended_at=CREATED + timedelta(minutes=30) if ended else None,
        tasks=[task],
    )


EXAMPLES: dict[tuple[str, str, str], Schema] = {
    ("api", "LocalizeMeta", "full"): _localize_meta_full(),
    ("api", "LocalizeMeta", "minimal"): _localize_meta_minimal(),
    ("api", "LocalizeResponse", "two_floors"): _localize_response(),
    ("api", "LocalizeResponse", "empty"): _localize_empty(),
    ("api", "NeedRequest", "printing"): _need_request(),
    ("api", "NeedResponse", "ok"): _need_ok(),
    ("api", "NeedResponse", "clarify"): _need_clarify(),
    ("api", "VerifyMeta", "open"): _verify_meta(),
    ("api", "VerifyResponse", "yes"): _verify_response(),
    ("api", "MapVersionConflict", "default"): api.MapVersionConflict(
        current_map_version=VERSION
    ),
    ("api", "HealthResponse", "ok"): api.HealthResponse(
        status=api.HealthStatus.OK,
        server_version="0.1.0",
        map_versions={BUILDING: VERSION},
        model_hashes={"megaloc": SHA_B},
        localization=[
            api.LocalizationHealth(
                building_id=BUILDING,
                map_version=VERSION,
                current=True,
                loaded=True,
                calibrated=True,
                p_correct_version="logistic-v1",
                cov_inflation=239.3,
            )
        ],
    ),
    ("api", "LocationCode", "pj"): api.LocationCode(
        code="PJBMSC", building_id=BUILDING, name="PJ block, BMSCE"
    ),
    ("api", "FeedbackRequest", "arrival"): api.FeedbackRequest(
        request_id=REQ_1,
        map_version=VERSION,
        kind=api.FeedbackKind.ARRIVAL,
        place="F5-W-01",
        question_template=api.QuestionTemplate.PRESENT,
        answer=api.ArrivalAnswer.DOES_NOT_WORK,
    ),
    ("api", "FeedbackRequest", "survey"): api.FeedbackRequest(
        request_id=REQ_2,
        map_version=VERSION,
        kind=api.FeedbackKind.SURVEY,
        place="F5-R-505",
        consent=True,
        ease_rating=4,
        directions_rating=5,
        changes=[api.BuildingChange.PLACE_MOVED_OR_CLOSED],
        suggestion="The water dispenser by 507 has moved to the stairs.",
    ),
    ("api", "BuildingInfo", "current"): api.BuildingInfo(
        building_id=BUILDING,
        map_version=VERSION,
        floors=[5, 6],
        bundle_bytes=2_400_000,
        bundle_sha256=SHA_B,
    ),
    ("capture", "CaptureSession", "started"): _capture_session(ended=False),
    ("capture", "CaptureSession", "ended"): _capture_session(ended=True),
    ("capture", "CaptureFrame", "tracking"): _capture_frame(tracking=True),
    ("capture", "CaptureFrame", "lost"): _capture_frame(tracking=False),
    ("capture", "WifiScan", "two_aps"): capture.WifiScan(
        t_boot_ns=T0 + 5_000_000_000,
        results=[
            capture.WifiResult(
                bssid="a4:5e:60:12:34:56",
                ssid_hash="3f2a9c0b11d4e5f6",
                rssi=-52,
                freq_mhz=5180,
                t_boot_ns=T0 + 4_900_000_000,
            ),
            capture.WifiResult(
                bssid="a4:5e:60:12:34:57",
                ssid_hash="3f2a9c0b11d4e5f6",
                rssi=-71,
                freq_mhz=2437,
                t_boot_ns=T0 + 4_800_000_000,
            ),
        ],
    ),
    ("capture", "Annotation", "floor"): capture.Annotation(
        t_ns=T0, kind=capture.AnnotationKind.FLOOR, floor=5
    ),
    ("capture", "Annotation", "poi"): capture.Annotation(
        t_ns=T0 + 1_000_000_000,
        kind=capture.AnnotationKind.POI,
        note="xerox counter",
        T_A_Cgl=_flat(T_A_CGL),
    ),
    ("capture", "Annotation", "verify"): capture.Annotation(
        t_ns=T0 + 2_000_000_000,
        kind=capture.AnnotationKind.VERIFY,
        note="Xerox counter",
        T_A_Cgl=_flat(T_A_CGL),
        place="F1-R-XEROX",
        question=api.QuestionTemplate.OPEN,
        answer=False,
    ),
    ("capture", "ClockSample", "with_arcore"): capture.ClockSample(
        boot_ns=T0 + 376_183_000_000_000, mono_ns=T0, arcore_ns=T0 - 33_000_000
    ),
    ("capture", "ClockSample", "start"): capture.ClockSample(
        boot_ns=T0 + 376_183_000_000_000, mono_ns=T0
    ),
    ("capture", "DeviceSample", "warm"): capture.DeviceSample(
        t_boot_ns=T0 + 600_000_000_000,
        thermal_status=2,
        headroom=0.93,
        battery_temp_c=38.1,
        battery_pct=59,
        charging=False,
        app_pss_mb=412.5,
    ),
    ("capture", "DeviceSample", "no_headroom"): capture.DeviceSample(
        t_boot_ns=T0,
        thermal_status=0,
        battery_temp_c=30.3,
        battery_pct=80,
        charging=True,
        app_pss_mb=250.0,
    ),
    ("capture", "CaptureSummary", "thirty_minutes"): _capture_summary(),
    ("study", "StudySession", "running"): _study_session(ended=False),
    ("study", "StudySession", "ended"): _study_session(ended=True),
    ("belief", "BeliefSummary", "ambiguous"): _belief_ambiguous(),
    ("belief", "BeliefSummary", "committed"): _belief_committed(),
    ("map", "NavGraph", "stairs"): _nav_graph(),
    ("map", "SceneGraph", "room"): _scene_graph(),
    ("map", "TextAnchorSet", "plate"): _text_anchors(),
    ("map", "ViewSignatureSet", "two_bins"): _view_signatures(),
    ("map", "FloorRaster", "floor3"): _floor_raster(),
    ("map", "PublicPlaceSet", "xerox"): _public_places(),
    ("map", "ClientCalibration", "default"): _client_calibration(),
    ("map", "MapManifest", "default"): _map_manifest(),
    ("map", "BundleManifest", "default"): _bundle_manifest(),
    ("map", "WifiFingerprintSet", "two_places"): maps.WifiFingerprintSet(
        schema_version=SCHEMA_VERSION,
        building_id=BUILDING,
        map_version=VERSION,
        fingerprints=[
            maps.PlaceFingerprint(
                place_node="F5-C-03",
                floor=5,
                aps=[
                    maps.ApStat(
                        bssid_hash="9c1e7a", mean_rssi=-52.0, sd_rssi=4.0, n=40
                    ),
                    maps.ApStat(
                        bssid_hash="44f0b2", mean_rssi=-71.5, sd_rssi=6.5, n=31
                    ),
                ],
            ),
            maps.PlaceFingerprint(
                place_node="F4-C-03",
                floor=4,
                aps=[
                    maps.ApStat(bssid_hash="77aa01", mean_rssi=-55.0, sd_rssi=5.0, n=38)
                ],
            ),
        ],
    ),
}


def _event_log() -> list[Schema]:
    ms = 1_000_000
    hashes = {name: cls().config_hash() for name, cls in PHONE_COMPONENTS.items()}
    return [
        eventlog.SessionStart(
            t_ns=T0,
            schema_version=SCHEMA_VERSION,
            session_id="s-20261011-01",
            mode=eventlog.SessionMode.SIMULATION,
            device="sim",
            app_version="0.1.0",
            map_version=VERSION,
            config_hashes=hashes,
            configs={
                "decision": {
                    "rate_hz": 2.0,
                    "disambiguate_entropy_bits": 0.5,
                    "verify_distance_m": 6.0,
                }
            },
        ),
        eventlog.ClockPairEvent(t_ns=T0, boot_ns=T0 + 3_600_000_000_000, mono_ns=T0),
        eventlog.GroundTruth(
            t_ns=T0,
            source=eventlog.TruthSource.SIMULATED,
            floor=3,
            place_node="F3-C-07",
            T_M_A=_flat(T_M_A),
        ),
        eventlog.TrackingChange(
            t_ns=T0 + 10 * ms, state=eventlog.TrackingState.TRACKING
        ),
        eventlog.ArPose(
            t_ns=T0 + 100 * ms,
            T_A_Cgl=_flat(T_A_CGL),
            tracking=eventlog.TrackingState.TRACKING,
        ),
        eventlog.OcrResult(
            t_ns=T0 + 400 * ms, frame_t_ns=T0 + 100 * ms, high_res=True, strings=OCR
        ),
        eventlog.LocalizeSent(
            t_ns=T0 + 450 * ms,
            request_id=REQ_1,
            priority=api.Priority.ACTIVE,
            frame_t_ns=T0 + 100 * ms,
            T_A_Cgl=_flat(T_A_CGL),
            high_res=True,
        ),
        eventlog.WifiScan(
            t_ns=T0 + 500 * ms,
            observations=[
                api.WifiObservation(
                    bssid_hash="9c1e7a", rssi=-61.0, freq=5180, age_ms=40
                )
            ],
        ),
        eventlog.LocalizeResult(
            t_ns=T0 + 700 * ms,
            request_id=REQ_1,
            http_status=200,
            rtt_ms=250.0,
            response=_localize_response(),
        ),
        eventlog.BeliefUpdate(t_ns=T0 + 701 * ms, summary=_belief_ambiguous()),
        eventlog.DecisionEvent(
            t_ns=T0 + 702 * ms,
            action=eventlog.DecisionAction.DISAMBIGUATE,
            state=eventlog.GuidanceState.PROMPTING,
            destination="F3-R-304",
            prompt=eventlog.PromptInfo(
                yaw_offset_deg=-90.0,
                expected_ig_bits=0.71,
                cost_s=2.5,
                label="the sign above the door",
            ),
            prefix=eventlog.PrefixInfo(
                steps=[eventlog.PrefixStep(turn_deg=0.0, distance_m=15.0)],
                length_m=15.0,
            ),
        ),
        eventlog.UserAction(
            t_ns=T0 + 900 * ms, action=eventlog.UserActionKind.PROMPT_ALIGNED
        ),
        eventlog.LocalizeResult(
            t_ns=T0 + 1200 * ms,
            request_id=REQ_2,
            http_status=409,
            rtt_ms=80.0,
            error="map_version_mismatch",
        ),
        eventlog.MotionEvent(
            t_ns=T0 + 30_000 * ms,
            kind=eventlog.MotionKind.STAIRS,
            start_t_ns=T0 + 12_000 * ms,
            end_t_ns=T0 + 29_000 * ms,
            dy_m=-3.55,
        ),
        eventlog.UserAction(
            t_ns=T0 + 31_000 * ms,
            action=eventlog.UserActionKind.FLOOR_ANSWER,
            value="2",
        ),
        eventlog.DecisionEvent(
            t_ns=T0 + 31_500 * ms,
            action=eventlog.DecisionAction.GUIDE,
            state=eventlog.GuidanceState.COMMITTED,
            destination="F3-R-304",
            route_length_m=42.5,
            committed_floor=3,
        ),
        eventlog.NeedPlanEvent(
            t_ns=T0 + 40_000 * ms, request=_need_request(), response=_need_ok()
        ),
        eventlog.VerifyOutcome(
            t_ns=T0 + 90_000 * ms, request=_verify_meta(), response=_verify_response()
        ),
        eventlog.SessionEnd(t_ns=T0 + 95_000 * ms, reason="arrived"),
    ]


EVENT_LOG: list[Schema] = _event_log()
