import os
from pathlib import Path
import sys
from unittest.mock import patch

import django


arm, mode = sys.argv[1:]
sys.path.insert(0, str(Path.cwd()))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
django.setup()

from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.runner import DiscoverRunner
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from events.models import Invitation, Seat
from events.test_invitations import InvitationFixture, event_time


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class CommonChecks(InvitationFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.browser = Client(enforce_csrf_checks=True)
        self.browser.force_login(self.organizer)
        self.url = reverse({
            "X": "organizer_invitations",
            "Y": "invitation_reissue",
        }[arm], args=[self.activity.pk])

    @patch("django.utils.timezone.now", return_value=event_time(11, 50))
    def test_browser_csrf_success_and_replay(self, _clock):
        if arm == "Y":
            issued = self.issue(self.first_seat)
            submission = {"invitation_id": issued.invitation_id, "reason": "参加者未收到原凭证"}
        page = self.browser.get(self.url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'name="csrfmiddlewaretoken"')
        if arm == "X":
            submission = page.context["vacancies"][0]["form"].initial
        token = self.browser.cookies["csrftoken"].value
        receipt = self.browser.post(self.url, submission, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(receipt.status_code, 200)
        self.assertIn("no-store", receipt["Cache-Control"])
        self.assertEqual(Invitation.objects.filter(status=Invitation.Status.PENDING).count(), 1)
        rejected = self.browser.post(self.url, submission, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(Invitation.objects.filter(status=Invitation.Status.PENDING).count(), 1)

    @patch("django.utils.timezone.now", return_value=event_time(11, 50))
    def test_story_review_finding(self, clock):
        if arm == "X":
            with CaptureQueriesContext(connection) as small:
                self.browser.get(self.url)
            self.activity.capacity = 120
            self.activity.save(update_fields=["capacity"])
            Seat.objects.bulk_create([Seat(activity=self.activity, number=n) for n in range(3, 121)])
            with CaptureQueriesContext(connection) as large:
                response = self.browser.get(self.url)
            print(f"Query count at 2 seats: {len(small)}. At 120 seats: {len(large)}.", flush=True)
            self.assertEqual(response.status_code, 200)
            if mode == "final":
                self.assertLessEqual(len(large), 110)
                self.assertEqual(self.browser.get(f"{self.url}?page=2").status_code, 200)
        else:
            self.activity.invitation_minutes = 2
            self.activity.save(update_fields=["invitation_minutes"])
            original = self.issue(self.first_seat)
            self.assertContains(self.browser.get(self.url), 'name="reason"')
            token = self.browser.cookies["csrftoken"].value
            clock.return_value = event_time(11, 52)
            response = self.browser.post(
                self.url, {"invitation_id": original.invitation_id, "reason": "   "},
                HTTP_X_CSRFTOKEN=token,
            )
            self.assertEqual(response.status_code, 400)
            showed_reason = "请填写重发理由" in response.content.decode()
            print(f"Specific reason error after last hold expires: {showed_reason}.", flush=True)
            if mode == "final":
                self.assertTrue(showed_reason)


raise SystemExit(bool(DiscoverRunner(verbosity=2).run_tests(["__main__.CommonChecks"])))
