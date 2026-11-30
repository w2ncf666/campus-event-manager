from uuid import uuid4

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .identity import require_participant_session, start_participant_session
from .invitation_forms import (
    EnterToRespondForm,
    IssueInvitationForm,
    ReissueInvitationForm,
    RespondInvitationForm,
    SkipInvitationForm,
)
from .invitations import (
    InvitationError,
    issue_invitation,
    next_candidate,
    reissue_invitation,
    respond_invitation,
    skip_candidate,
)
from .models import Activity, Invitation
from .seats import active_holds, activities_with_seat_totals, available_seats, lock_activity
from .views import require_organizer


def _organizer_activity(request, activity_id):
    require_organizer(request.user.pk, activity_id)
    return get_object_or_404(Activity, pk=activity_id)


def _manage_page(request, activity, *, seat_value=None, error=None, status=200):
    now = timezone.now()
    can_issue = now < activity.invitation_stops_at
    vacancies = list(available_seats(activity.pk, at=now)) if can_issue else []
    seat = next((seat for seat in vacancies if str(seat.pk) == seat_value), None)
    if seat is None and vacancies:
        seat = vacancies[0]
    candidate = next_candidate(activity.pk, seat.pk, organizer_id=request.user.pk) if seat else None
    holds = active_holds(activity.pk, now).select_related("seat", "registration__participant")
    return render(request, "invitations/manage.html", {
        "activity": activity,
        "vacancies": vacancies,
        "seat": seat,
        "candidate": candidate,
        "issue_request_id": uuid4(),
        "holds": [(hold, uuid4()) for hold in holds.order_by("seat__number")],
        "can_issue": can_issue,
        "can_skip": now < activity.starts_at,
        "error": error,
    }, status=status)


@sensitive_variables("issued", "invitation_link")
def _invitation_receipt(request, activity, issued, *, reissued=False):
    invitation = Invitation.objects.select_related("registration__participant", "seat").get(
        pk=issued.invitation_id, seat__activity=activity
    )
    path = reverse("invitations:respond", args=[activity.pk])
    invitation_link = f"{request.build_absolute_uri(path)}#invite={issued.token}"
    return render(request, "invitations/receipt.html", {
        "activity": activity,
        "invitation": invitation,
        "invitation_link": invitation_link,
        "code": issued.code,
        "reissued": reissued,
    })


@never_cache
@login_required
@require_safe
def manage(request, activity_id):
    activity = _organizer_activity(request, activity_id)
    return _manage_page(request, activity, seat_value=request.GET.get("seat"))


@never_cache
@login_required
@require_POST
def issue(request, activity_id):
    activity = _organizer_activity(request, activity_id)
    form = IssueInvitationForm(request.POST)
    if not form.is_valid():
        return _manage_page(request, activity, error="请重新选择空位并提交。", status=400)
    fields = form.cleaned_data
    try:
        with transaction.atomic():
            issued = issue_invitation(
                activity.pk, fields["seat_id"], organizer_id=request.user.pk,
                request_id=fields["request_id"], expected_registration_id=fields["expected_registration_id"],
                expected_vacancy_round=fields["vacancy_round"],
            )
            return _invitation_receipt(request, activity, issued)
    except InvitationError:
        return _manage_page(
            request, activity, seat_value=str(fields["seat_id"]),
            error="候补名单、席位或发放时间已变，请核对当前状态。", status=409,
        )


@never_cache
@login_required
@require_POST
def skip(request, activity_id):
    activity = _organizer_activity(request, activity_id)
    form = SkipInvitationForm(request.POST)
    seat_value = request.POST.get("seat_id")
    if not form.is_valid():
        return _manage_page(
            request, activity, seat_value=seat_value, error="请填写 1 至 240 字的跳过理由。", status=400
        )
    try:
        skip_candidate(activity.pk, organizer_id=request.user.pk, **form.cleaned_data)
    except InvitationError:
        return _manage_page(
            request, activity, seat_value=seat_value,
            error="本轮空位或候补状态已更新，请刷新后再操作。", status=409,
        )
    return redirect(f"{reverse('invitations:manage', args=[activity.pk])}?seat={form.cleaned_data['seat_id']}")


