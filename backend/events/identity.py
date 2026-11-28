import hashlib
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied
from django.db.models import Exists, F, OuterRef
from django.views.decorators.debug import sensitive_variables

from .models import PersonalCredential
from .seats import activities_with_seat_totals


_SESSION_KEY = "participant_credential_id"


@dataclass(frozen=True)
class ParticipantSession:
    activity_id: int
    participant_id: int


@sensitive_variables("token")
def credential_digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _current_credentials(activity_id):
    newer = PersonalCredential.objects.filter(
        participant_id=OuterRef("participant_id"), pk__gt=OuterRef("pk")
    )
    published = activities_with_seat_totals().filter(
        pk=activity_id, seat_count=F("capacity"), last_seat=F("capacity")
    )
    return PersonalCredential.objects.filter(
        ~Exists(newer), Exists(published), participant__activity_id=activity_id
    )


@sensitive_variables("token")
def start_participant_session(request, *, activity_id, token):
    match = (
        _current_credentials(activity_id)
        .filter(token_digest=credential_digest(token))
        .values_list("pk", "participant_id")
        .first()
    )
    if match is None:
        return None

    credential_id, participant_id = match
    request.session.cycle_key()
    request.session[_SESSION_KEY] = credential_id
    return ParticipantSession(activity_id=activity_id, participant_id=participant_id)


def require_participant_session(request, *, activity_id, participant_id=None, reload_session=False):
    """Read the current student identity for this activity or raise PermissionDenied."""
    session_data = request.session.load() if reload_session else request.session
    credential_id = session_data.get(_SESSION_KEY)
    if credential_id is not None:
        credentials = _current_credentials(activity_id).filter(pk=credential_id)
        if participant_id is not None:
            credentials = credentials.filter(participant_id=participant_id)
        match = credentials.values_list("participant__activity_id", "participant_id").first()
        if match is not None:
            return ParticipantSession(*match)
    raise PermissionDenied("请使用本场本人的有效个人凭证进入。")


def end_participant_session(request):
    request.session.pop(_SESSION_KEY, None)
    request.session.cycle_key()
