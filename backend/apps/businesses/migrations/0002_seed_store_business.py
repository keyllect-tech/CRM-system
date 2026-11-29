from django.db import migrations


def seed_store_business(apps, schema_editor):
    database = schema_editor.connection.alias
    Business = apps.get_model("businesses", "Business")
    BusinessMembership = apps.get_model("businesses", "BusinessMembership")
    User = apps.get_model("auth", "User")

    business, _ = Business.objects.using(database).get_or_create(
        slug="storepcshop",
        defaults={"name": "StorePCShop", "is_active": True},
    )
    if business.name != "StorePCShop":
        business.name = "StorePCShop"
        business.save(using=database, update_fields=["name"])

    for user in User.objects.using(database).all().iterator():
        role = "ADMIN" if user.is_superuser else "CASHIER"
        BusinessMembership.objects.using(database).get_or_create(
            business_id=business.pk,
            user_id=user.pk,
            defaults={"role": role, "is_active": user.is_active},
        )

    scoped_models = (
        ("organizations", "Organization"),
        ("customers", "Customer"),
        ("sales", "Opportunity"),
        ("activities", "Activity"),
        ("inventory", "Category"),
        ("inventory", "Supplier"),
        ("inventory", "Product"),
        ("inventory", "Warehouse"),
        ("inventory", "StockMovement"),
        ("commerce", "Order"),
        ("finance", "FinancialTransaction"),
        ("service", "RepairRequest"),
        ("operations", "Notification"),
        ("operations", "AuditLog"),
        ("operations", "IntegrationEvent"),
    )
    for app_label, model_name in scoped_models:
        Model = apps.get_model(app_label, model_name)
        Model.objects.using(database).filter(business__isnull=True).update(business_id=business.pk)

    Warehouse = apps.get_model("inventory", "Warehouse")
    if not Warehouse.objects.using(database).filter(business_id=business.pk).exists():
        Warehouse.objects.using(database).create(
            business_id=business.pk,
            name="Основной склад StorePCShop",
            code="STOREPCSHOP-MAIN",
            active=True,
        )


def unseed_store_business(apps, schema_editor):
    database = schema_editor.connection.alias
    scoped_models = (
        ("organizations", "Organization"),
        ("customers", "Customer"),
        ("sales", "Opportunity"),
        ("activities", "Activity"),
        ("inventory", "Category"),
        ("inventory", "Supplier"),
        ("inventory", "Product"),
        ("inventory", "Warehouse"),
        ("inventory", "StockMovement"),
        ("commerce", "Order"),
        ("finance", "FinancialTransaction"),
        ("service", "RepairRequest"),
        ("operations", "Notification"),
        ("operations", "AuditLog"),
        ("operations", "IntegrationEvent"),
    )
    Business = apps.get_model("businesses", "Business")
    business = Business.objects.using(database).filter(slug="storepcshop").first()
    if business is None:
        return
    for app_label, model_name in scoped_models:
        Model = apps.get_model(app_label, model_name)
        Model.objects.using(database).filter(business_id=business.pk).update(business_id=None)


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0001_initial"),
        ("activities", "0002_activity_business"),
        ("commerce", "0004_order_business"),
        ("customers", "0002_customer_business"),
        ("finance", "0003_financialtransaction_business"),
        ("inventory", "0003_category_business_product_business_and_more"),
        ("operations", "0002_auditlog_business_integrationevent_business_and_more"),
        ("organizations", "0002_organization_business"),
        ("sales", "0002_opportunity_business"),
        ("service", "0002_repairrequest_business"),
    ]

    operations = [
        migrations.RunPython(seed_store_business, unseed_store_business),
    ]
