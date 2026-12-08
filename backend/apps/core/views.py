from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.db.utils import DatabaseError
from django.db.models import Count, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.businesses.permissions import HasBusinessCapability
from apps.commerce.models import Order
from apps.customers.models import Customer
from apps.finance.models import FinancialTransaction
from apps.inventory.models import Product, StockMovement


class HealthThrottle(AnonRateThrottle):
    scope = "health"
    rate = "60/minute"


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [HealthThrottle]

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except DatabaseError:
            return Response({"status": "unhealthy", "database": "unavailable"}, status=503)
        return Response({"status": "ok", "database": "ok"})


class TestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok", "message": "API is available."})


class DashboardView(APIView):
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {"get": "dashboard.view"}

    def get(self, request):
        business = request.business_membership.business
        today = timezone.localdate()
        month_start = today.replace(day=1)
        seven_days_ago = today - timedelta(days=6)

        revenue_by_currency = list(
            FinancialTransaction.objects.filter(
                business=business,
                kind=FinancialTransaction.Kind.PAYMENT,
                occurred_at__date__gte=month_start,
            )
            .values("currency")
            .annotate(amount=Sum("amount"))
            .order_by("currency")
        )
        daily_values = (
            FinancialTransaction.objects.filter(
                business=business,
                kind=FinancialTransaction.Kind.PAYMENT,
                occurred_at__date__gte=seven_days_ago,
            )
            .annotate(day=TruncDate("occurred_at"))
            .values("day", "currency")
            .annotate(amount=Sum("amount"))
        )
        daily_index = {}
        for value in daily_values:
            daily_index.setdefault(value["day"], {})[value["currency"]] = value[
                "amount"
            ]
        daily_sales = [
            {
                "date": (seven_days_ago + timedelta(days=index)).isoformat(),
                "UZS": str(
                    daily_index.get(seven_days_ago + timedelta(days=index), {}).get(
                        "UZS", Decimal("0.00")
                    )
                ),
                "USD": str(
                    daily_index.get(seven_days_ago + timedelta(days=index), {}).get(
                        "USD", Decimal("0.00")
                    )
                ),
            }
            for index in range(7)
        ]
        inbound = StockMovement.objects.filter(
            business=business, destination_warehouse__active=True
        ).aggregate(total=Coalesce(Sum("quantity"), Value(0)))["total"]
        outbound = StockMovement.objects.filter(
            business=business, source_warehouse__active=True
        ).aggregate(total=Coalesce(Sum("quantity"), Value(0)))["total"]

        return Response(
            {
                "customers_count": Customer.objects.filter(business=business).count(),
                "orders_month_count": Order.objects.filter(
                    business=business,
                    created_at__date__gte=month_start,
                )
                .exclude(status=Order.Status.CANCELLED)
                .count(),
                "active_products_count": Product.objects.filter(
                    business=business, active=True
                ).count(),
                "stock_units": inbound - outbound,
                "revenue_by_currency": [
                    {"currency": item["currency"], "amount": str(item["amount"])}
                    for item in revenue_by_currency
                ],
                "daily_sales": daily_sales,
            }
        )


class SalesReportView(APIView):
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {"get": "reports.view"}

    def get(self, request):
        business = request.business_membership.business
        start = timezone.localdate() - timedelta(days=29)
        orders = (
            Order.objects.filter(
                business=business,
                created_at__date__gte=start,
            )
            .exclude(status=Order.Status.CANCELLED)
            .annotate(day=TruncDate("created_at"))
            .values("day", "currency")
            .annotate(order_count=Count("id"))
            .order_by("day", "currency")
        )
        payments = (
            FinancialTransaction.objects.filter(
                business=business,
                kind=FinancialTransaction.Kind.PAYMENT,
                occurred_at__date__gte=start,
            )
            .annotate(day=TruncDate("occurred_at"))
            .values("day", "currency")
            .annotate(amount=Sum("amount"))
            .order_by("day", "currency")
        )
        return Response(
            {
                "from": start.isoformat(),
                "orders": [
                    {
                        "date": item["day"].isoformat(),
                        "currency": item["currency"],
                        "count": item["order_count"],
                    }
                    for item in orders
                ],
                "payments": [
                    {
                        "date": item["day"].isoformat(),
                        "currency": item["currency"],
                        "amount": str(item["amount"]),
                    }
                    for item in payments
                ],
            }
        )
