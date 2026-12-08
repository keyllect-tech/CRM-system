from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from apps.businesses.models import Business, BusinessMembership
from apps.commerce.models import Order
from apps.customers.models import Customer
from apps.finance.models import FinancialTransaction, Payment
from apps.inventory.models import Product, StockMovement, Warehouse


class StoreOperationsApiTests(APITestCase):
    def setUp(self):
        self.business = Business.objects.get(slug="storepcshop")
        self.admin = self._member("admin-sales", BusinessMembership.Role.ADMIN)
        self.manager = self._member("manager-sales", BusinessMembership.Role.MANAGER)
        self.cashier = self._member("cashier-sales", BusinessMembership.Role.CASHIER)
        self.storekeeper = self._member(
            "storekeeper-sales", BusinessMembership.Role.STOREKEEPER
        )
        self.warehouse = Warehouse.objects.filter(
            business=self.business, active=True
        ).first()
        if self.warehouse is None:
            self.warehouse = Warehouse.objects.create(
                business=self.business,
                name="Main sales warehouse",
                code="SALES-MAIN",
            )
        self.product = Product.objects.create(
            business=self.business,
            sku="SALES-001",
            name="Test product",
            unit_price=Decimal("100.00"),
            currency="UZS",
        )
        self.customer = Customer.objects.create(
            business=self.business,
            owner=self.admin,
            name="Test customer",
        )
        self.client = APIClient()

    def _member(self, username, role):
        user = get_user_model().objects.create_user(
            username=username, password="D0nt-use-this-test-password!"
        )
        BusinessMembership.objects.create(
            business=self.business, user=user, role=role
        )
        return user

    def _authenticate(self, user):
        self.client.force_authenticate(user)

    def _receive(self, quantity):
        inventory_client = APIClient()
        inventory_client.force_authenticate(self.storekeeper)
        response = inventory_client.post(
            reverse("stock-movement-list"),
            {
                "product": self.product.pk,
                "kind": StockMovement.Kind.RECEIPT,
                "quantity": quantity,
                "destination_warehouse": self.warehouse.pk,
                "unit_cost": "60.00",
                "reference": "purchase-test",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response

    def _sale_payload(self, quantity=2, initial_payment="50.00"):
        return {
            "customer": self.customer.pk,
            "currency": "UZS",
            "discount_amount": "0.00",
            "initial_payment_amount": initial_payment,
            "payment_method": "cash",
            "items": [{"product": self.product.pk, "quantity": quantity}],
        }

    @override_settings(STOREFRONT_CATALOG_ENABLED=True, STOREFRONT_ORDER_OWNER="admin-sales")
    def test_public_checkout_has_server_price_and_staff_fulfils_once(self):
        self._receive(5)
        website = APIClient()
        checkout = reverse("storefront-checkout")
        key = str(uuid4())
        body = {
            "name": "Website customer", "phone": "+998901234567", "address": "Test address",
            "items": [{"product": self.product.pk, "quantity": 2, "price": 1}],
        }
        self.assertEqual(website.post(checkout, body, format="json", HTTP_IDEMPOTENCY_KEY=key).status_code, 400)
        self.product.show_in_storefront = True
        self.product.save(update_fields=["show_in_storefront"])
        created = website.post(checkout, body, format="json", HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual(created.status_code, 201)
        replay = website.post(checkout, body, format="json", HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual(replay.data, created.data)
        order = Order.objects.get(number=created.data["number"])
        self.assertEqual(order.status, Order.Status.DRAFT)
        self.assertEqual(order.total, Decimal("200.00"))
        self.assertEqual(order.customer.phone, "+998901234567")
        self.assertFalse(StockMovement.objects.filter(kind=StockMovement.Kind.ISSUE).exists())
        self.assertFalse(Payment.objects.exists())

        self._authenticate(self.manager)
        payment = self.client.post(
            reverse("order-payment", args=[order.pk]), {"amount": "1.00"},
            format="json", HTTP_IDEMPOTENCY_KEY="website-prepayment-test",
        )
        self.assertEqual(payment.status_code, 400)
        fulfill = reverse("order-fulfill-website", args=[order.pk])
        self.assertEqual(self.client.post(fulfill).status_code, 200)
        self.assertEqual(self.client.post(fulfill).status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.FULFILLED)
        self.assertEqual(StockMovement.objects.get(kind=StockMovement.Kind.ISSUE).quantity, 2)
        self.assertFalse(Payment.objects.exists())

    @override_settings(STOREFRONT_CATALOG_ENABLED=True, STOREFRONT_ORDER_OWNER="admin-sales")
    def test_storefront_checkout_rejects_stale_displayed_price(self):
        self._receive(2)
        self.product.show_in_storefront = True
        self.product.save(update_fields=["show_in_storefront"])
        website = APIClient()
        body = {
            "name": "Buyer", "phone": "+998901234567", "address": "Test address",
            "items": [{
                "product": self.product.pk, "quantity": 1,
                "expected_unit_price": "90.00", "expected_currency": "UZS",
            }],
        }
        address = "192.0.2.11"
        for _ in range(7):
            self.assertEqual(website.get(reverse("storefront-catalog"), REMOTE_ADDR=address).status_code, 200)
        response = website.post(
            reverse("storefront-checkout"), body, format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()), REMOTE_ADDR=address,
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"]["code"], "cart_price_changed")
        self.assertFalse(Order.objects.exists())
        self.assertEqual(Customer.objects.count(), 1)

        body["items"][0]["expected_unit_price"] = "100.00"
        confirmed = website.post(
            reverse("storefront-checkout"), body, format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()), REMOTE_ADDR=address,
        )
        self.assertEqual(confirmed.status_code, 201)
        self.assertEqual(Order.objects.get(number=confirmed.data["number"]).total, Decimal("100.00"))

    def test_delete_customer_with_order_preserves_data_and_returns_conflict(self):
        Order.objects.create(
            business=self.business, customer=self.customer, owner=self.admin, number="EXISTING-SALE",
        )
        client = APIClient(raise_request_exception=False)
        client.force_authenticate(self.manager)
        response = client.delete(reverse("customer-detail", args=[self.customer.pk]))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"]["code"], "record_in_use")
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())
        self.assertEqual(Order.objects.get(number="EXISTING-SALE").customer_id, self.customer.pk)

    def test_receipt_records_stock_and_issue_rejects_negative_balance(self):
        self._authenticate(self.storekeeper)
        self._receive(5)

        product_response = self.client.get(reverse("product-list"))
        self.assertEqual(product_response.status_code, 200)
        self.assertEqual(product_response.data["results"][0]["available_stock"], 5)

        issue = self.client.post(
            reverse("stock-movement-list"),
            {
                "product": self.product.pk,
                "kind": StockMovement.Kind.ISSUE,
                "quantity": 6,
                "source_warehouse": self.warehouse.pk,
            },
            format="json",
        )
        self.assertEqual(issue.status_code, 400)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_sale_and_initial_payment_are_atomic_and_replay_is_idempotent(self):
        self._authenticate(self.cashier)
        self._receive(5)
        url = reverse("order-list")
        headers = {"HTTP_IDEMPOTENCY_KEY": "sale-once"}

        created = self.client.post(
            url, self._sale_payload(), format="json", **headers
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(Decimal(created.data["total"]), Decimal("200.00"))
        self.assertEqual(Decimal(created.data["paid_amount"]), Decimal("50.00"))
        self.assertEqual(Decimal(created.data["balance_due"]), Decimal("150.00"))
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(
            StockMovement.objects.filter(kind=StockMovement.Kind.ISSUE).count(), 1
        )

        replay = self.client.post(url, self._sale_payload(), format="json", **headers)
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Payment.objects.filter(order_id=created.data["id"]).count(), 1)
        self.assertEqual(
            StockMovement.objects.filter(kind=StockMovement.Kind.ISSUE).count(), 1
        )

    def test_sale_without_stock_creates_no_order_movement_or_payment(self):
        self._authenticate(self.cashier)
        response = self.client.post(
            reverse("order-list"),
            self._sale_payload(),
            format="json",
            HTTP_IDEMPOTENCY_KEY="no-stock",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.assertEqual(FinancialTransaction.objects.count(), 0)

    def test_cashier_cannot_grant_discount(self):
        self._authenticate(self.cashier)
        self._receive(5)
        payload = self._sale_payload(initial_payment="0.00")
        payload["discount_amount"] = "1.00"
        response = self.client.post(
            reverse("order-list"),
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="cashier-discount",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_manager_discount_is_applied_to_the_order_total(self):
        self._authenticate(self.manager)
        self._receive(5)
        payload = self._sale_payload(initial_payment="0.00")
        payload["discount_amount"] = "10.00"
        response = self.client.post(
            reverse("order-list"),
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="manager-discount",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data["total"]), Decimal("190.00"))

    def test_payment_replay_is_idempotent_and_overpayment_is_rejected(self):
        self._authenticate(self.cashier)
        self._receive(5)
        response = self.client.post(
            reverse("order-list"),
            self._sale_payload(initial_payment="0.00"),
            format="json",
            HTTP_IDEMPOTENCY_KEY="sale-payment-test",
        )
        self.assertEqual(response.status_code, 201, response.data)
        payment_url = f"/api/v1/orders/{response.data['id']}/payments/"
        payment_data = {"amount": "75.00", "method": "card"}

        paid = self.client.post(
            payment_url,
            payment_data,
            format="json",
            HTTP_IDEMPOTENCY_KEY="payment-once",
        )
        self.assertEqual(paid.status_code, 201, paid.data)
        self.assertEqual(Decimal(paid.data["paid_amount"]), Decimal("75.00"))

        replay = self.client.post(
            payment_url,
            payment_data,
            format="json",
            HTTP_IDEMPOTENCY_KEY="payment-once",
        )
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(Payment.objects.count(), 1)

        excessive = self.client.post(
            payment_url,
            {"amount": "200.00", "method": "cash"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="too-much",
        )
        self.assertEqual(excessive.status_code, 400)
        self.assertEqual(Payment.objects.count(), 1)

    def test_cashier_cannot_view_another_employee_order(self):
        self._authenticate(self.admin)
        self._receive(5)
        created = self.client.post(
            reverse("order-list"),
            self._sale_payload(initial_payment="0.00"),
            format="json",
            HTTP_IDEMPOTENCY_KEY="admin-sale",
        )
        self.assertEqual(created.status_code, 201, created.data)

        self._authenticate(self.cashier)
        response = self.client.get(reverse("order-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_cross_business_product_cannot_be_sold(self):
        other_business = Business.objects.create(
            name="Other business", slug="other-sales-business"
        )
        foreign_product = Product.objects.create(
            business=other_business,
            sku="FOREIGN-001",
            name="Foreign product",
            unit_price=Decimal("1.00"),
        )
        self._authenticate(self.cashier)
        response = self.client.post(
            reverse("order-list"),
            {
                "currency": "UZS",
                "items": [{"product": foreign_product.pk, "quantity": 1}],
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="foreign-product",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
