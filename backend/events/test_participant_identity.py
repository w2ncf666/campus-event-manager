from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse

from . import test_activity_publishing
from .forms import ACTIVITY_TIMES
from .identity import ParticipantSession, credential_digest, require_participant_session
from .invitations import issue_invitation
from .models import Activity, ActivityStaff, Participant, PersonalCredential, Seat
from .signups import submit_registration, withdraw_registration


PUBLISH_DATA = test_activity_publishing.ActivityPublishingTests.valid_data


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ParticipantIdentityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        times = {field: datetime.fromisoformat(PUBLISH_DATA[field] + "+08:00") for field in ACTIVITY_TIMES}
        cls.activity = Activity.objects.create(title="发布前草稿", capacity=8, **times)
        cls.other_activity = Activity.objects.create(title="另一场活动", capacity=1, **times)
        Seat.objects.create(activity=cls.other_activity, number=1)

        users = get_user_model().objects
        cls.organizer = users.create_user(username="organizer")
        cls.other_organizer = users.create_user(username="other-organizer")
        cls.check_in = users.create_user(username="check-in")
        ActivityStaff.objects.bulk_create([
            ActivityStaff(activity=cls.activity, user=cls.organizer, role=ActivityStaff.Role.ORGANIZER),
            ActivityStaff(activity=cls.other_activity, user=cls.other_organizer, role=ActivityStaff.Role.ORGANIZER),
            ActivityStaff(activity=cls.activity, user=cls.check_in, role=ActivityStaff.Role.CHECK_IN),
        ])

        cls.reader = Participant.objects.create(activity=cls.activity, name="模拟学生甲", student_number="0001")
        cls.peer = Participant.objects.create(activity=cls.activity, name="模拟学生乙", student_number="0002")
        cls.other_reader = Participant.objects.create(
            activity=cls.other_activity, name="另一场学生", student_number="0001"
        )

    def setUp(self):
        self.owner = Client()
        self.owner.force_login(self.organizer)
        self.publish_url = reverse("activity_publishing", args=[self.activity.pk])
        self.credentials_url = reverse("participant_credentials", args=[self.activity.pk])
        self.entry_url = reverse("participant_entry", args=[self.activity.pk])
        self.self_url = reverse("participant_self", args=[self.activity.pk, self.reader.pk])

    def publish(self):
        self.assertRedirects(self.owner.post(self.publish_url, PUBLISH_DATA), self.publish_url)

    def issue(self, previous_id=0):
        response = self.owner.post(self.credentials_url, {
            "participant_id": self.reader.pk, "previous_credential_id": previous_id,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertContains(response, f"http://testserver{self.entry_url}")
        token = response.context["receipt"].token
        self.assertNotIn(token, repr(response.context["receipt"]))
        credential = PersonalCredential.objects.get(token_digest=credential_digest(token))
        self.assertEqual(credential.participant_id, self.reader.pk)
        self.assertEqual(credential.issued_by, self.organizer)
        self.assertNotEqual(credential.token_digest, token)
        return token, credential.pk

    def enter(self, student, token):
        self.assertRedirects(student.post(self.entry_url, {"credential": token}), self.self_url)

    def test_published_five_seat_activity_shows_same_details_and_own_identity(self):
        self.publish()
        self.assertEqual(list(self.activity.seat_set.order_by("number").values_list("number", flat=True)),
                         [1, 2, 3, 4, 5])
        with patch("events.signups.timezone.now", return_value=datetime.fromisoformat("2026-11-25T10:00+08:00")):
            submit_registration(self.activity.pk, self.reader.pk, request_id=uuid4())
        token, _ = self.issue()
        listing = self.owner.get(self.credentials_url)
        self.assertContains(listing, "换发")
        self.assertNotContains(listing, token)

        student = Client()
        self.enter(student, token)
        response = student.get(self.self_url)
        self.assertIn("no-store", response.headers["Cache-Control"])
        for expected in (self.reader.name, "0001", "线上正式", PUBLISH_DATA["title"],
                         PUBLISH_DATA["location"], "2026-11-28 14:00:00", "<dd>5</dd>"):
            self.assertContains(response, expected)
        self.assertNotContains(response, self.peer.name)

    def test_student_number_and_url_parameters_do_not_authenticate(self):
        self.publish()
        token, _ = self.issue()
        student = Client()
        self.assertEqual(student.post(self.entry_url, {"student_number": "0001"}).status_code, 400)
        self.assertEqual(student.post(self.entry_url, {"credential": "0001"}).status_code, 400)
        self.assertEqual(student.get(self.entry_url, {"credential": token}).status_code, 200)
        self.assertEqual(student.get(self.self_url, {"student_number": "0001"}).status_code, 403)

    def test_student_session_and_token_cannot_cross_participant_or_activity_scope(self):
        self.publish()
        token, _ = self.issue()
        student = Client()
        other_entry = reverse("participant_entry", args=[self.other_activity.pk])
        self.assertEqual(student.post(other_entry, {"credential": token}).status_code, 400)
        self.enter(student, token)

        for target in (self.peer, self.other_reader):
            other_page = reverse("participant_self", args=[target.activity_id, target.pk])
            response = student.get(other_page)
            self.assertNotContains(response, target.name, status_code=403)
        self.assertContains(student.get(self.self_url), self.reader.name)

        request = RequestFactory().get(self.self_url)
        request.session = student.session
        self.assertEqual(require_participant_session(request, activity_id=self.activity.pk),
                         ParticipantSession(self.activity.pk, self.reader.pk))
        with self.assertRaises(PermissionDenied):
            require_participant_session(request, activity_id=self.activity.pk, participant_id=self.peer.pk)
        with self.assertRaises(PermissionDenied):
            require_participant_session(request, activity_id=self.other_activity.pk)

    def test_rotation_revokes_original_token_and_all_sessions_without_changing_participant(self):
        self.publish()
        old_token, old_credential_id = self.issue()
        old_clients = [Client(), Client()]
        for student in old_clients:
            self.enter(student, old_token)

        new_token, _ = self.issue(old_credential_id)
        self.assertNotEqual(new_token, old_token)
        self.assertEqual(PersonalCredential.objects.filter(participant=self.reader).count(), 2)
        for student in old_clients:
            self.assertEqual(student.get(self.self_url).status_code, 403)
        self.assertEqual(Client().post(self.entry_url, {"credential": old_token}).status_code, 400)
        self.enter(old_clients[0], new_token)
        self.assertContains(old_clients[0].get(self.self_url), self.reader.name)
        self.assertEqual(old_clients[1].get(self.self_url).status_code, 403)

    def test_credentials_are_managed_only_by_the_same_activity_organizer(self):
        issue_data = {"participant_id": self.reader.pk, "previous_credential_id": 0}
        for unauthorized in (self.check_in, self.other_organizer):
            account = Client()
            account.force_login(unauthorized)
            self.assertEqual(account.get(self.credentials_url).status_code, 403)
            self.assertEqual(account.post(self.credentials_url, issue_data).status_code, 403)
        listing = self.owner.get(self.credentials_url)
        self.assertNotContains(listing, self.other_reader.name)
        self.assertEqual(self.owner.post(self.credentials_url, {
            **issue_data, "participant_id": self.other_reader.pk,
        }).status_code, 404)
        self.assertFalse(PersonalCredential.objects.exists())

    def test_stale_issuance_form_cannot_issue_again(self):
        self.publish()
        token, _ = self.issue()
        stale = self.owner.post(self.credentials_url, {
            "participant_id": self.reader.pk, "previous_credential_id": 0,
        })
        self.assertContains(stale, "凭证已更新", status_code=409)
        self.assertEqual(PersonalCredential.objects.filter(participant=self.reader).count(), 1)
        self.enter(Client(), token)

    def test_prepared_credentials_require_publication_before_student_entry(self):
        token, _ = self.issue()
        student = Client()
        self.assertEqual(student.post(self.entry_url, {"credential": token}).status_code, 400)
        self.publish()
        self.enter(student, token)
        self.assertContains(student.get(self.self_url), "未报名")

    def test_incomplete_seats_do_not_open_student_entry(self):
        token, _ = self.issue()
        Seat.objects.create(activity=self.activity, number=1)
        self.assertEqual(Client().post(self.entry_url, {"credential": token}).status_code, 400)

    def test_receipt_rendering_failure_preserves_old_credential_and_session(self):
        self.publish()
        token, credential_id = self.issue()
        student = Client()
        self.enter(student, token)
        with patch("events.views.render", side_effect=RuntimeError("模拟回执渲染失败")):
            with self.assertRaisesMessage(RuntimeError, "模拟回执渲染失败"):
                self.owner.post(self.credentials_url, {
                    "participant_id": self.reader.pk, "previous_credential_id": credential_id,
                })
        self.assertEqual(PersonalCredential.objects.filter(participant=self.reader).count(), 1)
        self.assertContains(student.get(self.self_url), self.reader.name)
        self.enter(Client(), token)

    def test_self_page_shows_current_waitlist_and_invitation_status(self):
        self.publish()
        token, _ = self.issue()
        student = Client()
        self.enter(student, token)
        peer_issue = self.owner.post(self.credentials_url, {
            "participant_id": self.peer.pk, "previous_credential_id": 0,
        })
        peer_client = Client()
        peer_url = reverse("participant_self", args=[self.activity.pk, self.peer.pk])
        self.assertRedirects(peer_client.post(self.entry_url, {
            "credential": peer_issue.context["receipt"].token,
        }), peer_url)
        occupants = [
            Participant.objects.create(activity=self.activity, name="模拟占座人", student_number=str(number))
            for number in range(10, 15)
        ]
        before_registration_close = datetime.fromisoformat("2026-11-25T10:00+08:00")
        with patch("django.utils.timezone.now", return_value=before_registration_close):
            registrations = [
                submit_registration(self.activity.pk, participant.pk, request_id=uuid4())
                for participant in [*occupants, self.peer, self.reader]
            ]
            withdraw_registration(self.activity.pk, occupants[0].pk, registrations[0].pk)
            self.assertContains(student.get(self.self_url), "候补位置：第 2 位")

        before_invitation_stop = datetime.fromisoformat("2026-11-28T11:50+08:00")
        with patch("django.utils.timezone.now", return_value=before_invitation_stop):
            seat = self.activity.seat_set.get(number=1)
            issue_invitation(self.activity.pk, seat.pk, organizer_id=self.organizer.pk, request_id=uuid4())
            self.assertContains(student.get(self.self_url), "候补位置：第 1 位")

        at_invitation_stop = datetime.fromisoformat(PUBLISH_DATA["invitation_stops_at"] + "+08:00")
        with patch("django.utils.timezone.now", return_value=at_invitation_stop):
            response = student.get(self.self_url)
            self.assertContains(response, "报名状态：候补")
            self.assertNotContains(response, "候补位置")
            self.assertContains(peer_client.get(peer_url), "报名状态：待确认")

        at_expiry = datetime.fromisoformat(PUBLISH_DATA["latest_confirmation_at"] + "+08:00")
        with patch("django.utils.timezone.now", return_value=at_expiry):
            self.assertContains(peer_client.get(peer_url), "仅现场候补")

    def test_entry_and_logout_use_csrf_and_retire_session_without_revoking_credential(self):
        self.publish()
        token, _ = self.issue()
        student = Client(enforce_csrf_checks=True)
        student.get(self.entry_url)
        self.assertEqual(student.post(self.entry_url, {"credential": token}).status_code, 403)
        csrf = student.cookies["csrftoken"].value
        self.assertRedirects(student.post(self.entry_url, {
            "credential": token, "csrfmiddlewaretoken": csrf,
        }), self.self_url)
        session_key = student.session.session_key
        exit_url = reverse("participant_session_end", args=[self.activity.pk, self.reader.pk])
        self.assertEqual(student.post(exit_url).status_code, 403)
        self.assertRedirects(student.post(exit_url, {"csrfmiddlewaretoken": csrf}), self.entry_url)
        replay = Client()
        replay.cookies["sessionid"] = session_key
        self.assertEqual(replay.get(self.self_url).status_code, 403)
        self.enter(Client(), token)
