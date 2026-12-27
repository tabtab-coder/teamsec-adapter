"""Profiling (R10): statistics for every column of a bank's data in the warehouse.

PostgreSQL does the calculating, so the rows are never loaded into Python.
"""

from django.db.models import Avg, Count, Max, Min, StdDev

from .models import Installment, Loan

# These would always look 100% missing for the other loan type, so they are left out there.
RETAIL_ONLY = ["insurance_included", "customer_district_code", "customer_province_code"]
COMMERCIAL_ONLY = [
    "customer_region_code",
    "loan_product_type",
    "loan_status_flag",
    "sector_code",
    "risk_class",
    "customer_segment",
    "internal_credit_rating",
    "default_probability",
]

COLUMN_TYPES = {
    "DecimalField": "number",
    "IntegerField": "number",
    "PositiveIntegerField": "number",
    "CharField": "category",
    "BooleanField": "category",
    "DateField": "date",
}


def profile(tenant_id, loan_type, file_kind):
    """Returns {"row_count": ..., "columns": [the statistics of each column]}."""
    model = Loan if file_kind == "credit" else Installment
    rows = model.objects.filter(tenant_id=tenant_id, loan_type=loan_type)
    row_count = rows.count()
    if row_count == 0:
        return {"row_count": 0, "columns": []}

    not_used = COMMERCIAL_ONLY if loan_type == "RETAIL" else RETAIL_ONLY
    columns = []
    for field in model._meta.fields:
        if field.name in ("id", "tenant", "loan_type") or field.name in not_used:
            continue
        column_type = COLUMN_TYPES[field.get_internal_type()]
        columns.append(profile_column(rows, row_count, field.name, column_type))
    return {"row_count": row_count, "columns": columns}


def profile_column(rows, row_count, name, column_type):
    filled = rows.exclude(**{name: None})
    missing = row_count - filled.count()
    result = {"name": name, "type": column_type, "missing_percent": round(100 * missing / row_count, 2)}

    if column_type == "number":
        result.update(filled.aggregate(min=Min(name), max=Max(name), avg=Avg(name), stddev=StdDev(name)))

    if column_type == "category":
        # One group per value, the most frequent first.
        groups = filled.values(name).annotate(count=Count("id")).order_by("-count", name)
        most_frequent = groups.first()
        result["unique"] = groups.count()
        result["most_frequent"] = most_frequent[name] if most_frequent else None

    return result
