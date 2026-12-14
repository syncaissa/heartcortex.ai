# Example 3: look it up yourself: limitedBy, the ceilings and the one line

**What it shows.** [S3-E16, Promised Level, Current Level](../README.md) makes four claims you can check in the
repository in a minute, with nothing running:

1. The Pulse's `autonomy` has a ceiling `max` (0 to 5), a `current` level, and a `limitedBy` with exactly six reasons.
2. A product profile may set a ceiling: medical at most A2, medical robot at most A3, and the other profiles none.
3. The reference Core works out the current level as the lowest of its limits, and the mode from it.
4. The gate has one line that lets an AI's write run on its own: allowlisted **and** level 5.

## Prerequisites

- Python 3, `grep`, and the repository cloned (see [the training README](../../README.md)). No build, no port.

## Steps

Run everything from this folder.

**1. The `autonomy` fields of the Pulse, from the official schema.**

```sh
python3 -c "
import json
s = json.load(open('../../../specification_heartcortex/Version1/schemas/1.0/pulse.schema.json'))
for k, v in s['properties']['autonomy']['properties'].items():
    print(k, v.get('enum') or v['description'])"
```

```text
max The ceiling a person set, 0 to 5 (PUT /heart/v1/tending/autonomy).
current Autonomy Level the system can deliver right now, 0 to 5.
limitedBy ['stopped', 'no-model', 'no-network', 'budget', 'degraded', 'brain-cut']
```

The 1.1 schema (`schemas/1.1/pulse.schema.json`) has the same six reasons.

**2. The profile ceilings.**

```sh
grep -o '"maxAutonomy".*' ../../../specification_heartcortex/Version1/profiles/1.0/*.json
grep -L maxAutonomy ../../../specification_heartcortex/Version1/profiles/1.0/*.json
```

```text
../../../specification_heartcortex/Version1/profiles/1.0/medical-robot.json:"maxAutonomy": { "system": 3 },
../../../specification_heartcortex/Version1/profiles/1.0/medical.json:"maxAutonomy": { "system": 2 },
../../../specification_heartcortex/Version1/profiles/1.0/manipulator.json
../../../specification_heartcortex/Version1/profiles/1.0/mobile-robot.json
../../../specification_heartcortex/Version1/profiles/1.0/space.json
```

The second command lists the profiles with no ceiling.

**3. The funnel and the mode, in the reference Core.**

```sh
sed -n 134,157p ../../../heart-core-rs/crates/heart-core/src/consult.rs
grep -n -A5 "pub fn mode" ../../../heart-core-rs/crates/heart-core/src/consult.rs
```

```text
    /// The current Autonomy Level and what limits it (Part 2, Section 7):
    /// the promised level, capped by the mode, and A4 while the Model Slot's
    /// model is down.
    pub fn autonomy(&self) -> (u8, Option<&'static str>) {
        let promised = self.cfg.autonomy_level.min(5);
        let (mut cap, mut why) = if self.warden.as_ref().is_some_and(crate::warden::Warden::drill_failed) {
            // A failed fire drill caps the system at A2 until one passes (HEART Warden 1.0, Section 13).
            (2, Some("brain-cut"))
        } else if self.brain_on() && self.brain_state() == "brainless" {
            (4, Some("brain-cut"))
        } else if self.cfg.model && self.now < self.model_down_until {
            (4, Some("no-model"))
        } else {
            (5, None)
        };
        // The ceiling a person set comes first: a person lowered it, or pressed Stop.
        if self.st.max < 5 && self.st.max <= cap {
            (cap, why) = (self.st.max, Some("stopped"));
        }
        if promised > cap {
            (cap, why)
        } else {
            (promised, None)
        }
162:    pub fn mode(&self) -> &'static str {
163-        match self.autonomy().0 {
164-            0..=2 => "observe",
165-            3 => "suggest",
166-            _ => "act",
167-        }
```

**4. The one line that keeps A4 at A4.**

```sh
grep -n "level >= 5" ../../../heart-core-rs/crates/heart-core/src/gate.rs
```

```text
105:        (Risk::Write, Kind::Ai) if allowlisted && level >= 5 => Decision::Run,
```

## What to notice

- **`limitedBy` is a closed list.** A Pulse that says why the level is low uses one of six words, so a person, a
  dashboard or a test can read it without guessing.
- **The funnel, in code.** `cap` is what the system can deliver now (A4 without its model, or without its brain);
  the ceiling a person set lowers it further, and wins as `stopped`; and the promise is never exceeded. When nothing
  is below the promise, `limitedBy` is `None` and is left out of the Pulse.
- **The mode is computed, never stored.** `mode()` reads the current level; there is no setter.
- **A4 versus A5 is checkable by a machine.** On line 105, an AI's `write` runs alone only when it is on the
  allowlist *and* the level is 5. At A4 the same write goes on to the last line of the table: it asks a person.
- **A ceiling only lowers.** A profile's `maxAutonomy` limits what may be claimed. The line numbers above are those
  of this release; if they move, search for `pub fn autonomy` instead.

## Clean up

Nothing to clean up: these commands only read files.
