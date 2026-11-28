from dataclasses import dataclass, field
from secrets import token_urlsafe
from uuid import uuid4

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Subquery
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .forms import (
    ActivityPublishForm,
    IssueCredentialForm,
    ParticipantEntryForm,
    ParticipantSignupForm,
    ParticipantWithdrawalForm,
)
from .identity import (
    credential_digest,
    end_participant_session,
    require_participant_session,
    start_participant_session,
)
from .invitations import unreserved_waitlist
from .models import Activity, ActivityStaff, Participant, PersonalCredential, Registration, Seat
from .seats import active_holds, activities_with_seat_totals, current_registrations, lock_activity
from .signups import SignupError, submit_registration, withdraw_registration


def _organizer_roles(user_id):
    return ActivityStaff.objects.filter(
        user_id=user_id, user__is_active=True, role=ActivityStaff.Role.ORGANIZER
    )


@login_required
@require_safe
def organizer_activities(request):
    activities = Activity.objects.filter(
        pk__in=_organizer_roles(request.user.pk).values("activity_id")
    ).order_by("title", "pk")
    return render(request, "events/organizer_activities.html", {"activities": activities})


def _require_organizer(user_id, activity_id):
    if not _organizer_roles(user_id).filter(activity_id=activity_id).exists():
        raise PermissionDenied("仅本场活动负责人可以执行此操作。")


def _lock_organizer_activity(user_id, activity_id):
    try:
        activity = lock_activity(activity_id)
    except Activity.DoesNotExist as error:
        raise Http404 from error
    _require_organizer(user_id, activity_id)
    return activity


@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def activity_publishing(request, activity_id):
    _require_organizer(request.user.pk, activity_id)
    if request.method == "POST":
        with transaction.atomic():
            activity = _lock_organizer_activity(request.user.pk, activity_id)

            if activity.seat_set.exists():
                return redirect("activity_publishing", activity_id=activity_id)

            form = ActivityPublishForm(request.POST, instance=activity)
            if form.is_valid():
                form.save()
                for first in range(1, activity.capacity + 1, 1000):
                    last = min(first + 1000, activity.capacity + 1)
                    Seat.objects.bulk_create(
                        [Seat(activity=activity, number=number) for number in range(first, last)]
                    )
                return redirect("activity_publishing", activity_id=activity_id)

        return render(request, "events/activity_publishing.html", {"form": form}, status=400)

    activity = get_object_or_404(activities_with_seat_totals(), pk=activity_id)
    incomplete_seats = activity.seat_count > 0 and (
        activity.seat_count != activity.capacity or activity.last_seat != activity.capacity
    )
    return render(
        request,
        "events/activity_publishing.html",
        {
            "form": ActivityPublishForm(instance=activity),
            "seat_count": activity.seat_count,
            "incomplete_seats": incomplete_seats,
        },
        status=409 if incomplete_seats else 200,
    )


@dataclass(frozen=True)
class _CredentialReceipt:
    token: str = field(repr=False)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables("token")
def participant_credentials(request, activity_id):
    _require_organizer(request.user.pk, activity_id)
    activity = get_object_or_404(Activity, pk=activity_id)
    student_entry_url = request.build_absolute_uri(reverse("participant_entry", args=[activity_id]))
    context = {"activity": activity, "student_entry_url": student_entry_url}
    latest = PersonalCredential.objects.order_by("-pk")
    if request.method == "POST":
        form = IssueCredentialForm(request.POST)
        if not form.is_valid():
            return render(
                request, "events/participant_credentials.html",
                {**context, "error": "提交无效，请返回名单重试。"}, status=400,
            )

        with transaction.atomic():
            activity = _lock_organizer_activity(request.user.pk, activity_id)
            participant = get_object_or_404(
                Participant, activity=activity, pk=form.cleaned_data["participant_id"]
            )
            current_id = latest.filter(participant=participant).values_list("pk", flat=True).first()
            if (current_id or 0) != form.cleaned_data["previous_credential_id"]:
                return render(
                    request, "events/participant_credentials.html",
                    {**context, "error": "凭证已更新，请返回名单后重试。"}, status=409,
                )
            token = token_urlsafe(32)
            PersonalCredential.objects.create(
                participant=participant, token_digest=credential_digest(token), issued_by=request.user
            )

            return render(
                request, "events/participant_credentials.html",
                {**context, "issued_to": participant, "receipt": _CredentialReceipt(token)},
            )

    participants = Participant.objects.filter(activity=activity).annotate(
        credential_id=Subquery(latest.filter(participant_id=OuterRef("pk")).values("pk")[:1])
    ).order_by("student_number", "pk")
    return render(request, "events/participant_credentials.html", {**context, "participants": participants})


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_post_parameters("credential")
def participant_entry(request, activity_id):
    form = ParticipantEntryForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        identity = start_participant_session(
            request, activity_id=activity_id, token=form.cleaned_data["credential"]
        )
        if identity is not None:
            return redirect("participant_self", identity.activity_id, identity.participant_id)
        form.add_error("credential", "个人凭证无效，请核对本场凭证或向负责人确认。")
    return render(
        request,
        "events/participant_entry.html",
        {"form": form, "activity_id": activity_id},
        status=400 if request.method == "POST" else 200,
    )


