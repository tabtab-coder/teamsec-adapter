//! Per-row work (parsing, normalization, validation), callable from Python.

mod normalize;

use normalize::{normalize, CREDIT_COLUMNS, PAYMENT_PLAN_COLUMNS};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};

/// Version of the compiled module.
#[pyfunction]
fn version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

/// Cleans a batch of raw rows from the bank.
///
/// Returns (normalized_rows, problematic_rows). `normalized_rows` has one dict per input row. A
/// value that can't be converted is None there, and is listed in `problematic_rows` as
/// {"row": position in the batch, "column": ..., "value": ..., "reason": ...}.
#[pyfunction]
fn normalize_rows<'py>(
    py: Python<'py>,
    rows: Vec<Bound<'py, PyDict>>,
    file_kind: &str,
) -> PyResult<(Bound<'py, PyList>, Bound<'py, PyList>)> {
    let columns = match file_kind {
        "credit" => CREDIT_COLUMNS,
        "payment_plan" => PAYMENT_PLAN_COLUMNS,
        _ => return Err(PyValueError::new_err("file_kind must be credit or payment_plan")),
    };

    let normalized_rows = PyList::empty(py);
    let problematic_rows = PyList::empty(py);

    for (position, row) in rows.iter().enumerate() {
        let add_problem = |column: &str, value: &str, reason: &str| -> PyResult<()> {
            let problem = PyDict::new(py);
            problem.set_item("row", position)?;
            problem.set_item("column", column)?;
            problem.set_item("value", value)?;
            problem.set_item("reason", reason)?;
            problematic_rows.append(problem)
        };

        let clean = PyDict::new(py);
        for (column, kind) in columns {
            // Retail files don't have the commercial columns, and the other way round.
            let raw = match row.get_item(column)? {
                Some(value) if !value.is_none() => value.str()?.to_string(),
                _ => String::new(),
            };
            match normalize(&raw, *kind) {
                Ok(value) => clean.set_item(column, value)?,
                Err(reason) => {
                    clean.set_item(column, py.None())?;
                    add_problem(column, &raw, &reason)?;
                }
            }
        }

        // The bank puts surplus values here when a line is longer than the header.
        if let Some(extra) = row.get_item("_extra")? {
            add_problem("_extra", &extra.str()?.to_string(), "the row has too many values")?;
        }
        normalized_rows.append(clean)?;
    }
    Ok((normalized_rows, problematic_rows))
}

#[pymodule]
fn rust_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(version, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_rows, m)?)?;
    Ok(())
}
