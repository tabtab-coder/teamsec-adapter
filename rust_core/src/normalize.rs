//! Turns the bank's raw text values into clean, typed values.
//!
//! A value is converted only when its meaning is clear. Otherwise the result
//! is an error that says why, and the caller reports it.

use chrono::NaiveDate;
use pyo3::IntoPyObject;
use rust_decimal::{Decimal, RoundingStrategy};

/// A clean value. In Python it becomes str, int, Decimal, date or bool.
#[derive(IntoPyObject)]
pub enum Value {
    Text(String),
    Integer(i32),
    Decimal(Decimal),
    Date(NaiveDate),
    Boolean(bool),
}

/// The kinds of columns, each with its own rules.
#[derive(Clone, Copy)]
pub enum Kind {
    Text,
    Integer,
    Amount,
    Rate,        // a plain number of 1 or more is a percentage: 18.5 -> 0.185
    Probability, // a plain number is always a fraction already
    Date,
    LoanStatus,
    InstallmentStatus,
    CustomerType,
    YesNo,
}

pub const CREDIT_COLUMNS: &[(&str, Kind)] = &[
    ("loan_account_number", Kind::Text),
    ("customer_id", Kind::Text),
    ("customer_type", Kind::CustomerType),
    ("loan_status_code", Kind::LoanStatus),
    ("days_past_due", Kind::Integer),
    ("total_installment_count", Kind::Integer),
    ("outstanding_installment_count", Kind::Integer),
    ("paid_installment_count", Kind::Integer),
    ("grace_period_months", Kind::Integer),
    ("installment_frequency", Kind::Integer),
    ("original_loan_amount", Kind::Amount),
    ("outstanding_principal_balance", Kind::Amount),
    ("total_interest_amount", Kind::Amount),
    ("kkdf_amount", Kind::Amount),
    ("bsmv_amount", Kind::Amount),
    ("nominal_interest_rate", Kind::Rate),
    ("kkdf_rate", Kind::Rate),
    ("bsmv_rate", Kind::Rate),
    ("loan_start_date", Kind::Date),
    ("first_payment_date", Kind::Date),
    ("final_maturity_date", Kind::Date),
    ("loan_closing_date", Kind::Date),
    ("internal_rating", Kind::Integer),
    ("external_rating", Kind::Integer),
    // Retail only
    ("insurance_included", Kind::YesNo),
    ("customer_district_code", Kind::Text),
    ("customer_province_code", Kind::Text),
    // Commercial only
    ("customer_region_code", Kind::Text),
    ("loan_product_type", Kind::Text),
    ("loan_status_flag", Kind::Text),
    ("sector_code", Kind::Text),
    ("risk_class", Kind::Text),
    ("customer_segment", Kind::Text),
    ("internal_credit_rating", Kind::Integer),
    ("default_probability", Kind::Probability),
];

pub const PAYMENT_PLAN_COLUMNS: &[(&str, Kind)] = &[
    ("loan_account_number", Kind::Text),
    ("installment_number", Kind::Integer),
    ("scheduled_payment_date", Kind::Date),
    ("actual_payment_date", Kind::Date),
    ("installment_status", Kind::InstallmentStatus),
    ("installment_amount", Kind::Amount),
    ("principal_component", Kind::Amount),
    ("interest_component", Kind::Amount),
    ("kkdf_component", Kind::Amount),
    ("bsmv_component", Kind::Amount),
    ("remaining_principal", Kind::Amount),
    ("remaining_interest", Kind::Amount),
    ("remaining_kkdf", Kind::Amount),
    ("remaining_bsmv", Kind::Amount),
];

