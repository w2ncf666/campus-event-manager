from datetime import UTC

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS
from django.utils import timezone

from .models import Activity


ACTIVITY_TIMES = {
    "registration_closes_at": "报名截止",
    "invitation_stops_at": "停发",
    "latest_confirmation_at": "最晚确认",
    "starts_at": "开场",
    "release_starts_at": "释放时点",
    "absence_at": "缺席判定",
    "ends_at": "活动结束",
}


def _validate_activity_time(value):
    try:
        utc_time = value.astimezone(UTC)
        timezone.localtime(value)
    except OverflowError as error:
        raise forms.ValidationError("此时点超出可保存或显示的范围。") from error
    if utc_time.year < 1000:
        raise forms.ValidationError("此时点超出可保存的范围。")


class ActivityTimeField(forms.DateTimeField):
    default_validators = [_validate_activity_time]


class ActivityPublishForm(forms.ModelForm):
    location = forms.CharField(label="地点", max_length=160)
    capacity = forms.IntegerField(label="容量", min_value=1, max_value=10_000)
    invitation_minutes = forms.IntegerField(label="邀请时限（分钟）", min_value=1, max_value=65_535)

    class Meta:
        model = Activity
        fields = ("title", "location", "capacity", "invitation_minutes", *ACTIVITY_TIMES)
        labels = {"title": "活动名称", **ACTIVITY_TIMES}
        field_classes = dict.fromkeys(ACTIVITY_TIMES, ActivityTimeField)
        widgets = {
            field: forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M:%S", attrs={"type": "datetime-local", "step": 1}
            )
            for field in ACTIVITY_TIMES
        }
        error_messages = {
            NON_FIELD_ERRORS: {
                None: "请按表单顺序安排各时点，缺席判定须早于活动结束。",
            },
        }


class IssueCredentialForm(forms.Form):
    participant_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    previous_credential_id = forms.IntegerField(min_value=0, max_value=2**63 - 1)


class ParticipantEntryForm(forms.Form):
    credential = forms.CharField(
        label="个人凭证",
        max_length=128,
        widget=forms.PasswordInput(attrs={"autocomplete": "off"}),
    )


class ParticipantSignupForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput)
    previous_registration_id = forms.IntegerField(
        min_value=0, max_value=2**63 - 1, widget=forms.HiddenInput
    )


class ParticipantWithdrawalForm(forms.Form):
    registration_id = forms.IntegerField(
        min_value=1, max_value=2**63 - 1, widget=forms.HiddenInput
    )
