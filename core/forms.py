from django import forms
from django.forms import ModelForm

from core.models import Candidate


class CSVImportForm(forms.Form):
    clients_csv = forms.FileField(required=False)
    candidates_csv = forms.FileField(required=False)
    jobs_csv = forms.FileField(required=False)
    placements_csv = forms.FileField(required=False)

    def clean(self):
        cleaned = super().clean()
        if not any(
            cleaned.get(k)
            for k in ["clients_csv", "candidates_csv", "jobs_csv", "placements_csv"]
        ):
            raise forms.ValidationError("Upload at least one CSV.")
        return cleaned


class CandidateForm(ModelForm):
    """
    Full edit form – ALL fields editable.
    Used on candidate detail page.
    """
    class Meta:
        model = Candidate
        fields = "__all__"


class CreateCandidateForm(ModelForm):
    """
    Minimal form for manual creation.
    Used on 'Add candidate' page.
    """
    class Meta:
        model = Candidate
        fields = [
            "candidate_id",
            "first_name",
            "last_name",
            "email",
            "phone",
        ]

    def clean_phone(self):
        phone = self.cleaned_data.get("phone")
        if not phone:
            return phone

        # Normalize to +CCC-AREA-NUMBER
        phone = phone.strip().replace(" ", "-")
        while "--" in phone:
            phone = phone.replace("--", "-")
        return phone
