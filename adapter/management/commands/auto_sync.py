"""Checks regularly whether a bank has new data, and syncs it if so.

    python manage.py auto_sync

Runs next to the server, in its own terminal, until it is stopped with Ctrl+C.
"""

import time
from datetime import timedelta

import requests
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from adapter.models import LoanType, SyncRun, Tenant
from adapter.sync import SyncError, fetch_pages, sync

CHECK_EVERY = 60  # seconds
GIVE_UP_AFTER = timedelta(minutes=30)  # a sync that runs longer has probably died with the server


class Command(BaseCommand):
    help = "Checks every minute whether a bank has new data, and syncs it if so."

    def handle(self, *args, **options):
        self.stdout.write(f"Checking for new data every {CHECK_EVERY} seconds. Stop with Ctrl+C.")
        try:
            while True:
                close_old_connections()
                for tenant in Tenant.objects.order_by("id"):
                    for loan_type in LoanType.values:
                        self.sync_if_new(tenant.id, loan_type)
                time.sleep(CHECK_EVERY)
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")

    def sync_if_new(self, tenant_id, loan_type):
        try:
            if not has_new_data(tenant_id, loan_type):
                return
        except SyncError:
            return  # the bank hasn't uploaded both files yet
        except requests.RequestException:
            self.stdout.write(f"{tenant_id} {loan_type}: the bank can't be reached, trying again later")
            return

        self.stdout.write(f"{tenant_id} {loan_type}: new data, syncing...")
        run = SyncRun.objects.create(tenant_id=tenant_id, loan_type=loan_type)
        sync(run)
        self.stdout.write(f"{tenant_id} {loan_type}: {run.status} {run.message}")


def has_new_data(tenant_id, loan_type):
    """Compares the bank's versions with those of our latest sync."""
    credit_version = get_bank_version(tenant_id, loan_type, "credit")
    payment_plan_version = get_bank_version(tenant_id, loan_type, "payment_plan")

    last_run = SyncRun.objects.filter(tenant_id=tenant_id, loan_type=loan_type).order_by("-id").first()
    if last_run is None:
        return True
    if last_run.status == SyncRun.Status.RUNNING and last_run.started_at > timezone.now() - GIVE_UP_AFTER:
        return False  # already being synced

    # The same versions also mean "no" if the last sync failed: bad data stays bad
    # until the bank sends something new.
    last_versions = (last_run.credit_version, last_run.payment_plan_version)
    return last_versions != (credit_version, payment_plan_version)


def get_bank_version(tenant_id, loan_type, file_kind):
    first_page = next(fetch_pages(tenant_id, loan_type, file_kind))
    return first_page["version"]
