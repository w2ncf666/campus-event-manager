from django.urls import path
from django.views.generic import RedirectView

from . import invitation_views as views

app_name = "invitations"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="organizer_activities"), name="home"),
    path("activities/<int:activity_id>/", views.manage, name="manage"),
    path("activities/<int:activity_id>/issue/", views.issue, name="issue"),
    path("activities/<int:activity_id>/skip/", views.skip, name="skip"),
    path("activities/<int:activity_id>/reissue/", views.reissue, name="reissue"),
    path("activities/<int:activity_id>/respond/", views.respond, name="respond"),
]
