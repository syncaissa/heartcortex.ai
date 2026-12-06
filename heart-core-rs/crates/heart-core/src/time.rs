//! RFC 3339 timestamps without an operating system.
use alloc::{format, string::String};

/// Formats milliseconds since the Unix epoch as an RFC 3339 UTC timestamp.
pub fn rfc3339(ms: u64) -> String {
    let secs = ms / 1000;
    let (days, rem) = ((secs / 86_400) as i64, secs % 86_400);
    let (y, m, d) = civil_from_days(days);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rem / 3600, (rem % 3600) / 60, rem % 60)
}

/// The year, month (1 to 12) and day (1 to 31) of a day counted from
/// 1970-01-01, after Howard Hinnant's public-domain algorithm.
pub fn civil_from_days(days: i64) -> (i64, u32, u32) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    (y, m as u32, d as u32)
}

/// Reads an RFC 3339 UTC timestamp, strictly: `YYYY-MM-DDTHH:MM:SSZ`, or with
/// a `.` and 1 to 9 digits before the `Z`, ASCII digits, a real Gregorian
/// date, no `:60`, years 1970 to 9999: a time before
/// 1970-01-01T00:00:00Z is refused. Offsets, signs, spaces and anything else
/// are refused, so every party reads a time the same way (API Standard 7.4
/// rule 17). Nanoseconds since the Unix epoch.
pub fn parse_rfc3339_ns(s: &str) -> Option<i128> {
    let b = s.as_bytes();
    if b.len() < 20
        || b[4] != b'-'
        || b[7] != b'-'
        || b[10] != b'T'
        || b[13] != b':'
        || b[16] != b':'
        || *b.last()? != b'Z'
    {
        return None;
    }
    let frac = match b.len() {
        20 => &b[19..19],
        22..=30 if b[19] == b'.' && b[20..b.len() - 1].iter().all(u8::is_ascii_digit) => &b[20..b.len() - 1],
        _ => return None,
    };
    let num = |from: usize, to: usize| -> Option<i64> {
        let part = b.get(from..to)?;
        if !part.iter().all(u8::is_ascii_digit) {
            return None;
        }
        core::str::from_utf8(part).ok()?.parse::<i64>().ok()
    };
    let (y, m, d) = (num(0, 4)?, num(5, 7)?, num(8, 10)?);
    if y < 1970 {
        return None;
    }
    let (h, mi, se) = (num(11, 13)?, num(14, 16)?, num(17, 19)?);
    let leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
    let days_in = [31, if leap { 29 } else { 28 }, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if !(1..=12).contains(&m) || d < 1 || d > days_in[usize::try_from(m - 1).ok()?] || h > 23 || mi > 59 || se > 59 {
        return None;
    }
    // Days-from-civil, the inverse of the algorithm above.
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe - 719_468;
    let secs = days * 86_400 + h * 3600 + mi * 60 + se;
    let mut ns: i128 = 0;
    for (i, c) in frac.iter().enumerate() {
        ns += i128::from(c - b'0') * 10i128.pow(8 - i as u32);
    }
    Some(i128::from(secs) * 1_000_000_000 + ns)
}

/// [`parse_rfc3339_ns`] in milliseconds since the Unix epoch (fractions
/// below a millisecond dropped).
pub fn parse_rfc3339(s: &str) -> Option<u64> {
    u64::try_from(parse_rfc3339_ns(s)?.div_euclid(1_000_000)).ok()
}

#[cfg(test)]
mod tests {
    use super::{parse_rfc3339, rfc3339};

    #[test]
    fn parses_what_it_formats() {
        for ms in [0, 1_709_164_800_000, 1_794_076_800_000, 1_825_000_000_000] {
            assert_eq!(parse_rfc3339(&rfc3339(ms)), Some(ms));
        }
        assert_eq!(parse_rfc3339("2027-11-12T00:00:00.250Z"), parse_rfc3339("2027-11-12T00:00:00Z").map(|t| t + 250));
        assert_eq!(super::parse_rfc3339_ns("1970-01-01T00:00:00Z"), Some(0));
        for early in
            ["0000-01-01T00:00:00Z", "0001-01-01T00:00:00Z", "1969-12-31T23:59:59Z", "1969-12-31T23:59:59.999999999Z"]
        {
            assert_eq!(super::parse_rfc3339_ns(early), None, "{early}");
        }
        assert_eq!(parse_rfc3339("next year"), None);
        assert_eq!(parse_rfc3339("2027-13-01T00:00:00Z"), None);
        for bad in [
            "2027-02-29T00:00:00Z",
            "2027-02-31T00:00:00Z",
            "2026-11-19T00:00:00+05:00Z",
            "+027-11-12T00:00:00Z",
            "2027-11-12T00:00:00.Z",
            "2027-11-12T00:00:00.12a4Z",
            "2027-11-12T00:00:60Z",
            "2027-11-12 00:00:00Z",
            "2027-11-12T00:00:00z",
            "2027-11-12T00:00:00.1234567890Z",
        ] {
            assert_eq!(parse_rfc3339(bad), None, "{bad}");
        }
        assert!(parse_rfc3339("2028-02-29T23:59:59.123456789Z").is_some());
    }

    #[test]
    fn formats_known_instants() {
        assert_eq!(rfc3339(0), "1970-01-01T00:00:00Z");
        assert_eq!(rfc3339(1_709_164_800_000), "2024-02-29T00:00:00Z");
        assert_eq!(rfc3339(1_794_076_800_000), "2026-11-07T18:40:00Z");
    }
}
