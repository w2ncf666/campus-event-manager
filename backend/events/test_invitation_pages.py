from io import BytesIO
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from openpyxl import load_workbook

from .models import ActivityStaff, Attendance, Invitation, Registration, VacancySkip
from .seats import active_holds, available_seats, seat_assignments
from .test_invitations import InvitationFixture, event_time


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class InvitationPageTests(InvitationFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.staff = Client()
        self.staff.force_login(self.organizer)
        self.organizer_credentials = reverse("participant_credentials", args=[self.activity.pk])
        self.student_entry = reverse("participant_entry", args=[self.activity.pk])

    def url(self, action):
        return reverse(f"invitations:{action}", args=[self.activity.pk])

    def issue_payload(self, preview):
        seat = preview.context["seat"]
        return {
            "seat_id": seat.pk,
            "vacancy_round": seat.vacancy_round,
            "expected_registration_id": preview.context["candidate"].pk,
            "request_id": str(preview.context["issue_request_id"]),
        }

    def offer(self, seat):
        preview = self.staff.get(self.url("manage"), {"seat": seat.pk})
        return self.staff.post(self.url("issue"), self.issue_payload(preview))

    def credential_for(self, person, previous_id=0):
        response = self.staff.post(self.organizer_credentials, {
            "participant_id": person.pk, "previous_credential_id": previous_id,
        })
        self.assertEqual(response.status_code, 200)
        return response.context["receipt"].token, person.personalcredential_set.latest("pk").pk

    def student(self, person):
        token, _ = self.credential_for(person)
        student = Client()
        self.assertRedirects(
            student.post(self.student_entry, {"credential": token}),
            reverse("participant_self", args=[self.activity.pk, person.pk]),
        )
        return student

    def reply(self, student, receipt, *, decision="accept", code=None):
        return student.post(self.url("respond"), {
            "decision": decision,
            "invite": receipt.context["invitation_link"],
            "code": receipt.context["code"] if code is None else code,
        })

    def test_first_invitation_uses_selected_vacancy_and_replay_cannot_make_another_hold(self):
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            home = self.staff.get(reverse("organizer_activities"))
            self.assertContains(home, self.url("manage"))
            preview = self.staff.get(self.url("manage"), {"seat": self.second_seat.pk})
            self.assertContains(preview, self.a.name)
            payload = self.issue_payload(preview)
            receipt = self.staff.post(self.url("issue"), payload)
            self.assertContains(receipt, "候补邀请已发出")
            self.assertIn("no-store", receipt.headers["Cache-Control"])
            link = urlsplit(receipt.context["invitation_link"])
            self.assertEqual(link.path, self.url("respond"))
            self.assertEqual(link.query, "")
            self.assertRegex(link.fragment, r"^invite=[A-Za-z0-9_-]{43}$")
            self.assertRegex(receipt.context["code"], r"^[0-9]{6}$")

            updated = self.staff.get(self.url("manage"))
            self.assertNotContains(updated, link.fragment)
            self.assertEqual(updated.context["candidate"].participant_id, self.b.pk)
            self.assertEqual(self.staff.post(self.url("issue"), payload).status_code, 409)
            holds = active_holds(self.activity.pk, event_time(11, 50))
            self.assertEqual(list(holds.values_list("seat_id", flat=True)), [self.second_seat.pk])

    def test_staff_endpoints_require_same_activity_role_and_csrf(self):
        self.assertRedirects(
            Client().get(self.url("manage")),
            f"{reverse('login')}?next={self.url('manage')}",
        )
        ordinary = get_user_model().objects.create_user(username="check-in-only")
        ActivityStaff.objects.create(activity=self.activity, user=ordinary, role=ActivityStaff.Role.CHECK_IN)
        denied = Client()
        denied.force_login(ordinary)
        self.assertEqual(denied.get(self.url("manage")).status_code, 403)
        for action in ("issue", "skip", "reissue"):
            self.assertEqual(denied.post(self.url(action)).status_code, 403)
            self.assertEqual(self.staff.get(self.url(action)).status_code, 405)

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.organizer)
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            board = csrf_client.get(self.url("manage"))
            data = self.issue_payload(board)
            self.assertEqual(csrf_client.post(self.url("issue"), data).status_code, 403)
            self.assertFalse(Invitation.objects.exists())
            data["csrfmiddlewaretoken"] = csrf_client.cookies["csrftoken"].value
            self.assertContains(csrf_client.post(self.url("issue"), data), "已发出")

    def test_skipping_active_hold_in_one_vacancy_preserves_priority_in_another(self):
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            first = self.offer(self.first_seat).context["invitation"]
            result = self.staff.post(self.url("skip"), {
                "seat_id": self.first_seat.pk, "vacancy_round": self.first_seat.vacancy_round,
                "participant_id": self.a.pk, "reason": "本轮联系不上",
            })
            self.assertRedirects(result, f"{self.url('manage')}?seat={self.first_seat.pk}")
            first.refresh_from_db()
            self.assertEqual(first.status, Invitation.Status.VOID)
            self.assertEqual(VacancySkip.objects.get(participant=self.a).reason, "本轮联系不上")
            first_page = self.staff.get(self.url("manage"), {"seat": self.first_seat.pk})
            second_page = self.staff.get(self.url("manage"), {"seat": self.second_seat.pk})
            self.assertEqual(first_page.context["candidate"].participant_id, self.b.pk)
            self.assertEqual(second_page.context["candidate"].participant_id, self.a.pk)
            self.assertEqual(second_page.context["candidate"].queue_sequence, 1)

    def test_reissue_preserves_seat_expiry_and_cooldown_and_stops_at_cutoff(self):
        student = self.student(self.a)
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            initial = self.offer(self.first_seat)
            wrong_code = "000001" if initial.context["code"] == "000000" else "000000"
            for _ in range(4):
                self.assertEqual(self.reply(student, initial, code=wrong_code).status_code, 400)
            self.assertEqual(self.reply(student, initial, code=wrong_code).status_code, 429)
        original = initial.context["invitation"]

        with patch("django.utils.timezone.now", return_value=event_time(11, 51)):
            result = self.staff.post(self.url("reissue"), {
                "invitation_id": original.pk, "request_id": str(uuid4()), "reason": "重新私发",
            })
            self.assertContains(result, "候补邀请已换发")
            replacement = result.context["invitation"]
            self.assertEqual(replacement.replaces_id, original.pk)
            self.assertEqual(replacement.seat_id, original.seat_id)
            self.assertEqual(replacement.registration_id, original.registration_id)
            self.assertEqual(replacement.expires_at, event_time(13, 30))
            self.assertNotEqual(result.context["invitation_link"], initial.context["invitation_link"])
            self.assertNotEqual(result.context["code"], initial.context["code"])
            self.assertEqual(self.reply(student, initial).status_code, 400)
            self.assertEqual(self.reply(student, result).status_code, 429)
            self.assertEqual(active_holds(self.activity.pk, event_time(11, 51)).count(), 1)

        with patch("django.utils.timezone.now", return_value=event_time(12, 0)):
            stopped = self.staff.post(self.url("reissue"), {
                "invitation_id": replacement.pk, "request_id": str(uuid4()), "reason": "重发",
            })
            self.assertContains(stopped, "已到停发时间", status_code=409)
            self.assertEqual(Invitation.objects.count(), 2)
            self.assertContains(self.reply(student, result), "已接受邀请")

    def test_invitation_page_can_open_personal_session_and_accept_on_original_seat(self):
        token, _ = self.credential_for(self.a)
        student = Client()
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            receipt = self.offer(self.first_seat)
        with patch("django.utils.timezone.now", return_value=event_time(13, 29, 59)):
            self.assertContains(student.get(self.url("respond")), "验证本人凭证")
            login = student.post(self.url("respond"), {
                "action": "enter", "invite": receipt.context["invitation_link"], "credential": token,
            })
            self.assertContains(login, "接受邀请")
            self.assertNotContains(login, token)
            self.assertIn("no-store", login.headers["Cache-Control"])
            me = reverse("participant_self", args=[self.activity.pk, self.a.pk])
            self.assertContains(student.get(me), "处理候补邀请")
            for _ in range(2):
                self.assertContains(self.reply(student, receipt), "已接受邀请")
            self.assertContains(student.get(me), "报名状态：线上正式")
        self.first_seat.refresh_from_db()
        self.assertEqual(self.first_seat.occupant_id, self.a.pk)
        self.assertEqual(list(seat_assignments(self.activity.pk).values_list("occupant_id", flat=True)), [self.a.pk])

    def test_receipt_failure_rolls_back_issue_and_reissue(self):
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            data = self.issue_payload(self.staff.get(self.url("manage")))
            with patch("events.invitation_views._invitation_receipt", side_effect=RuntimeError("receipt failed")):
                with self.assertRaisesMessage(RuntimeError, "receipt failed"):
                    self.staff.post(self.url("issue"), data)
            self.assertFalse(Invitation.objects.exists())

            initial = self.staff.post(self.url("issue"), data).context["invitation"]
            with patch("events.invitation_views._invitation_receipt", side_effect=RuntimeError("receipt failed")):
                with self.assertRaisesMessage(RuntimeError, "receipt failed"):
                    self.staff.post(self.url("reissue"), {
                        "invitation_id": initial.pk, "request_id": str(uuid4()), "reason": "联系失败",
                    })
            initial.refresh_from_db()
            self.assertEqual(initial.status, Invitation.Status.PENDING)
            self.assertEqual(Invitation.objects.count(), 1)

    def test_other_student_and_rotated_personal_session_cannot_accept(self):
        peer = self.student(self.b)
        token, old_id = self.credential_for(self.a)
        old = Client()
        self.assertEqual(old.post(self.student_entry, {"credential": token}).status_code, 302)
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            receipt = self.offer(self.first_seat)
            self.assertEqual(self.reply(peer, receipt).status_code, 400)
            current_token, _ = self.credential_for(self.a, old_id)
            self.assertEqual(self.reply(old, receipt).status_code, 403)
            self.first_seat.refresh_from_db()
            self.assertIsNone(self.first_seat.occupant_id)
            self.assertEqual(Invitation.objects.get().status, Invitation.Status.PENDING)
            self.assertEqual(old.post(self.student_entry, {"credential": current_token}).status_code, 302)
            self.assertContains(self.reply(old, receipt), "已接受邀请")

    def test_decline_and_hard_expiry_release_shared_vacancies(self):
        a = self.student(self.a)
        b = self.student(self.b)
        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            a_receipt = self.offer(self.first_seat)
            b_receipt = self.offer(self.second_seat)
        with patch("django.utils.timezone.now", return_value=event_time(13, 29, 59)):
            self.assertContains(self.reply(a, a_receipt, decision="decline"), "已拒绝邀请")
            self.assertEqual(list(available_seats(self.activity.pk)), [self.first_seat])
        with patch("django.utils.timezone.now", return_value=event_time(13, 30)):
            self.assertEqual(list(available_seats(self.activity.pk)), [self.first_seat, self.second_seat])
            self.assertContains(self.reply(b, b_receipt), "邀请已到期", status_code=410)
        self.assertFalse(seat_assignments(self.activity.pk).exists())
        self.assertEqual(
            set(Registration.objects.values_list("status", flat=True)),
            {Registration.Status.ONSITE_ONLY},
        )

    def test_invitation_page_handoff_to_onsite_and_excel(self):
        def onsite_url(name, *ids):
            return reverse(f"onsite:{name}", args=(self.activity.pk, *ids))

        checker, finance = Client(), Client()
        for client, role in (
            (checker, ActivityStaff.Role.CHECK_IN), (finance, ActivityStaff.Role.FINANCE)
        ):
            staff_user = get_user_model().objects.create_user(username=f"handoff-{role}")
            ActivityStaff.objects.create(activity=self.activity, user=staff_user, role=role)
            client.force_login(staff_user)
        student = self.student(self.a)

        with patch("django.utils.timezone.now", return_value=event_time(11, 50)):
            first_invite = self.offer(self.first_seat)
            unanswered = self.offer(self.second_seat).context["invitation"]
        with patch("django.utils.timezone.now", return_value=event_time(13, 29, 59)):
            self.assertContains(self.reply(student, first_invite), "已接受邀请")
            self.assertContains(checker.get(onsite_url("roster")), self.a.name)
            self.first_seat.refresh_from_db()
            self.assertEqual(self.first_seat.occupant_id, self.a.pk)
            self.assertFalse(available_seats(self.activity.pk).exists())
        with patch("django.utils.timezone.now", return_value=event_time(13, 30)):
            self.assertEqual(list(available_seats(self.activity.pk)), [self.second_seat])
            self.assertFalse(Attendance.objects.exists())
        with patch("django.utils.timezone.now", return_value=event_time(14, 0)):
            roster = onsite_url("roster")
            self.assertRedirects(checker.post(onsite_url("sign_in", self.a.pk)), roster)
            self.assertRedirects(checker.post(onsite_url("arrival"), {
                "student_number": self.b.student_number, "name": self.b.name, "request_id": uuid4(),
            }), roster)
            self.assertContains(checker.get(roster), "现场候补")
            self.assertRedirects(checker.post(onsite_url("admit", self.b.pk)), roster)
            self.assertEqual(Attendance.objects.get(participant=self.b).seat_id, self.second_seat.pk)
        unanswered.refresh_from_db()
        self.assertEqual(unanswered.status, Invitation.Status.EXPIRED)

        with patch("django.utils.timezone.now", return_value=event_time(16, 0)):
            exported = finance.get(onsite_url("export"))
        self.assertEqual(exported.status_code, 200)
        workbook = load_workbook(BytesIO(exported.content), read_only=True)
        try:
            header, *rows = workbook["出席明细"].values
        finally:
            workbook.close()
        self.assertEqual(len(rows), 2)
        attendance_rows = [dict(zip(header, values)) for values in rows]
        details = {row["学号"]: row for row in attendance_rows}
        self.assertEqual(details[self.a.student_number]["最终入场方式"], "线上正式")
        self.assertEqual(details[self.b.student_number]["最终入场方式"], "现场候补")
        self.assertTrue(all(item["最终出席"] == "出席" for item in details.values()))