/// Cleans one value. An empty value gives None: whether it may be empty is
/// decided later, by the validation.
pub fn normalize(raw: &str, kind: Kind) -> Result<Option<Value>, String> {
    let text = raw.trim();
    if text.is_empty() {
        return Ok(None);
    }
    let value = match kind {
        Kind::Text => Value::Text(text.to_string()),
        Kind::Integer => Value::Integer(parse_integer(text)?),
        Kind::Amount => Value::Decimal(round(parse_amount(text)?, 2)),
        Kind::Rate => Value::Decimal(round(parse_rate(text, false)?, 6)),
        Kind::Probability => Value::Decimal(round(parse_rate(text, true)?, 6)),
        Kind::Date => Value::Date(parse_date(text)?),
        Kind::LoanStatus => Value::Text(parse_loan_status(text)?.to_string()),
        Kind::InstallmentStatus => Value::Text(parse_installment_status(text)?.to_string()),
        Kind::CustomerType => Value::Text(parse_customer_type(text)?.to_string()),
        Kind::YesNo => Value::Boolean(parse_yes_no(text)?),
    };
    Ok(Some(value))
}

// ---------------------------------------------------------------- dates

/// Accepts 20240115, 2024-01-15, 15.01.2024 and 15/01/2024 (day first).
fn parse_date(text: &str) -> Result<NaiveDate, String> {
    let (year, month, day) = if text.len() == 8 && only_digits(text) {
        (&text[0..4], &text[4..6], &text[6..8])
    } else {
        let parts: Vec<&str> = text.split(['-', '.', '/']).collect();
        if parts.len() != 3 || !parts.iter().all(|part| only_digits(part)) {
            return Err("not a known date format".to_string());
        }
        if text.contains('-') && parts[0].len() == 4 {
            (parts[0], parts[1], parts[2])
        } else if !text.contains('-') && parts[2].len() == 4 {
            (parts[2], parts[1], parts[0])
        } else {
            return Err("not a known date format".to_string());
        }
    };

    let not_a_date = || "this day does not exist".to_string();
    let year = year.parse().map_err(|_| not_a_date())?;
    let month = month.parse().map_err(|_| not_a_date())?;
    let day = day.parse().map_err(|_| not_a_date())?;
    NaiveDate::from_ymd_opt(year, month, day).ok_or_else(not_a_date)
}

// -------------------------------------------------------------- numbers

fn parse_integer(text: &str) -> Result<i32, String> {
    text.parse().map_err(|_| "not a whole number".to_string())
}

/// Accepts 1234.56, 1.234,56 and 1,234.56.
/// 1.234 is refused: it could mean 1234 or 1.234.
fn parse_amount(text: &str) -> Result<Decimal, String> {
    let dots = text.matches('.').count();
    let commas = text.matches(',').count();

    if dots == 0 && commas == 0 {
        return to_decimal(text);
    }

    // Both are used: the last one is the decimal separator.
    if dots > 0 && commas > 0 {
        let (thousands, decimal) = if text.rfind('.') > text.rfind(',') {
            (',', '.')
        } else {
            ('.', ',')
        };
        let (whole, fraction) = text.rsplit_once(decimal).unwrap();
        return to_decimal(&format!("{}.{}", join_thousands(whole, thousands)?, fraction));
    }

    let separator = if dots > 0 { '.' } else { ',' };

    // Repeated: it can only separate thousands (1.234.567).
    if dots + commas > 1 {
        return to_decimal(&join_thousands(text, separator)?);
    }

    let (whole, fraction) = text.split_once(separator).unwrap();
    let whole_digits = whole.trim_start_matches('-');
    if fraction.len() == 3 && (1..=3).contains(&whole_digits.len()) && !whole_digits.starts_with('0') {
        return Err("unclear number: the separator could mean thousands or decimals".to_string());
    }
    to_decimal(&format!("{whole}.{fraction}"))
}

/// "1.234.567" -> "1234567". Every group after the first must have 3 digits.
fn join_thousands(text: &str, separator: char) -> Result<String, String> {
    let groups: Vec<&str> = text.split(separator).collect();
    let first = groups[0].trim_start_matches('-');
    let valid = (1..=3).contains(&first.len()) && groups[1..].iter().all(|group| group.len() == 3);
    if !valid {
        return Err("not a number".to_string());
    }
    Ok(groups.concat())
}

