//! Reference implementation of the HEART Core Standard 1.0.
//!
//! This crate holds all of the Core's logic and performs no I/O. It runs
//! wherever `alloc` exists. A host supplies the time, a random seed, requests
//! and the results of [`Effect`]s, so the same code serves a Linux daemon
//! ([`heartd`](https://github.com/syncaissa/heart-core-rs)), a browser through
//! WASM, or a bare-metal target with an allocator.
//!
//! ```
//! use heart_core::{Caller, Config, Core, Request, Step};
//!
//! let mut core = Core::new(Config::example(), [7; 32], 1_700_000_000_000).unwrap();
//! let step = core.api(Request::get("/heart/v1/pulse", Caller::anonymous()), 1_700_000_000_000);
//! let Step::Done(response) = step else { panic!("reading needs no effect") };
//! assert_eq!(response.status, 200);
//! ```
#![cfg_attr(not(test), no_std)]
#![forbid(unsafe_code)]

extern crate alloc;

pub mod access;
pub mod address;
mod api;
pub mod authority;
mod batch;
pub mod brain;
pub mod codec;
mod consult;
mod core_impl;
pub mod custom;
mod evolve;
pub mod fleet;
pub mod gate;
pub mod hazard;
pub mod jcs;
pub mod lifecycle;
pub mod log;
pub mod machine;
mod manage;
pub mod mcp;
mod mission;
mod modules;
pub mod oversight;
pub mod pake;
mod presence;
pub mod privacy;
pub mod profile;
mod reason;
pub mod recall;
mod rights;
pub mod schema;
mod serve;
pub mod switch;
pub mod time;
mod timing;
pub mod trial;
mod trust;
pub mod upkeep;
pub mod version;
pub mod vocab;
pub mod warden;

pub use consult::Refusal;
pub use core_impl::{feature_set, view_message, Caller, Config, Core, Effect, Request, Response, Step};
pub use presence::Passkey;
pub use vocab::{Kind, Level};

/// The published API Index, generated from the OpenAPI file.
pub const API_INDEX: &str = include_str!("../../../spec/1.0/api-index-1.0.json");
/// The published field privacy table, generated from the schemas.
pub const PRIVACY_TABLE: &str = include_str!("../../../spec/1.0/privacy-table-1.0.json");
