from django.contrib.auth.views import LoginView
from django.urls import path

from events.views import (
    activity_publishing,
    organizer_activities,
    participant_credentials,
    participant_entry,
    participant_self,
    participant_session_end,
)


urlpatterns = [
    path("accounts/login/", LoginView.as_view(), name="login"),
    path("activities/", organizer_activities, name="organizer_activities"),
    path("activities/<int:activity_id>/publish/", activity_publishing, name="activity_publishing"),
    path("activities/<int:activity_id>/credentials/", participant_credentials, name="participant_credentials"),
    path("activities/<int:activity_id>/student/enter/", participant_entry, name="participant_entry"),
    path("activities/<int:activity_id>/student/<int:participant_id>/", participant_self, name="participant_self"),
    path(
        "activities/<int:activity_id>/student/<int:participant_id>/exit/",
        participant_session_end,
        name="participant_session_end",
    ),
]