/// Rates become fractions: 18.5%, %18,5, 1850 bps and 18.5 all give 0.185.
/// A plain number below 1 is taken as a fraction already.
fn parse_rate(text: &str, plain_is_fraction: bool) -> Result<Decimal, String> {
    let lower = text.to_lowercase();
    if let Some(number) = lower.strip_suffix('%').or(lower.strip_prefix('%')) {
        return Ok(parse_plain_number(number.trim())? / Decimal::from(100));
    }
    if let Some(number) = lower.strip_suffix("bps") {
        return Ok(parse_amount(number.trim())? / Decimal::from(10_000));
    }
    let number = parse_plain_number(&lower)?;
    if plain_is_fraction || number.abs() < Decimal::ONE {
        Ok(number)
    } else {
        Ok(number / Decimal::from(100))
    }
}

/// A number without thousands separators: 18.5 or 18,5.
fn parse_plain_number(text: &str) -> Result<Decimal, String> {
    to_decimal(&text.replace(',', "."))
}

/// Accepts only digits, with an optional minus sign and one dot.
fn to_decimal(text: &str) -> Result<Decimal, String> {
    let digits = text.strip_prefix('-').unwrap_or(text);
    let valid = match digits.split_once('.') {
        Some((whole, fraction)) => only_digits(whole) && only_digits(fraction),
        None => only_digits(digits),
    };
    if !valid {
        return Err("not a number".to_string());
    }
    text.parse().map_err(|_| "number is too long".to_string())
}

fn round(number: Decimal, places: u32) -> Decimal {
    number.round_dp_with_strategy(places, RoundingStrategy::MidpointAwayFromZero)
}

fn only_digits(text: &str) -> bool {
    !text.is_empty() && text.chars().all(|c| c.is_ascii_digit())
}

// ----------------------------------------------------------- categories

fn parse_loan_status(text: &str) -> Result<&'static str, String> {
    match simplify(text).as_str() {
        "a" | "acik" | "aktif" | "active" => Ok("ACTIVE"),
        "k" | "kapali" | "paid" | "closed" => Ok("CLOSED"),
        _ => Err("unknown loan status".to_string()),
    }
}

fn parse_installment_status(text: &str) -> Result<&'static str, String> {
    match simplify(text).as_str() {
        "a" | "acik" | "open" => Ok("OPEN"),
        "k" | "kapali" | "paid" => Ok("PAID"),
        _ => Err("unknown installment status".to_string()),
    }
}

/// The files don't explain these codes, so they are kept as they are.
fn parse_customer_type(text: &str) -> Result<&'static str, String> {
    match simplify(text).as_str() {
        "i" => Ok("I"),
        "t" => Ok("T"),
        "v" => Ok("V"),
        _ => Err("unknown customer type".to_string()),
    }
}

fn parse_yes_no(text: &str) -> Result<bool, String> {
    match simplify(text).as_str() {
        "e" | "evet" => Ok(true),
        "h" | "hayir" => Ok(false),
        _ => Err("expected E (yes) or H (no)".to_string()),
    }
}

/// Lower case without Turkish letters, so "KAPALI", "Kapalı" and "kapali" match.
fn simplify(text: &str) -> String {
    let mut result = String::new();
    for letter in text.chars() {
        match letter {
            'ı' | 'I' | 'İ' => result.push('i'),
            'ç' | 'Ç' => result.push('c'),
            'ş' | 'Ş' => result.push('s'),
            'ğ' | 'Ğ' => result.push('g'),
            'ö' | 'Ö' => result.push('o'),
            'ü' | 'Ü' => result.push('u'),
            _ => result.extend(letter.to_lowercase()),
        }
    }
    result
}
