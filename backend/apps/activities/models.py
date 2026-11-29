from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.businesses.models import Business
from apps.organizations.models import Contact, Organization
from apps.sales.models import Opportunity


class Activity(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="activities"
    )
    class Kind(models.TextChoices):
        CALL = "call", "Call"
        EMAIL = "email", "Email"
        MEETING = "meeting", "Meeting"
        TASK = "task", "Task"
        NOTE = "note", "Note"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    subject = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    organization = models.ForeignKey(
        Organization, blank=True, null=True, on_delete=models.CASCADE, related_name="activities"
    )
    contact = models.ForeignKey(
        Contact, blank=True, null=True, on_delete=models.CASCADE, related_name="activities"
    )
    opportunity = models.ForeignKey(
        Opportunity, blank=True, null=True, on_delete=models.CASCADE, related_name="activities"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="activities"
    )
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(organization__isnull=False)
                    | Q(contact__isnull=False)
                    | Q(opportunity__isnull=False)
                ),
                name="activity_has_crm_parent",
            )
        ]
        indexes = [models.Index(fields=["owner", "-occurred_at"], name="activity_owner_date_idx")]

    def clean(self):
        super().clean()
        if self.contact_id and self.organization_id:
            if self.contact.organization_id != self.organization_id:
                raise ValidationError({"contact": "Contact must belong to this organization."})
        if self.opportunity_id and self.organization_id:
            if self.opportunity.organization_id != self.organization_id:
                raise ValidationError(
                    {"opportunity": "Opportunity must belong to this organization."}
                )

    def __str__(self):
        return self.subject
