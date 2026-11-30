from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .forms import ACTIVITY_TIMES
from .models import Activity, ActivityStaff, Participant, Registration, Seat
from .seats import available_seats
from .signups import SignupError, submit_registration


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ActivityPublishingTests(TestCase):
    valid_data = {
        "title": "羽毛球模拟活动",
        "location": "体育馆 2 号场",
        "capacity": 5,
        "registration_closes_at": "2026-11-26T22:00",
        "invitation_stops_at": "2026-11-28T12:00",
        "latest_confirmation_at": "2026-11-28T13:30",
        "starts_at": "2026-11-28T14:00",
        "release_starts_at": "2026-11-28T14:30",
        "absence_at": "2026-11-28T15:00",
        "ends_at": "2026-11-28T16:00",
        "invitation_minutes": 120,
    }

    @classmethod
    def setUpTestData(cls):
        draft_times = {
            field: datetime.fromisoformat(cls.valid_data[field] + "+08:00")
            for field in ACTIVITY_TIMES
        }
        cls.activity = Activity.objects.create(
            title="本场草稿", location="草稿场地", capacity=8, **draft_times
        )
        cls.other_activity = Activity.objects.create(title="另一场草稿", capacity=3, **draft_times)
        users = get_user_model().objects
        cls.organizer = users.create_user(username="organizer", password="test-password")
        cls.other_organizer = users.create_user(username="other-organizer")
        cls.check_in = users.create_user(username="check-in")
        ActivityStaff.objects.bulk_create(
            [
                ActivityStaff(activity=cls.activity, user=cls.organizer, role="organizer"),
                ActivityStaff(activity=cls.other_activity, user=cls.other_organizer, role="organizer"),
                ActivityStaff(activity=cls.activity, user=cls.check_in, role="check_in"),
            ]
        )

    def setUp(self):
        self.url = reverse("activity_publishing", args=[self.activity.pk])

    def assert_draft_unchanged(self):
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.title, "本场草稿")
        self.assertEqual(self.activity.location, "草稿场地")
        self.assertEqual(self.activity.capacity, 8)
        self.assertFalse(self.activity.seat_set.exists())

    def test_login_and_publish_a_mock_activity_with_five_seats(self):
        self.client = Client(enforce_csrf_checks=True)
        login = self.client.get(self.url, follow=True)
        self.assertContains(login, "工作人员登录")
        response = self.client.post(
            reverse("login"),
            {
                "username": self.organizer.username,
                "password": "test-password",
                "next": self.url,
                "csrfmiddlewaretoken": self.client.cookies["csrftoken"].value,
            },
            follow=True,
        )
        self.assertContains(response, "待发布")
        self.assertContains(response, 'type="datetime-local"')
        response = self.client.post(
            self.url,
            {**self.valid_data, "csrfmiddlewaretoken": self.client.cookies["csrftoken"].value},
            follow=True,
        )
        self.assertContains(response, "已发布，已创建 5 个席位。")
        self.assertContains(response, self.valid_data["title"])
        self.assertContains(response, self.valid_data["location"])
        self.assertContains(response, "2026-11-28 14:00:00")
        self.assertNotContains(response, "发布活动</button>")
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.capacity, 5)
        self.assertEqual(self.activity.starts_at, datetime.fromisoformat("2026-11-28T06:00+00:00"))
        seats = list(available_seats(self.activity.pk).values_list("number", "vacancy_round"))
        self.assertEqual(seats, [(number, 1) for number in range(1, 6)])
        self.assertEqual(self.activity.seat_set.count(), 5)

    def test_invalid_times_and_capacity_are_rejected_without_mutation(self):
        self.client.force_login(self.organizer)
        cases = (
            {"latest_confirmation_at": "2026-11-28T14:01"},
            {"ends_at": self.valid_data["absence_at"]},
            {"registration_closes_at": "0001-01-01T00:00"},
            {"ends_at": "9999-12-31T23:59+00:00"},
            {"invitation_minutes": 0},
            {"invitation_minutes": -1},
            {"invitation_minutes": 65_536},
            {"capacity": 0},
            {"capacity": 2_147_483_647},
        )
        for changes in cases:
            with self.subTest(changes=changes):
                response = self.client.post(self.url, {**self.valid_data, **changes})
                self.assertContains(response, "待发布", status_code=400)
                self.assert_draft_unchanged()

    def test_draft_does_not_accept_registrations(self):
        participant = Participant.objects.create(
            activity=self.activity, name="模拟报名者", student_number="0001"
        )
        with self.assertRaisesMessage(SignupError, "This activity has not been published."):
            submit_registration(self.activity.pk, participant.pk, request_id=uuid4())
        self.assertFalse(Registration.objects.filter(activity=self.activity).exists())

    def test_incomplete_seats_are_reported_without_modifying_existing_data(self):
        self.client.force_login(self.organizer)
        seat = Seat.objects.create(activity=self.activity, number=1)
        response = self.client.post(self.url, self.valid_data, follow=True)
        self.assertContains(response, "现有席位与活动容量不一致", status_code=409)
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.capacity, 8)
        self.assertEqual(list(self.activity.seat_set.all()), [seat])

    def test_other_activity_organizer_and_same_activity_check_in_are_denied(self):
        for account in (self.other_organizer, self.check_in):
            with self.subTest(username=account.username):
                self.client.force_login(account)
                activities = self.client.get(reverse("organizer_activities"))
                self.assertNotContains(activities, self.activity.title)
                self.assertEqual(self.client.get(self.url).status_code, 403)
                self.assertEqual(self.client.post(self.url, self.valid_data).status_code, 403)
                self.assert_draft_unchanged()

    def test_unauthenticated_and_missing_csrf_posts_cannot_publish(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(self.url, follow=True)
        response = self.client.post(
            self.url,
            {**self.valid_data, "csrfmiddlewaretoken": self.client.cookies["csrftoken"].value},
        )
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.post(self.url, self.valid_data).status_code, 403)
        self.assert_draft_unchanged()

    def test_resubmitting_keeps_the_original_configuration_and_seats(self):
        self.client.force_login(self.organizer)
        self.assertRedirects(self.client.post(self.url, self.valid_data), self.url)
        original_seats = list(self.activity.seat_set.order_by("number").values_list("pk", flat=True))
        changed = {**self.valid_data, "location": "另一地点", "capacity": 3}
        self.assertRedirects(self.client.post(self.url, changed), self.url)
        self.activity.refresh_from_db()
        self.assertEqual(self.activity.location, self.valid_data["location"])
        self.assertEqual(self.activity.capacity, 5)
        self.assertEqual(
            list(self.activity.seat_set.order_by("number").values_list("pk", flat=True)), original_seats
        )

    def test_seat_write_failure_rolls_back_the_entire_publication(self):
        self.client.force_login(self.organizer)
        create_seats = Seat.objects.bulk_create

        def fail_after_insert(seats):
            create_seats(seats)
            raise IntegrityError("模拟席位写入失败")

        with patch("events.views.Seat.objects.bulk_create", side_effect=fail_after_insert):
            with self.assertRaisesMessage(IntegrityError, "模拟席位写入失败"):
                self.client.post(self.url, self.valid_data)
        self.assert_draft_unchanged()
