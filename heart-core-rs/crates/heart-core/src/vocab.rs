//! Standard vocabularies.
use serde::{Deserialize, Serialize};

/// Privacy level. The order is significant: `Public` is lowest.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Level {
    /// Anyone, without authentication.
    Public,
    /// The owner's trust domain.
    Internal,
    /// Named recipients only.
    Private,
    /// Never leaves the system.
    NeverShare,
}

impl Level {
    /// Parses a level name.
    pub fn parse(s: &str) -> Option<Level> {
        Some(match s {
            "public" => Level::Public,
            "internal" => Level::Internal,
            "private" => Level::Private,
            "never-share" => Level::NeverShare,
            _ => return None,
        })
    }

    /// The level's standard name.
    pub fn as_str(self) -> &'static str {
        match self {
            Level::Public => "public",
            Level::Internal => "internal",
            Level::Private => "private",
            Level::NeverShare => "never-share",
        }
    }
}

/// Kind of initiator.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    /// A person.
    Human,
    /// Another system.
    Peer,
    /// A model, or anything interpreted from plain language.
    Ai,
    /// The Tending Engine.
    Rule,
}

impl Kind {
    /// Parses a kind name.
    pub fn parse(s: &str) -> Option<Kind> {
        Some(match s {
            "human" => Kind::Human,
            "peer" => Kind::Peer,
            "ai" => Kind::Ai,
            "rule" => Kind::Rule,
            _ => return None,
        })
    }

    /// The kind's standard name.
    pub fn as_str(self) -> &'static str {
        match self {
            Kind::Human => "human",
            Kind::Peer => "peer",
            Kind::Ai => "ai",
            Kind::Rule => "rule",
        }
    }
}

/// Rank of a severity name, for comparison. Unknown names rank lowest.
pub fn severity_rank(s: &str) -> u8 {
    match s {
        "warning" => 1,
        "error" => 2,
        "critical" => 3,
        _ => 0,
    }
}
