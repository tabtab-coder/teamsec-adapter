from django.contrib.auth.models import User
from django.db import models

from adapter.models import Tenant


class TenantUser(models.Model):
    """Says which bank a user belongs to."""

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)

    def __str__(self):
        return f"{self.user} ({self.tenant})"