def _current_registration(identity, now):
    holds = active_holds(identity.activity_id, now)
    queue = unreserved_waitlist(identity.activity_id, now)
    waiting_ahead = (
        queue.filter(queue_sequence__lt=OuterRef("queue_sequence"))
        .order_by()
        .values("activity_id")
        .annotate(total=Count("pk"))
        .values("total")
    )
    return (
        current_registrations(identity.activity_id)
        .filter(participant_id=identity.participant_id)
        .annotate(
            has_live_invitation=Exists(holds.filter(registration_id=OuterRef("pk"))),
            in_waitlist=Exists(queue.filter(pk=OuterRef("pk"))),
            waiting_ahead=Subquery(waiting_ahead),
        )
        .first()
    )


def _participant_status(registration, activity, now):
    if registration is None:
        return "未报名", None
    if registration.status != Registration.Status.WAITLISTED:
        return registration.get_status_display(), None

    if registration.has_live_invitation:
        return "待确认", None
    if not registration.in_waitlist or now >= activity.starts_at:
        return Registration.Status.ONSITE_ONLY.label, None
    if now >= activity.invitation_stops_at:
        return registration.get_status_display(), None
    return registration.get_status_display(), (registration.waiting_ahead or 0) + 1


def _render_participant_self(request, identity, *, error=None, http_status=200):
    participant = get_object_or_404(
        Participant.objects.select_related("activity"),
        activity_id=identity.activity_id, pk=identity.participant_id,
    )
    activity = participant.activity
    now = timezone.now()
    registration = _current_registration(identity, now)
    status, position = _participant_status(registration, activity, now)
    registration_open = now < activity.registration_closes_at
    has_active_registration = (
        registration is not None and registration.status != Registration.Status.WITHDRAWN
    )
    signup_form = None
    if registration_open and not has_active_registration:
        signup_form = ParticipantSignupForm(initial={
            "request_id": uuid4(),
            "previous_registration_id": registration.pk if registration else 0,
        })
    withdrawal_form = None
    if has_active_registration and now < activity.starts_at:
        withdrawal_form = ParticipantWithdrawalForm(initial={"registration_id": registration.pk})

    return render(request, "events/participant_self.html", {
        "participant": participant, "status": status, "waitlist_position": position,
        "activity_details": ActivityPublishForm(instance=activity),
        "signup_form": signup_form, "withdrawal_form": withdrawal_form,
        "is_reapplying": registration is not None and registration.status == Registration.Status.WITHDRAWN,
        "registration_open": registration_open, "activity_started": now >= activity.starts_at,
        "registration_error": error,
    }, status=http_status)


@never_cache
@require_safe
def participant_self(request, activity_id, participant_id):
    try:
        identity = require_participant_session(
            request, activity_id=activity_id, participant_id=participant_id
        )
    except PermissionDenied:
        return render(request, "events/participant_entry.html", {
            "form": ParticipantEntryForm(), "denied": True, "activity_id": activity_id,
        }, status=403)

    return _render_participant_self(request, identity)


def _lock_participant_activity(request, identity):
    try:
        lock_activity(identity.activity_id)
    except Activity.DoesNotExist as error:
        raise Http404 from error
    require_participant_session(
        request, activity_id=identity.activity_id, participant_id=identity.participant_id,
        reload_session=True,
    )


@never_cache
@require_POST
def participant_signup(request, activity_id, participant_id):
    identity = require_participant_session(request, activity_id=activity_id, participant_id=participant_id)
    form = ParticipantSignupForm(request.POST)
    if not form.is_valid():
        return _render_participant_self(
            request, identity, error="报名请求无效，请重新提交。", http_status=400,
        )

    try:
        with transaction.atomic():
            _lock_participant_activity(request, identity)
            submit_registration(identity.activity_id, identity.participant_id, **form.cleaned_data)
    except SignupError as error:
        return _render_participant_self(
            request, identity, error=error.user_message or "无法提交报名，请查看当前报名状态。",
            http_status=409,
        )
    return redirect("participant_self", identity.activity_id, identity.participant_id)


@never_cache
@require_POST
def participant_withdraw(request, activity_id, participant_id):
    identity = require_participant_session(request, activity_id=activity_id, participant_id=participant_id)
    form = ParticipantWithdrawalForm(request.POST)
    if not form.is_valid():
        return _render_participant_self(
            request, identity, error="退出请求无效，请重新提交。", http_status=400,
        )

    try:
        with transaction.atomic():
            _lock_participant_activity(request, identity)
            withdraw_registration(identity.activity_id, identity.participant_id, form.cleaned_data["registration_id"])
    except Registration.DoesNotExist as error:
        raise Http404 from error
    except SignupError:
        return _render_participant_self(
            request, identity, error="无法退出报名，请查看当前报名状态。", http_status=409,
        )
    return redirect("participant_self", identity.activity_id, identity.participant_id)


@never_cache
@require_POST
def participant_session_end(request, activity_id, participant_id):
    identity = require_participant_session(request, activity_id=activity_id, participant_id=participant_id)
    with transaction.atomic():
        _lock_participant_activity(request, identity)
        end_participant_session(request)
    return redirect("participant_entry", activity_id)
