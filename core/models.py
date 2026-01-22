from django.db import models
from django.utils import timezone
from django.core.validators import RegexValidator


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Client(TimeStampedModel):
    client_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    contact_email = models.EmailField(blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=["client_id"]),
            models.Index(fields=["name"]),
            models.Index(fields=["contact_email"]),
        ]
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.client_id})"


class Candidate(TimeStampedModel):
    candidate_id = models.CharField(max_length=64, unique=True)

    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    phone = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                regex=r"^\+\d{1,3}-\d{1,5}-\d{4,15}$",
                message="Phone must be in format +CCC-AREA-NUMBER (e.g. +385-91-1234567).",
            )
        ],
    )
    email = models.EmailField(blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=["candidate_id"]),
            models.Index(fields=["last_name", "first_name"]),
            models.Index(fields=["email"]),
            models.Index(fields=["phone"]),
        ]
        ordering = ["last_name", "first_name"]

    def __str__(self) -> str:
        return f"{self.last_name}, {self.first_name} ({self.candidate_id})"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class Job(TimeStampedModel):
    job_id = models.CharField(max_length=64, unique=True)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="jobs")
    title = models.CharField(max_length=255)
    location = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=["job_id"]),
            models.Index(fields=["title"]),
            models.Index(fields=["location"]),
        ]
        ordering = ["title"]

    def __str__(self) -> str:
        return f"{self.title} ({self.job_id})"


class PlacementStage(models.TextChoices):
    SOURCED = "SOURCED", "Sourced"
    PRESENTED = "PRESENTED", "Presented"
    INTERVIEW = "INTERVIEW", "Interview"
    NEGOTIATION = "NEGOTIATION", "Negotiation"
    DOCS_PENDING = "DOCS_PENDING", "Docs Pending"
    PERMIT_NEEDED = "PERMIT_NEEDED", "Permit Needed"
    READY_TO_WORK = "READY_TO_WORK", "Ready to Work"
    WORKING = "WORKING", "Working"
    FINISHED = "FINISHED", "Finished"
    REJECTED = "REJECTED", "Rejected"


class Placement(TimeStampedModel):
    placement_id = models.CharField(max_length=64, unique=True)

    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="placements")
    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="placements")
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="placements", blank=True, null=True)

    current_stage = models.CharField(
        max_length=32,
        choices=PlacementStage.choices,
        default=PlacementStage.SOURCED,
    )

    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=["placement_id"]),
            models.Index(fields=["current_stage"]),
        ]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.placement_id}"


class StageHistory(models.Model):
    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="stage_history")
    old_stage = models.CharField(max_length=32, choices=PlacementStage.choices)
    new_stage = models.CharField(max_length=32, choices=PlacementStage.choices)
    timestamp = models.DateTimeField(default=timezone.now)
    note = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        return f"{self.placement.placement_id}: {self.old_stage} -> {self.new_stage}"
