from django.db import migrations


def add_tenants(apps, schema_editor):
    Tenant = apps.get_model("adapter", "Tenant")
    Tenant.objects.create(id="BANK001", name="Bank 1")
    Tenant.objects.create(id="BANK002", name="Bank 2")
    Tenant.objects.create(id="BANK003", name="Bank 3")


def remove_tenants(apps, schema_editor):
    Tenant = apps.get_model("adapter", "Tenant")
    Tenant.objects.filter(id__in=["BANK001", "BANK002", "BANK003"]).delete()


class Migration(migrations.Migration):
    dependencies = [("adapter", "0001_initial")]
    operations = [migrations.RunPython(add_tenants, remove_tenants)]
