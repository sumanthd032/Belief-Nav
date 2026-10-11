"""Study sessions: what study mode writes next to its event log (docs/06
§6.6, UX.md 5.9).

A study session is a folder ``study_<session_id>/`` holding ``study.json``
(``StudySession``) and ``events.jsonl`` (the event log, mode ``STUDY``).
Participant IDs are random codes; the code-to-person sheet is paper only
(PRIVACY.md). Study mode is completed in Step 14.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, Field

from beliefnav_core.schemas.common import Id, Schema, SchemaVersion

# Own version, as for capture sessions (D-0069).
STUDY_SCHEMA_VERSION = "1.0.0"

ParticipantId = Annotated[str, Field(pattern=r"^P-[A-Z0-9]{4}$")]


class StudyCondition(StrEnum):
    """Locked by the experimenter; never shown to the participant."""

    BASELINE = "BASELINE"
    AR_ONLY = "AR_ONLY"
    FULL = "FULL"


class TaskOutcome(StrEnum):
    COMPLETED = "COMPLETED"
    GAVE_UP = "GAVE_UP"
    STOPPED = "STOPPED"


class Consent(Schema):
    text_version: Id
    given_at: AwareDatetime


class StudyTask(Schema):
    task_id: Id
    started_at: AwareDatetime
    t_start_ns: int
    ended_at: AwareDatetime | None = None
    t_end_ns: int | None = None
    outcome: TaskOutcome | None = None


class StudySession(Schema):
    schema_version: SchemaVersion
    session_id: Id
    participant_id: ParticipantId
    condition: StudyCondition
    consent: Consent
    device: str
    app_version: str
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    tasks: list[StudyTask]
