from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Max
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from .forms import ActivityPublishForm
from .models import Activity, ActivityStaff, Seat
from .seats import lock_activity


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
        raise PermissionDenied("仅本场活动负责人可以发布活动。")


@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def activity_publishing(request, activity_id):
    _require_organizer(request.user.pk, activity_id)
    if request.method == "POST":
        with transaction.atomic():
            try:
                activity = lock_activity(activity_id)
            except Activity.DoesNotExist as error:
                raise Http404 from error
            _require_organizer(request.user.pk, activity_id)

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

    activity = get_object_or_404(
        Activity.objects.annotate(seat_count=Count("seat"), last_seat=Max("seat__number")),
        pk=activity_id,
    )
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
