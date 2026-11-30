import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from .identity import credential_digest, require_participant_session
from .invitations import issue_invitation, respond_invitation
from .models import Activity, ActivityStaff, Invitation, Participant, PersonalCredential, Registration, Seat
from .seats import seat_assignments
from .signups import submit_registration, withdraw_registration
from .test_shared_roster import SharedRosterFixture


OPEN = datetime.fromisoformat("2026-11-25T10:00:00+08:00")
CLOSE = OPEN + timedelta(hours=1)
START = OPEN + timedelta(hours=4)


def make_activity(title):
    activity = Activity.objects.create(
        title=title, location="体育馆", capacity=1,
        registration_closes_at=CLOSE,
        invitation_stops_at=OPEN + timedelta(hours=2),
        latest_confirmation_at=START - timedelta(minutes=30),
        starts_at=START,
        release_starts_at=START + timedelta(minutes=30),
        absence_at=START + timedelta(hours=1),
        ends_at=START + timedelta(hours=2),
    )
    Seat.objects.create(activity=activity, number=1)
    return activity


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ParticipantRegistrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.activity = make_activity("模拟活动")
        cls.seat = cls.activity.seat_set.get()
        cls.organizer = get_user_model().objects.create_user(username="organizer")
        ActivityStaff.objects.create(
            activity=cls.activity, user=cls.organizer, role=ActivityStaff.Role.ORGANIZER,
        )
        cls.student = Participant.objects.create(activity=cls.activity, name="学生甲", student_number="0001")
        cls.peer = Participant.objects.create(activity=cls.activity, name="学生乙", student_number="0002")
        cls.later = Participant.objects.create(activity=cls.activity, name="学生丙", student_number="0003")

    def url(self, name, participant=None):
        return reverse(name, args=[self.activity.pk, (participant or self.student).pk])

    def sign_in(self, participant=None, *, csrf=False):
        participant = participant or self.student
        client = Client(enforce_csrf_checks=csrf)
        token = str(uuid4())
        PersonalCredential.objects.create(
            participant=participant, token_digest=credential_digest(token), issued_by=self.organizer,
        )
        entry_url = reverse("participant_entry", args=[self.activity.pk])
        data = {"credential": token}
        if csrf:
            client.get(entry_url)
            data["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
        self.assertRedirects(client.post(entry_url, data), self.url("participant_self", participant))
        return client

    def post_signup(self, client, participant=None):
        form = client.get(self.url("participant_self", participant)).context["signup_form"]
        return client.post(self.url("participant_signup", participant), form.initial)

    def register_in_service(self, participant):
        return submit_registration(self.activity.pk, participant.pk, request_id=uuid4())

    def test_retries_and_stale_forms_cannot_change_a_later_registration_round(self):
        client = self.sign_in()
        page = self.url("participant_self")
        signup = self.url("participant_signup")
        withdraw = self.url("participant_withdraw")
        with patch("django.utils.timezone.now", return_value=OPEN):
            initial = client.get(page)
            self.assertContains(initial, "提交报名")
            first_form = initial.context["signup_form"].initial
            unused_form = client.get(page).context["signup_form"].initial
            self.assertRedirects(client.post(signup, first_form), page)
            self.assertRedirects(client.post(signup, first_form), page)
            first = self.student.registrations.get()
            self.assertContains(client.get(page), "线上正式")
            self.assertRedirects(client.post(withdraw, {"registration_id": first.pk}), page)
            withdrawn = client.get(page)
            self.assertContains(withdrawn, "已退出")
            self.assertContains(withdrawn, "重新报名")
            self.assertContains(client.post(signup, unused_form), "报名记录已更新", status_code=409)
            self.assertEqual(self.student.registrations.count(), 1)
            reapply = withdrawn.context["signup_form"].initial
            self.assertNotEqual(reapply["request_id"], first_form["request_id"])
            self.assertRedirects(client.post(signup, reapply), page)
            self.assertRedirects(client.post(withdraw, {"registration_id": first.pk}), page)
            self.assertRedirects(client.post(signup, first_form), page)
            self.assertContains(client.get(page), "线上正式")

        first.refresh_from_db()
        self.student.refresh_from_db()
        self.seat.refresh_from_db()
        current = self.student.current_registration
        self.assertEqual(first.status, Registration.Status.WITHDRAWN)
        self.assertEqual(self.student.registrations.count(), 2)
        self.assertGreater(current.queue_sequence, first.queue_sequence)
        self.assertEqual(current.status, Registration.Status.CONFIRMED)
        self.assertEqual((self.seat.occupant_id, self.seat.vacancy_round), (self.student.pk, 2))

    def test_waitlist_position_updates_when_the_ahead_student_withdraws(self):
        student = self.sign_in()
        peer = self.sign_in(self.peer)
        with patch("django.utils.timezone.now", return_value=OPEN):
            self.register_in_service(self.later)
            self.assertRedirects(self.post_signup(peer, self.peer), self.url("participant_self", self.peer))
            self.assertRedirects(self.post_signup(student), self.url("participant_self"))
            self.assertContains(student.get(self.url("participant_self")), "候补位置：第 2 位")
            self.assertRedirects(peer.post(self.url("participant_withdraw", self.peer), {
                "registration_id": self.peer.registrations.get().pk,
            }), self.url("participant_self", self.peer))
            self.assertContains(student.get(self.url("participant_self")), "候补位置：第 1 位")

        with patch("django.utils.timezone.now", return_value=START):
            page = student.get(self.url("participant_self"))
            self.assertContains(page, "仅现场候补")
            self.assertNotContains(page, "候补位置")

    def test_reapplication_joins_the_back_of_the_existing_queue(self):
        student = self.sign_in()
        peer = self.sign_in(self.peer)
        with patch("django.utils.timezone.now", return_value=OPEN):
            self.assertRedirects(self.post_signup(student), self.url("participant_self"))
            self.assertRedirects(self.post_signup(peer, self.peer), self.url("participant_self", self.peer))
            first = self.student.registrations.get()
            self.assertRedirects(student.post(self.url("participant_withdraw"), {
                "registration_id": first.pk,
            }), self.url("participant_self"))
            self.assertRedirects(self.post_signup(student), self.url("participant_self"))
            self.assertContains(student.get(self.url("participant_self")), "候补位置：第 2 位")
            self.assertContains(peer.get(self.url("participant_self", self.peer)), "候补位置：第 1 位")
            self.assertFalse(seat_assignments(self.activity.pk).exists())

    def test_withdrawing_pending_invitation_voids_old_hold_and_allows_reapplication(self):
        client = self.sign_in()
        with patch("django.utils.timezone.now", return_value=OPEN):
            formal = self.register_in_service(self.peer)
            self.assertRedirects(self.post_signup(client), self.url("participant_self"))
            first = self.student.registrations.get()
            withdraw_registration(self.activity.pk, self.peer.pk, formal.pk)
            issued = issue_invitation(
                self.activity.pk, self.seat.pk, organizer_id=self.organizer.pk, request_id=uuid4(),
            )
            self.assertContains(client.get(self.url("participant_self")), "待确认")
            self.assertRedirects(client.post(self.url("participant_withdraw"), {
                "registration_id": first.pk,
            }), self.url("participant_self"))
            self.assertRedirects(self.post_signup(client), self.url("participant_self"))
            self.assertEqual(
                respond_invitation(self.activity.pk, self.student.pk, issued.token, issued.code), "invalid",
            )

        old_invitation = Invitation.objects.get(pk=issued.invitation_id)
        self.student.refresh_from_db()
        self.assertEqual(old_invitation.status, Invitation.Status.VOID)
        self.assertEqual(old_invitation.registration_id, first.pk)
        self.assertGreater(self.student.current_registration.queue_sequence, first.queue_sequence)
        self.assertEqual(self.student.current_registration.status, Registration.Status.CONFIRMED)

    def test_deadline_and_activity_start_are_checked_by_post(self):
        student = self.sign_in()
        peer = self.sign_in(self.peer)
        later = self.sign_in(self.later)
        with patch("django.utils.timezone.now", return_value=CLOSE - timedelta(seconds=1)):
            self.assertRedirects(self.post_signup(student), self.url("participant_self"))
            self.assertRedirects(self.post_signup(peer, self.peer), self.url("participant_self", self.peer))
            pending_form = later.get(self.url("participant_self", self.later)).context["signup_form"].initial
        registration = self.student.registrations.get()

        with patch("django.utils.timezone.now", return_value=CLOSE):
            self.assertContains(later.post(
                self.url("participant_signup", self.later), pending_form,
            ), "报名已截止", status_code=409)
            self.assertFalse(self.later.registrations.exists())
            self.assertContains(student.get(self.url("participant_self")), "退出报名")
            self.assertRedirects(student.post(self.url("participant_withdraw"), {
                "registration_id": registration.pk,
            }), self.url("participant_self"))
            self.assertNotContains(student.get(self.url("participant_self")), "重新报名")
            self.assertContains(student.post(self.url("participant_signup"), {
                "request_id": uuid4(), "previous_registration_id": registration.pk,
            }), "报名已截止", status_code=409)

        with patch("django.utils.timezone.now", return_value=START):
            self.assertContains(later.post(
                self.url("participant_signup", self.later), pending_form,
            ), "报名已截止", status_code=409)
            peer_registration = self.peer.registrations.get()
            self.assertContains(peer.post(self.url("participant_withdraw", self.peer), {
                "registration_id": peer_registration.pk,
            }), "活动已开场", status_code=409)
            peer_registration.refresh_from_db()
            self.assertEqual(peer_registration.status, Registration.Status.WAITLISTED)

    def test_registration_and_withdrawal_require_post_csrf_and_current_identity(self):
        client = self.sign_in(csrf=True)
        signup = self.url("participant_signup")
        withdraw = self.url("participant_withdraw")
        with patch("django.utils.timezone.now", return_value=OPEN):
            peer_registration = self.register_in_service(self.peer)
            form = client.get(self.url("participant_self")).context["signup_form"].initial
            self.assertEqual(client.get(signup).status_code, 405)
            self.assertEqual(client.get(withdraw).status_code, 405)
            self.assertEqual(client.post(signup, form).status_code, 403)
            self.assertEqual(client.post(withdraw, {"registration_id": peer_registration.pk}).status_code, 403)
            form["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
            self.assertEqual(client.post(self.url("participant_signup", self.peer), form).status_code, 403)
            self.assertEqual(client.post(signup, {**form, "request_id": "not-a-uuid"}).status_code, 400)
            self.assertEqual(client.post(withdraw, {
                "registration_id": peer_registration.pk, "csrfmiddlewaretoken": form["csrfmiddlewaretoken"],
            }).status_code, 404)
            self.sign_in()
            self.assertEqual(client.post(signup, form).status_code, 403)
            self.assertEqual(client.post(withdraw, {
                "registration_id": peer_registration.pk, "csrfmiddlewaretoken": form["csrfmiddlewaretoken"],
            }).status_code, 403)
        self.assertFalse(self.student.registrations.exists())
        peer_registration.refresh_from_db()
        self.assertEqual(peer_registration.status, Registration.Status.CONFIRMED)

    def test_rendered_signup_and_withdrawal_forms_work_with_csrf_enabled(self):
        student = self.sign_in(csrf=True)
        with patch("django.utils.timezone.now", return_value=OPEN):
            page = student.get(self.url("participant_self"))
            for action in ("participant_signup", "participant_withdraw"):
                url = self.url(action)
                self.assertContains(page, f'action="{url}"')
                form_markup = page.content.decode(page.charset).split(f'action="{url}">', 1)[1].split("</form>", 1)[0]
                hidden_fields = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]+)"', form_markup))
                self.assertIn("csrfmiddlewaretoken", hidden_fields)
                self.assertRedirects(student.post(url, hidden_fields), self.url("participant_self"))
                page = student.get(self.url("participant_self"))
            self.assertContains(page, "已退出")

    def test_session_cannot_write_to_another_published_activity(self):
        student = self.sign_in()
        another = make_activity("另一场活动")
        participant = Participant.objects.create(
            activity=another, name="另一场的甲", student_number=self.student.student_number,
        )
        signup = reverse("participant_signup", args=[another.pk, participant.pk])
        withdraw = reverse("participant_withdraw", args=[another.pk, participant.pk])
        with patch("django.utils.timezone.now", return_value=OPEN):
            self.assertEqual(student.post(signup, {
                "request_id": uuid4(), "previous_registration_id": 0,
            }).status_code, 403)
            self.assertFalse(participant.registrations.exists())
            registration = submit_registration(another.pk, participant.pk, request_id=uuid4())
            self.assertEqual(student.post(withdraw, {"registration_id": registration.pk}).status_code, 403)
        self.assertEqual(seat_assignments(another.pk).get().occupant_id, participant.pk)
        registration.refresh_from_db()
        self.assertEqual(registration.status, Registration.Status.CONFIRMED)

    def test_logout_before_the_activity_lock_invalidates_pending_signup(self):
        student = self.sign_in()
        exiting_tab = Client()
        exiting_tab.cookies["sessionid"] = student.cookies["sessionid"].value
        with patch("django.utils.timezone.now", return_value=OPEN):
            form = student.get(self.url("participant_self")).context["signup_form"].initial
            with patch("events.views.require_participant_session") as session_check:
                def logout_after_first_check(request, **scope):
                    identity = require_participant_session(request, **scope)
                    session_check.side_effect = require_participant_session
                    self.assertRedirects(
                        exiting_tab.post(self.url("participant_session_end")),
                        reverse("participant_entry", args=[self.activity.pk]),
                    )
                    return identity

                session_check.side_effect = logout_after_first_check
                self.assertEqual(student.post(self.url("participant_signup"), form).status_code, 403)
        self.assertFalse(self.student.registrations.exists())

    def test_self_page_reads_released_status_from_the_shared_registration(self):
        client = self.sign_in()
        with patch("django.utils.timezone.now", return_value=OPEN):
            registration = self.register_in_service(self.student)
        Registration.objects.filter(pk=registration.pk).update(status=Registration.Status.RELEASED)
        with patch("django.utils.timezone.now", return_value=START + timedelta(minutes=30)):
            page = client.get(self.url("participant_self"))
            self.assertContains(page, "座位已释放")
            self.assertNotContains(page, "退出报名")


