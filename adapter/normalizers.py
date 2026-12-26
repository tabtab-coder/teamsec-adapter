"""Normalization (R5): turns the bank's raw text into clean, typed values.

The rules are written in Rust, because they run on every value of every row.
See rust_core/src/normalize.rs.
"""

import rust_core


def normalize_rows(rows, file_kind):
    """Cleans a batch of raw rows. file_kind is "credit" or "payment_plan".

    Returns (normalized_rows, problematic_rows):
    - normalized_rows: one dict per raw row, with dates, decimals and standard codes
    - problematic_rows: the values that couldn't be converted (None in normalized_rows), as
      {"row": position in the batch, "column": ..., "value": ..., "reason": ...}
    """
    return rust_core.normalize_rows(rows, file_kind)
