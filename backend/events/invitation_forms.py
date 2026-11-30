import re

from django import forms

from .forms import ParticipantEntryForm


class VacancyForm(forms.Form):
    seat_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    vacancy_round = forms.IntegerField(min_value=1, max_value=2**32 - 1)


class IssueInvitationForm(VacancyForm):
    expected_registration_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    request_id = forms.UUIDField()


class SkipInvitationForm(VacancyForm):
    participant_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    reason = forms.CharField(max_length=240)


class ReissueInvitationForm(forms.Form):
    invitation_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    request_id = forms.UUIDField()
    reason = forms.CharField(max_length=240)


class InvitationLinkField(forms.CharField):
    def __init__(self):
        super().__init__(
            label="邀请链接", max_length=512,
            widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false", "data-invite": ""}),
        )

    def clean(self, value):
        value = super().clean(value)
        fragment = value.rpartition("#")[2]
        token = fragment.removeprefix("invite=") if fragment.startswith("invite=") else value
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise forms.ValidationError("请粘贴负责人发给你的邀请链接。")
        return token


class EnterToRespondForm(ParticipantEntryForm):
    invite = InvitationLinkField()


class RespondInvitationForm(forms.Form):
    invite = InvitationLinkField()
    code = forms.RegexField(
        r"\A[0-9]{6}\Z", label="六位确认码", max_length=6,
        widget=forms.PasswordInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}),
        error_messages={"invalid": "请输入六位数字确认码。"},
    )
    decision = forms.ChoiceField(choices=(("accept", "接受"), ("decline", "拒绝")))