@never_cache
@login_required
@require_POST
def reissue(request, activity_id):
    activity = _organizer_activity(request, activity_id)
    form = ReissueInvitationForm(request.POST)
    if not form.is_valid():
        return _manage_page(request, activity, error="请填写 1 至 240 字的重发理由。", status=400)
    try:
        with transaction.atomic():
            issued = reissue_invitation(activity.pk, organizer_id=request.user.pk, **form.cleaned_data)
            return _invitation_receipt(request, activity, issued, reissued=True)
    except InvitationError:
        return _manage_page(
            request, activity, error="邀请或发放时间已变化，请核对当前待确认邀请。", status=409
        )


_RESPONSE_RESULTS = {
    Invitation.Status.ACCEPTED: (200, "已接受邀请。你已获得正式席位。"),
    Invitation.Status.DECLINED: (200, "已拒绝邀请。留位已释放，可按原候补顺序参加现场候补。"),
    Invitation.Status.EXPIRED: (410, "邀请已到期。留位已释放，可按原候补顺序参加现场候补。"),
    "throttled": (429, "确认码尝试次数已达上限，请稍后重试。"),
    "invalid": (400, "请核对本人邀请链接和六位确认码。"),
}


def _respond_page(request, activity, *, identity=None, form=None, message=None, status=200):
    return render(request, "invitations/respond.html", {
        "activity": activity, "identity": identity, "form": form,
        "message": message, "has_error": status >= 400,
    }, status=status)


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_post_parameters("credential", "invite", "code")
@sensitive_variables("form", "fields")
def respond(request, activity_id):
    activity = get_object_or_404(
        activities_with_seat_totals(), pk=activity_id, seat_count=F("capacity"), last_seat=F("capacity")
    )
    try:
        identity = require_participant_session(request, activity_id=activity.pk)
    except PermissionDenied:
        identity = None

    if request.method != "POST":
        form = RespondInvitationForm() if identity else EnterToRespondForm()
        return _respond_page(request, activity, identity=identity, form=form)

    if request.POST.get("action") == "enter":
        form = EnterToRespondForm(request.POST)
        if form.is_valid():
            fields = form.cleaned_data
            identity = start_participant_session(request, activity_id=activity.pk, token=fields["credential"])
            if identity is not None:
                form = RespondInvitationForm(initial={"invite": fields["invite"]})
                return _respond_page(request, activity, identity=identity, form=form)
            form.add_error("credential", "个人凭证无效，请使用本场的最新凭证。")
        return _respond_page(request, activity, form=form, status=400)

    if identity is None:
        return _respond_page(
            request, activity, form=EnterToRespondForm(initial={"invite": request.POST.get("invite", "")[:512]}),
            message="本人会话已失效，请用当前个人凭证重新进入。", status=403,
        )

    form = RespondInvitationForm(request.POST)
    if not form.is_valid():
        return _respond_page(request, activity, identity=identity, form=form, status=400)
    fields = form.cleaned_data
    try:
        with transaction.atomic():
            lock_activity(activity.pk)
            identity = require_participant_session(request, activity_id=activity.pk, reload_session=True)
            result = respond_invitation(
                activity.pk, identity.participant_id, fields["invite"], fields["code"],
                accept=fields["decision"] == "accept",
            )
    except Activity.DoesNotExist as error:
        raise Http404 from error
    except PermissionDenied:
        return _respond_page(
            request, activity, form=EnterToRespondForm(initial={"invite": fields["invite"]}),
            message="本人会话已失效，请用当前个人凭证重新进入。", status=403,
        )

    status, message = _RESPONSE_RESULTS[result]
    retry_form = form if result in ("invalid", "throttled") else None
    return _respond_page(request, activity, identity=identity, form=retry_form, message=message, status=status)
