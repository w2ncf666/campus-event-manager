from django.contrib.auth.views import LoginView
from django.urls import path

from events.views import activity_publishing, organizer_activities


urlpatterns = [
    path("accounts/login/", LoginView.as_view(), name="login"),
    path("activities/", organizer_activities, name="organizer_activities"),
    path("activities/<int:activity_id>/publish/", activity_publishing, name="activity_publishing"),
]
