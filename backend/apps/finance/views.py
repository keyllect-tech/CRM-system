from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.response import Response

from apps.businesses.permissions import HasBusinessCapability
from apps.finance.models import Expense, FinancialTransaction
from apps.finance.serializers import (
    ExpenseCreateSerializer,
    FinancialTransactionSerializer,
)
from apps.operations.models import AuditLog


class FinancePermission(HasBusinessCapability):
    capabilities_by_action = {
        "list": "finance.reports.view",
        "retrieve": "finance.reports.view",
        "create": "finance.manage",
    }


class FinancialTransactionViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = FinancialTransactionSerializer
    permission_classes = [FinancePermission]

    def get_queryset(self):
        return (
            FinancialTransaction.objects.filter(
                business=self.request.business_membership.business
            )
            .select_related("recorded_by", "expense__supplier", "payment")
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = ExpenseCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        business = request.business_membership.business
        record = FinancialTransaction.objects.create(
            business=business,
            kind=FinancialTransaction.Kind.EXPENSE,
            amount=values["amount"],
            currency=values["currency"],
            occurred_at=timezone.now(),
            reference=values.get("reference", ""),
            description=values.get("description", ""),
            recorded_by=request.user,
        )
        Expense.objects.create(
            transaction=record,
            category=values["category"],
            supplier=values.get("supplier"),
            receipt_reference=values.get("receipt_reference", ""),
        )
        AuditLog.objects.create(
            business=business,
            actor=request.user,
            action=AuditLog.Action.CREATE,
            entity_type="Expense",
            entity_id=str(record.pk),
            changes={"amount": str(record.amount), "currency": record.currency},
        )
        return Response(
            self.get_serializer(record).data, status=status.HTTP_201_CREATED
        )
