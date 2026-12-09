# HEART-CORTEX Signal Tables

**Every signal in a product, declared once, checked by a person**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Part of:** [Part 8 (Product Fit)](HEART-Part-8-Product-Fit-1.0.md) of the [HEART-CORTEX Standards Family](HEART-Standards-Family.md), as its own document.
**Version:** 1.0 Candidate
**Schema:** [`schemas/1.1/signal-table.schema.json`](schemas/1.1/signal-table.schema.json) · **Example:** [`examples/signal-table.json`](examples/signal-table.json)
**Track:** Track 2: all of it, if your product serves many signals (Modbus, CAN, firmware variables).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 3, 4 and 5 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

A product is full of **signals**: temperatures, speeds, currents, switch positions, counters. A HEART that knows them can notice problems early, explain them, and give an AI model the facts it needs.

A **signal table** (`signals.json`) lists every signal the HEART may read, with its unit, range, privacy and whether it may ever be changed. Three rules make it safe:

1. **Declared or invisible.** A signal not in the table is never served or sent anywhere.
2. **Careful by default.** Nothing is writable unless a person says so. A safety signal is never writable.
3. **A person checks it.** A HEART never loads a table that has not been reviewed.

Nobody has to write the table by hand. The **generator** drafts it from files engineers already have: a Modbus register map, a CAN database, or the firmware's own variables. A person then checks the draft and seals it.

---

## 1. What a signal is

A signal table is what control engineers call a point list (an I/O list); Part 1, Section 5.8 maps the HEART terms used here.

| Field | Meaning | Example |
|---|---|---|
| `name` | The system ID, then a lower-case signal name | `com.example.cool-air.room_temp` |
| `title`, `description` | For people, and for AI models | "Room temperature" |
| `type` | `number`, `integer`, `boolean`, `string` or `enum` | `number` |
| `unit` | The UCUM code, the standard list of units | `Cel` (degrees Celsius) |
| `range` | The possible values. Outside them, the sensor is probably broken. | `{"min": -20, "max": 60}` |
| `source` | Where it comes from: a bus address, or a pin or variable on the chip | Modbus input register 0 (`table: input`, `register: 0`), scale 0.1 |
| `sampleSec`, `historySec` | How often to read it, and how much history to keep | `5`, `3600` |
| `privacy` | `public`, `internal`, `private` or `never-share` (Part 5) | `internal` |
| `writable` | May HEART ever change it? Default: no. | `false` |
| `physical` | Does changing it move, heat, power or switch something? | `true` for a setpoint |
| `safety` | Is it part of a safety function? If so: read-only, always. | `true` for a pressure trip |
| `derive` | Summaries to keep, from the shared statistic list: `value` (latest), `min`, `max`, `mean`, `stddev`, `trend` (units per minute, least squares), `overshoot` (% of the setpoint step), `count` (events in the window) | `["mean", "trend"]` |
| `alerts` | When to raise a fault code by itself | out of range, `sensors.out-of-range` |

A table also has `format` (`heart-signals/1`), `system` (the system ID) and, once a person has reviewed it, `reviewed`: `{"by", "at"}`, who reviewed every signal and on which date. A signal is a **draft** while its `draft` member is `true`; the generator marks every signal it drafts that way.

**HC 15.1(1)** *[Advanced]* A table may also carry `$comment`, free text for people such as a licence line (at most 500 characters).

> *Note (informative).* A HEART gives `$comment` no meaning.

### Where signals can come from

| `protocol` | Fields | Example |
|---|---|---|
| `modbus-tcp`, `modbus-rtu` | **HC 15.1(2)** *[Advanced]* `table` (`holding`, `input`, `coil`, `discrete`), `scale`, `offset`, and `register`, which shall be the 0-based protocol address within `table`, as sent on the wire, never an old reference number such as 30001 or 40021 (no test yet) | An air conditioner's control board |
| `can` | `frameId`, `startBit`, `bits`, `byteOrder`, `signed`, `scale`, `offset` | A vehicle, a chiller, a battery |
| `on-chip` | `symbol` (a firmware variable) or `channel` (an ADC channel or pin) | A microcontroller reading its own sensors |
| Any adapter of API Standard 14.3 | Following that adapter's request format | BACnet, OPC UA, I²C |

---

## 2. The rules

1. **HC 15.2(1)** *[Advanced]* **Declared or invisible.** A HEART that has loaded a signal table shall not read from the device, serve or send any signal that the table does not declare (test `P8-SIGNAL-DECLARED`).
2. **HC 15.2(2)** *[Advanced]* **Reviewed before use.** A HEART shall not load a signal table that has no `reviewed` entry, or that still has a signal marked `draft` (test `P8-SIGNAL-REVIEWED`). **HC 15.2(2)(a)** *[Advanced]* When it refuses a table, the HEART shall serve none of its signals and shall say why, at start-up or in a `software.config-invalid` alert (test `P8-SIGNAL-REVIEWED`).
3. **HC 15.2(3)** *[Advanced; upgrades HC 6.2.3(7)]* **Writable only on purpose.** A HEART shall write a signal only when its `writable` is `true` (absent means `false`), and only as its property, `PUT /heart/v1/properties/{name}`, whatever route the change takes: through the approval gate of Part 6 like any action, with `property:<name>` as its one allowlist target and an envelope on `value`, and as a physical action when the signal is `physical` (test `P6-PROPERTY-ROUTES`).

   > *Note (informative).* This is the rule "One value, one target" of Part 6 (HC 6.2.3(7) to HC 6.2.3(9)) applied to signals.