class ParticipantRegistrationConcurrencyTests(SharedRosterFixture, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_two_authenticated_posts_compete_for_the_last_seat_without_duplicate_replay(self):
        people = [self.make_participant("0016"), self.make_participant("0017")]
        ready = Barrier(2)
        submissions = []
        with patch("django.utils.timezone.now", return_value=self.when_open):
            for person in people:
                token = str(uuid4())
                PersonalCredential.objects.create(
                    participant=person, token_digest=credential_digest(token), issued_by=self.organizer,
                )
                client = Client()
                page = reverse("participant_self", args=[self.activity.pk, person.pk])
                url = reverse("participant_signup", args=[self.activity.pk, person.pk])
                self.assertRedirects(client.post(
                    reverse("participant_entry", args=[self.activity.pk]), {"credential": token},
                ), page)
                form_data = client.get(page).context["signup_form"].initial
                submissions.append((client, url, form_data))

            def submit_in_connection(client, url, data):
                close_old_connections()
                try:
                    ready.wait(timeout=10)
                    return client.post(url, data).status_code
                finally:
                    connections.close_all()

            with ThreadPoolExecutor(max_workers=2) as pool:
                pending = [pool.submit(submit_in_connection, *submission) for submission in submissions]
                self.assertEqual([task.result(timeout=30) for task in pending], [302, 302])
            client, url, data = submissions[0]
            self.assertEqual(client.post(url, data).status_code, 302)

        results = Registration.objects.filter(participant__in=people).order_by("queue_sequence")
        self.assertEqual(list(results.values_list("queue_sequence", "status")), [
            (16, Registration.Status.CONFIRMED),
            (17, Registration.Status.WAITLISTED),
        ])
        self.assertEqual(seat_assignments(self.activity.pk).count(), 16)
        self.assertEqual(Registration.objects.filter(activity=self.activity).count(), 17)
