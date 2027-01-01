from datetime import timedelta

from django import forms
from django.contrib.auth.forms import BaseUserCreationForm
from django.utils import timezone

from .models import Event, RegistrationPolicy, User


class Signup(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ("email",)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email


class TeamForm(forms.Form):
    prefix = forms.CharField(max_length=5, label="Team ID", help_text="1–5 letters or digits. Permanent and unique.")
    name = forms.CharField(max_length=30, label="Team name")


class RobotForm(forms.Form):
    digit = forms.IntegerField(min_value=0, max_value=9, label="Robot number (0–9)")
    name = forms.CharField(max_length=15, label="Robot name")


class AccessForm(forms.Form):
    email = forms.EmailField(label="Member email")
    scope = forms.ChoiceField(choices=[("selected", "Selected robots"), ("team", "Entire team"),
                                      ("remove", "Remove access")])
    robots = forms.MultipleChoiceField(required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, robots, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["robots"].choices = [(r.pk, f"{r.identifier} · {r.name}") for r in robots]

    def clean_email(self):
        member = User.objects.filter(email=self.cleaned_data["email"].lower(), is_active=True).first()
        if not member:
            raise forms.ValidationError("Ask this member to create an account first.")
        return member

    def clean(self):
        data = super().clean()
        if data.get("scope") == "selected" and not data.get("robots"):
            self.add_error("robots", "Choose at least one robot.")
        return data


class EventForm(forms.ModelForm):
    game = forms.ChoiceField(choices=[("OVERLOAD", "OVERLOAD"), ("LIFTOFF", "LIFTOFF")])

    class Meta:
        model = Event
        fields = ("name", "game", "date", "location", "description")
        labels = {"name": "Event name", "date": "Competition date"}
        widgets = {"date": forms.DateInput(attrs={"type": "date"}),
                   "description": forms.Textarea(attrs={"rows": 3})}


class PolicyForm(forms.ModelForm):
    per_team = forms.IntegerField(label="Robots per team", min_value=1, max_value=10)

    class Meta:
        model = RegistrationPolicy
        fields = ("opens", "closes", "capacity", "per_team", "automatic", "waitlist")
        labels = {"opens": "Opens (UTC)", "closes": "Closes (UTC)", "capacity": "Capacity",
                  "automatic": "Automatically accept eligible robots",
                  "waitlist": "Allow a waitlist when a limit is reached"}
        widgets = {k: forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type":"datetime-local"})
                   for k in ("opens", "closes")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            now = timezone.now()
            self.initial.update(opens=now, closes=now + timedelta(days=7), capacity=24, per_team=3)

    def clean(self):
        data = super().clean()
        if data.get("opens") and data.get("closes") and data["opens"] >= data["closes"]:
            self.add_error("closes", "Choose a time after registration opens.")
        if "per_team" in data and "capacity" in data and data["per_team"] > data["capacity"]:
            self.add_error("per_team", "Robots per team cannot exceed the event capacity.")
        return data