4. **HC 15.2(4)** *[Advanced; upgrades HC 6.9(7)]* **Safety signals are read-only.** A HEART shall not load a signal table in which a signal marked `safety` is `writable` (test `P8-SIGNAL-SAFETY`). **HC 15.2(4)(a)** *[Advanced; upgrades HC 6.9(7)]* A HEART shall refuse every write of a signal marked `safety`, by every route, and send nothing to the device (test `P8-SIGNAL-SAFETY`).

   > *Note (informative).* The schema also rejects such a table. HEART watches safety signals; it never controls them (Part 6, Section 9).
5. **HC 15.2(5)** *[Advanced; upgrades HC 6.9(2)]* **Watching never disturbs control.** A HEART shall not read signals from inside a control loop (test `P8-SIGNAL-QUIET`). **HC 15.2(5)(a)** *[Advanced]* While the HEART reads every signal of its table at its `sampleSec`, the controller's cycle time and jitter shall stay within the limits that the test sheet states for the controller (test `P8-SIGNAL-QUIET`). **HC 15.2(5)(b)** *[Advanced]* A HEART shall read each address of its table at most once per that signal's `sampleSec` (test `P8-SIGNAL-QUIET`). **HC 15.2(5)(c)** *[Advanced]* A HEART should read from copies or shadow registers where the device has them.

   > *Note (informative).* Reading at a priority below the control loop's is the usual way to meet HC 15.2(5)(a).
6. **HC 15.2(6)** *[Advanced; upgrades HC 5.4.1(1)]* **Personal signals are private.** A signal table shall mark every signal about a person (one that says whether a person is present, where a person is, or what a person says or looks like, such as occupancy, location, voice or camera) `private` or `never-share` (test `P8-SIGNAL-PERSONAL`).
7. **HC 15.2(7)** *[Advanced]* **Budgets are fixed.** A HEART's memory for signals, its stored history and its flash writes per hour shall stay at or below the ceilings that the product states in its test sheet (test `P8-SIGNAL-BUDGET`). **HC 15.2(7)(a)** *[Advanced]* A HEART given a signal table whose sampling and history would pass those ceilings shall refuse the table, or hold its history to the ceilings, and say which (test `P8-SIGNAL-BUDGET`).

   > *Note (informative).* Fixed ceilings keep watching from filling the device's memory or wearing out its flash.

---

## 3. From what you have to a sealed table *(informative)*

```
register map (CSV) ─┐
CAN database (.dbc) ├──► draft ──► a person checks ──► seal ──► use
firmware header (.h)┘    (all signals marked draft,           (reviewed: who, when)
                          nothing writable)
```

The generator, `heart-templates/tools/heart_signals.py`, has four steps:

| Step | Command | What it does |
|---|---|---|
| **Draft** | `heart_signals.py draft --system com.acme.chiller --modbus regs.csv --dbc bus.dbc --header signals.h > signals.json` | Turns every register, CAN signal and annotated variable into a draft signal. Converts units to UCUM. |
| **Check** | `heart_signals.py check signals.json` | Lists errors, and every decision still to make |
| **Seal** | `heart_signals.py seal signals.json --by "A. Engineer"` | Marks the table reviewed. Refused while anything is a draft or wrong. |
| **Export** | `heart_signals.py export signals.json --out custom/` | Writes property definitions that `heartd` loads (Modbus signals, today) |
| **Export as C** | `heart_signals.py export signals.json --out main/heart_signals.h` | Writes every signal as a C table for a device, so the chip needs no JSON parser. Used by the `esp32-full` template. |

**What the generator does on its own, so the reviewer doesn't have to start from nothing:**

- Every signal is a **draft**, and **nothing is writable**, even if the register map says it can be written. The reviewer is told, and decides.
- Names that suggest a **person** (occupancy, location, voice) are made **private**.
- Names that suggest a **safety function** (trip, interlock, emergency stop) are marked **safety**, so they can never be made writable.
- Names that suggest an **actuator** (motor, valve, setpoint) get a note: "if made writable, also set physical".
- A missing **range** gets a note, because without one a broken sensor cannot be noticed.

### Annotating firmware variables

The generator reads simple C declarations, with optional hints after `// heart:`

```c
volatile float room_temp_c;       // heart: unit=Cel range=-40..85 title="Room temperature"
volatile uint16_t fan_rpm;        // heart: unit=rpm range=0..3000
volatile float fan_speed_target;  // heart: unit=% range=0..100 writable
```

`writable` here is only a suggestion to the reviewer. It never makes a signal writable by itself.

---

## 4. How a signal table fits the rest of HEART *(informative)*

| HEART part | How signals appear |
|---|---|
| **Part 3 (Information Model)** | Each signal is a **property**: readable at `/heart/v1/properties/{name}`, with its unit, quality and time |
| **Part 3, fault codes** | `alerts` raise standard codes such as `sensors.out-of-range` and `sensors.stuck` |
| **Part 2 (Autonomy Levels)** | Signals give the evidence for "why" at A2, and the trends a Playbook watches at A4 |
| **Part 5 (Privacy)** | Each signal's `privacy` decides who may read it, and whether it may ever reach an AI model |
| **Part 6 (Human Control)** | Writing a signal is an action on its property, with one allowlist target `property:<name>`, and physical writes need a person's proof of presence |
| **Templates** | The Full starter templates (first: `esp32-full`) use the sealed table, exported as C, and serve each signal as a property |

---

## 5. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Export for CAN and on-chip sources** | Export writes Modbus definitions today. CAN definitions need the CAN adapter's request format to be published. |
| **More source formats** | OPC UA node sets, BACnet object lists, EtherCAT ESI files and ELF symbol tables would cover most other products. |
| **Derived signals on small chips** | `mean`, `trend` and `stddev` need fixed-memory formulas for microcontrollers. |
