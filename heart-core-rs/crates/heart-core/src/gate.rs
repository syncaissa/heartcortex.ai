//! The approval gate (Part 6, Section 2.3), after the autonomy mode (Core
//! Standard, Section 7.4).
use crate::vocab::Kind;

/// Outcome of the gate.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    /// May run now.
    Run,
    /// A person's destructive or physical action: it runs at once if the
    /// request itself carries proof of presence for this exact action, under
    /// the `actionId` the client chose (API Standard 6.3, rule 3). Without
    /// proof it waits for another person's approval.
    RunConfirmed,
    /// Needs a human decision first.
    Approval,
    /// Refused: autonomy is stopped (`409 autonomy-stopped`).
    Refused,
    /// Never allowed: a `rule` initiator asking for a `hazardous` Action
    /// (`403 capability-not-allowed`, API Standard 6.3 rule 6.1).
    Never,
}

/// Risk of an operation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Risk {
    /// Changes nothing.
    Read,
    /// Changes something.
    Write,
    /// Hard to undo.
    Destructive,
    /// Could hurt a person, or damage the machine or its surroundings beyond
    /// repair (API Standard 6.3 rule 6). Never automatic; armed, then fired.
    Hazardous,
}

impl Risk {
    /// How high a risk is: read 0, write 1, destructive 2, hazardous 3.
    pub fn rank(self) -> u8 {
        match self {
            Risk::Read => 0,
            Risk::Write => 1,
            Risk::Destructive => 2,
            Risk::Hazardous => 3,
        }
    }

    /// The name of a risk.
    pub fn name(self) -> &'static str {
        match self {
            Risk::Read => "read",
            Risk::Write => "write",
            Risk::Destructive => "destructive",
            Risk::Hazardous => "hazardous",
        }
    }

    /// Parses a risk name. Anything unknown is treated as the highest risk.
    pub fn parse(s: &str) -> Risk {
        match s {
            "read" | "none" => Risk::Read,
            "write" => Risk::Write,
            "hazardous" => Risk::Hazardous,
            _ => Risk::Destructive,
        }
    }
}

/// Applies the gate. `allowlisted` is true only if an allowlist entry names
/// the target, lists this initiator kind, and every changed argument stays
/// inside its envelope (Core Standard, Section 7.4). For a person, such an
/// entry is the owner's human envelope: it covers a physical `write` of
/// theirs, never a `destructive` one. `mode` is the autonomy
/// mode and `level` the current Autonomy Level (Pulse `autonomy.current`).
///
/// - `observe`: non-read Actions from `rule`, `ai` and `peer` are refused.
/// - `suggest`: non-read Actions from `rule`, `ai` and `peer` ask a person.
/// - `act`: the gate table; an `ai` Action uses the allowlist only at level 5.
///
/// Configuration can only supply an allowlist, which never loosens the
/// `destructive` rows.
pub fn decide(risk: Risk, physical: bool, kind: Kind, allowlisted: bool, mode: &str, level: u8) -> Decision {
    // Hazardous: never automatic; a person's own is armed with proof of
    // presence; one from an AI or a peer asks a person (6.3 rule 6).
    if risk == Risk::Hazardous {
        return match kind {
            Kind::Rule => Decision::Never,
            Kind::Human => Decision::RunConfirmed,
            _ if mode == "observe" => Decision::Refused,
            _ => Decision::Approval,
        };
    }
    let risk = if physical && matches!(kind, Kind::Ai | Kind::Peer) { Risk::Destructive } else { risk };
    let automatic = kind != Kind::Human;
    match (risk, kind) {
        (Risk::Read, _) => Decision::Run,
        // A person's physical action needs the same proof as a destructive
        // one, unless it is inside the owner's human envelope (API Standard 6.3).
        (Risk::Write, Kind::Human) if physical && !allowlisted => Decision::RunConfirmed,
        (Risk::Write, Kind::Human) => Decision::Run,
        (Risk::Destructive, Kind::Human) => Decision::RunConfirmed,
        _ if automatic && mode == "observe" => Decision::Refused,
        _ if automatic && mode != "act" => Decision::Approval,
        (Risk::Write, Kind::Ai) if allowlisted && level >= 5 => Decision::Run,
        (Risk::Write, Kind::Rule | Kind::Peer) if allowlisted => Decision::Run,
        _ => Decision::Approval,
    }
}
