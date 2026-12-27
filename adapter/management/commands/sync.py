from django.core.management.base import BaseCommand, CommandError

from adapter.models import LoanType, SyncRun, Tenant
from adapter.sync import sync


class Command(BaseCommand):
    help = "Copies one bank's data into the warehouse: manage.py sync BANK001 RETAIL"

    def add_arguments(self, parser):
        parser.add_argument("tenant_id")
        parser.add_argument("loan_type", choices=LoanType.values)

    def handle(self, *args, **options):
        if not Tenant.objects.filter(id=options["tenant_id"]).exists():
            raise CommandError(f"unknown tenant {options['tenant_id']}")

        run = SyncRun.objects.create(tenant_id=options["tenant_id"], loan_type=options["loan_type"])
        sync(run)
        result = (
            f"{run.status}: {run.loan_count} loans and {run.installment_count} installments checked, "
            f"{run.error_count} errors, {run.warning_count} warnings"
        )
        if run.status == SyncRun.Status.FAILED:
            raise CommandError(f"{result} ({run.message})")
        self.stdout.write(result)
