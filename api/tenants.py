"""Tenant isolation: every endpoint that returns or changes a bank's data calls check_tenant."""

from rest_framework.exceptions import PermissionDenied

from .models import TenantUser


def check_tenant(request, tenant_id):
    """Refuses the request (403) if the logged-in user doesn't belong to this bank."""
    tenant_user = TenantUser.objects.filter(user=request.user).first()
    if tenant_user is None or tenant_user.tenant_id != tenant_id:
        raise PermissionDenied("you don't have access to this tenant")
