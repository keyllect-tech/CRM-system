from django.conf import settings
from django.db import models

from apps.businesses.models import Business
from apps.organizations.models import Contact, Organization


class Opportunity(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="opportunities"
    )
    class Stage(models.TextChoices):
        LEAD = "lead", "Lead"
        QUALIFIED = "qualified", "Qualified"
        PROPOSAL = "proposal", "Proposal"
        NEGOTIATION = "negotiation", "Negotiation"
        WON = "won", "Won"
        LOST = "lost", "Lost"

    name = models.CharField(max_length=200)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="opportunities"
    )
    primary_contact = models.ForeignKey(
        Contact,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="opportunities",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="opportunities"
    )
    stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.LEAD)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    expected_close_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "name"]
        indexes = [
            models.Index(fields=["owner", "stage"], name="opp_owner_stage_idx"),
            models.Index(fields=["organization", "stage"], name="opp_org_stage_idx"),
        ]

    def clean(self):
        super().clean()
        if (
            self.primary_contact_id
            and self.organization_id
            and self.primary_contact.organization_id != self.organization_id
        ):
            from django.core.exceptions import ValidationError

            raise ValidationError({"primary_contact": "Contact must belong to this organization."})

    def __str__(self):
        return self.name
