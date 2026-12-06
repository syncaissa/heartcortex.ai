#!/usr/bin/env python3
"""Drafts, checks, seals and exports HEART signal tables (signals.json).
Template: heart/embeddedstandard/signals/v1.2611
SPDX-License-Identifier: Apache-2.0

"Every signal" in a product, made practical: draft the table from what the
engineers already have, let a person check it, then use it.

  heart_signals.py draft --system com.acme.chiller --modbus registers.csv --dbc bus.dbc --header signals.h > signals.json
  heart_signals.py check signals.json          what still needs a person's decision
  heart_signals.py seal signals.json --by "A. Engineer"   marks it reviewed (only when nothing is left to decide)
  heart_signals.py export signals.json --out custom/      property definitions for heartd (Modbus signals)
  heart_signals.py export signals.json --out main/heart_signals.h   C table for the ESP32 Full starter

The generator is careful by default: every signal is a draft, nothing is
writable, privacy is "internal" (or "private" if the name suggests a person),
and anything that looks like a safety signal is marked read-only.
Standard library only. Set the format: HEART Signal Tables 1.0.
"""
import argparse, csv, datetime, json, pathlib, re, sys

FORMAT = "heart-signals/1"

# Common engineering units to UCUM, the standard code list HEART uses.
UCUM = {"degc": "Cel", "°c": "Cel", "c": "Cel", "celsius": "Cel", "degf": "[degF]", "°f": "[degF]", "k": "K",
        "v": "V", "mv": "mV", "a": "A", "ma": "mA", "w": "W", "kw": "kW", "kwh": "kW.h", "wh": "W.h", "hz": "Hz",
        "%": "%", "pct": "%", "percent": "%", "rpm": "/min", "1/min": "/min", "bar": "bar", "mbar": "mbar", "pa": "Pa",
        "kpa": "kPa", "psi": "[psi]", "m": "m", "mm": "mm", "cm": "cm", "km/h": "km/h", "kph": "km/h", "m/s": "m/s",
        "l": "L", "l/min": "L/min", "lpm": "L/min", "s": "s", "ms": "ms", "min": "min", "h": "h", "g": "g", "kg": "kg",
        "lx": "lx", "lux": "lx", "db": "dB", "ppm": "[ppm]", "nm": "N.m"}
PERSONAL = re.compile(r"occup|presen|person|people|user|owner|gps|lat(itude)?$|lon(gitude)?$|location|camera|voice|mic|audio|face|badge|pin_code", re.I)
SAFETY = re.compile(r"estop|e_stop|emergency|trip|interlock|safety|overheat|over_temp|overpressure|high_pressure|low_pressure|limit_switch|guard_door|light_curtain", re.I)
FAULT_CODE = re.compile(r"^[a-z0-9]+(\.[a-z0-9-]+)+$")   # Part 3, Section 5
SEVERITIES = ("info", "warning", "error", "critical")
PHYSICAL = re.compile(r"motor|pump|valve|heater|relay|fan|compressor|setpoint|speed|position|output|actuator|door|lock|brake|power", re.I)


def ucum(unit, notes):
    if not unit:
        return None
    if unit.strip() in set(UCUM.values()):
        return unit.strip()
    code = UCUM.get(unit.strip().lower())
    if code is None:
        notes.append(f"unit '{unit}' kept as written: check it is a UCUM code")
        return unit.strip()
    return code


def slug(text):
    return re.sub(r"[^a-z0-9_]+", "_", text.strip().lower()).strip("_") or "signal"


def careful(sig, raw_name, suggested_writable=False):
    """The fail-closed defaults every drafted signal gets."""
    notes = sig.setdefault("notes", [])
    sig["draft"] = True
    sig["writable"] = False
    sig["privacy"] = "internal"
    if PERSONAL.search(raw_name):
        sig["privacy"] = "private"
        notes.append("the name suggests personal data: kept private (GDPR)")
    if SAFETY.search(raw_name):
        sig["safety"] = True
        notes.append("looks like a safety signal: read-only, always. Confirm it is wired to the safety circuit, not controlled by HEART")
    elif suggested_writable:
        notes.append("the source says this can be written: set writable only if HEART should ever change it")
        if PHYSICAL.search(raw_name):
            notes.append("writing it would affect the real world: if made writable, also set physical")
    if not sig.get("range"):
        notes.append("no range given: add one, so a broken sensor can be noticed")
    if not notes:
        del sig["notes"]
    return sig


# ---------------------------------------------------------------- sources

def from_modbus(path, prefix, target):
    """CSV columns: name,title,table,register,type,scale,unit,min,max,writable,description"""
    out = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            notes = []
            table = (row.get("table") or "holding").strip().lower()
            kind = (row.get("type") or "number").strip().lower()
            sig = {"name": f"{prefix}.{slug(row['name'])}", "title": row.get("title") or row["name"],
                   "type": "boolean" if table in ("coil", "discrete") or kind == "bool" else ("integer" if kind in ("int", "integer", "uint16", "int16") else "number"),
                   "source": {"protocol": "modbus-tcp", "target": target, "table": table, "register": int(row["register"])}}
            if row.get("description"):
                sig["description"] = row["description"]
            if row.get("scale") and float(row["scale"]) != 1:
                sig["source"]["scale"] = float(row["scale"])
                if sig["type"] == "integer":
                    sig["type"] = "number"  # a scaled register holds fractions
            unit = ucum(row.get("unit"), notes)
            if unit:
                sig["unit"] = unit
            rng = {k: float(row[k]) for k in ("min", "max") if row.get(k) not in (None, "")}
            if rng:
                sig["range"] = rng
            sig["notes"] = notes
            out.append(careful(sig, row["name"], (row.get("writable") or "").strip().lower() in ("1", "yes", "true", "rw")))
    return out


DBC_MSG = re.compile(r"^BO_\s+(\d+)\s+(\w+)\s*:")
DBC_SIG = re.compile(r'^\s*SG_\s+(\w+)\s*(?:\w+\s*)?:\s*(\d+)\|(\d+)@([01])([+-])\s*\(([^,]+),([^)]+)\)\s*\[([^|]*)\|([^\]]*)\]\s*"([^"]*)"')


def from_dbc(path, prefix):
    """A CAN database (.dbc): every SG_ line becomes a signal of its BO_ frame."""
    out, frame, frame_name = [], None, ""
    for line in pathlib.Path(path).read_text(errors="replace").splitlines():
        m = DBC_MSG.match(line)
        if m:
            frame, frame_name = int(m.group(1)), m.group(2)
            continue
        m = DBC_SIG.match(line)
        if not m or frame is None:
            continue
        name, start, bits, order, sign, scale, offset, lo, hi, unit = m.groups()
        notes = []
        sig = {"name": f"{prefix}.{slug(frame_name)}_{slug(name)}", "title": f"{name} ({frame_name})",
               "type": "boolean" if int(bits) == 1 else "number",
               "source": {"protocol": "can", "frameId": f"0x{frame & 0x1FFFFFFF:X}", "startBit": int(start), "bits": int(bits),
                          "byteOrder": "little" if order == "1" else "big", "signed": sign == "-"}}
        if float(scale) != 1:
            sig["source"]["scale"] = float(scale)
        if float(offset) != 0:
            sig["source"]["offset"] = float(offset)
        code = ucum(unit, notes)
        if code:
            sig["unit"] = code
        try:
            lo_f, hi_f = float(lo), float(hi)
            if lo_f != hi_f:
                sig["range"] = {"min": lo_f, "max": hi_f}
        except ValueError:
            pass
        sig["notes"] = notes
        out.append(careful(sig, name))
    return out


C_VAR = re.compile(r"^\s*(?:extern\s+)?(?:volatile\s+)?(?:const\s+)?(float|double|u?int\d*_t|int|unsigned|bool|_Bool|char)\s+(\w+)\s*;\s*(?://\s*(.*))?$")


def from_header(path, prefix):
    """Firmware variables, one per line. Optional notes after //, such as:
    volatile float room_temp_c;  // heart: unit=Cel range=-40..85 title="Room temperature" """
    out = []
    for line in pathlib.Path(path).read_text(errors="replace").splitlines():
        m = C_VAR.match(line)
        if not m:
            continue
        ctype, name, comment = m.groups()
        notes, hints = [], {}
        if comment and comment.strip().startswith("heart:"):
            for k, v in re.findall(r'(\w+)=("[^"]*"|\S+)', comment):
                hints[k] = v.strip('"')
            for word in re.findall(r'(?<![\w=])(writable)(?![\w=])', comment):
                hints[word] = True
        sig = {"name": f"{prefix}.{slug(name)}", "title": hints.get("title", name.replace("_", " ").capitalize()),
               "type": "boolean" if ctype in ("bool", "_Bool") else ("number" if ctype in ("float", "double") else "integer"),
               "source": {"protocol": "on-chip", "symbol": name}}
        code = ucum(hints.get("unit"), notes)
        if code:
            sig["unit"] = code
        if "range" in hints and ".." in hints["range"]:
            lo, hi = hints["range"].split("..")
            sig["range"] = {"min": float(lo), "max": float(hi)}
        sig["notes"] = notes
        out.append(careful(sig, name, "writable" in hints))
    return out


# ---------------------------------------------------------------- check, seal, export

def problems(table):
    """What a person must still decide, and what is outright wrong."""
    errors, todo = [], []
    if table.get("format") != FORMAT:
        errors.append(f"format must be {FORMAT}")
    names = set()
    for s in table.get("signals", []):
        n = s.get("name", "?")
        if n in names:
            errors.append(f"{n}: listed twice")
        names.add(n)
        if not re.match(r"^[a-z0-9]+(\.[a-z0-9-]+)+\.[a-z0-9_]+$", n):
            errors.append(f"{n}: name must be the system's reverse-DNS prefix and a lower-case signal name")
        if s.get("safety") and s.get("writable"):
            errors.append(f"{n}: a safety signal can never be writable")
        if s.get("writable") and s.get("privacy") in (None, "never-share"):
            errors.append(f"{n}: a writable signal needs a privacy level other than never-share")
        if s.get("type") == "enum" and not s.get("values"):
            errors.append(f"{n}: an enum needs its values")
        for al in s.get("alerts", []):
            code = al.get("code")
            if not isinstance(code, str) or not FAULT_CODE.match(code) or len(code) > 47:
                errors.append(f"{n}: alert code {code!r} must be a fault code such as sensors.out-of-range, at most 47 characters")
            if "severity" in al and al["severity"] not in SEVERITIES:
                errors.append(f"{n}: alert severity must be one of {', '.join(SEVERITIES)}")
        if s.get("draft"):
            todo.append(f"{n}: still a draft" + (": " + "; ".join(s.get("notes", [])) if s.get("notes") else ""))
    return errors, todo


def cmd_draft(a):
    prefix = a.prefix or a.system
    signals = []
    for path in a.modbus or []:
        signals += from_modbus(path, prefix, a.modbus_target)
    for path in a.dbc or []:
        signals += from_dbc(path, prefix)
    for path in a.header or []:
        signals += from_header(path, prefix)
    table = {"format": FORMAT, "system": a.system, "signals": signals}
    if a.template:
        table["template"] = a.template
    print(json.dumps(table, indent=2))
    print(f"drafted {len(signals)} signals: every one needs a person's check before use", file=sys.stderr)


def cmd_check(a):
    table = json.loads(pathlib.Path(a.table).read_text())
    errors, todo = problems(table)
    try:  # Use the official schema too, if jsonschema and the spec are available.
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        spec = pathlib.Path(__file__).resolve().parents[2] / "specification_heartcortex" / "Version1" / "schemas" / "1.0"
        docs = [json.loads(p.read_text()) for p in spec.glob("*.json")]
        reg = Registry().with_resources([(d["$id"], Resource.from_contents(d)) for d in docs])
        schema = json.loads((spec / "signal-table.schema.json").read_text())
        errors += [f"schema: {'/'.join(map(str, e.absolute_path)) or 'table'}: {e.message}"
                   for e in Draft202012Validator(schema, registry=reg).iter_errors(table)]
    except (ImportError, FileNotFoundError):
        pass
    for e in errors:
        print(f"ERROR  {e}")
    for t in todo:
        print(f"TODO   {t}")
    n = len(table.get("signals", []))
    writable = sum(1 for s in table.get("signals", []) if s.get("writable"))
    print(f"{n} signals, {writable} writable, {len(todo)} drafts, {len(errors)} errors, "
          f"{'reviewed by ' + table['reviewed']['by'] if table.get('reviewed') else 'not yet reviewed'}")
    return 1 if errors else 0


def cmd_seal(a):
    path = pathlib.Path(a.table)
    table = json.loads(path.read_text())
    errors, todo = problems(table)
    if errors or todo:
        print("Cannot seal: fix the errors and decide every draft first (heart_signals.py check).", file=sys.stderr)
        return 1
    table["reviewed"] = {"by": a.by, "at": datetime.date.today().isoformat()}
    path.write_text(json.dumps(table, indent=2) + "\n")
    print(f"sealed: {len(table['signals'])} signals reviewed by {a.by}")
    return 0


def c_string(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def c_source(src, kind="number"):
    """Compact source text that a template's port layer reads, such as adc:3, gpio:5 or modbus:input:30001."""
    proto = src.get("protocol", "")
    if proto == "on-chip":
        if src.get("symbol"):
            return f"sym:{src['symbol']}"
        return f"{'gpio' if kind == 'boolean' else 'adc'}:{src.get('channel', 0)}"
    if proto.startswith("modbus"):
        return f"modbus:{src.get('table', 'holding')}:{src.get('register', 0)}"
    if proto == "can":
        return f"can:{src.get('frameId', 0)}:{src.get('startBit', 0)}:{src.get('bits', 0)}"
    return proto or "none"


def export_c(table, out):
    """The sealed table as a C header: no JSON parser needed on the chip."""
    kinds = {"number": "HEART_NUMBER", "integer": "HEART_INTEGER", "boolean": "HEART_BOOLEAN", "string": "HEART_STRING", "enum": "HEART_STRING"}
    privacy = {"public": "HEART_PUBLIC", "internal": "HEART_INTERNAL", "private": "HEART_PRIVATE", "never-share": "HEART_NEVER_SHARE"}
    rows = []
    for s in table["signals"]:
        rng, src = s.get("range") or {}, s.get("source", {})
        has_range = {"min", "max"} <= set(rng)
        alert = next((al for al in s.get("alerts", []) if al.get("when") == "outside-range"), None)
        code = c_string(alert["code"]) if alert and alert.get("code") else "0"
        severity = c_string(alert["severity"]) if alert and alert.get("severity") else "0"
        rows.append("    {%s, %s, %s, %s, %d, %r, %r, %s, %d, %d, %d, %d, %s, %r, %r, %s, %s}," % (
            c_string(s["name"]), c_string(s.get("title", s["name"])), c_string(s.get("unit", "")), kinds[s["type"]],
            has_range, float(rng.get("min", 0)), float(rng.get("max", 0)), privacy[s.get("privacy", "internal")],
            int(bool(s.get("writable")) and not s.get("safety")), int(bool(s.get("physical"))), int(bool(s.get("safety"))),
            int(alert is not None), c_string(c_source(src, s["type"])), float(src.get("scale", 1)), float(src.get("offset", 0)),
            code, severity))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("/* Generated by heart_signals.py from a sealed signal table. Do not edit: change signals.json,\n"
                   " * have a person check it, seal it, and export again.\n"
                   f" * System: {table['system']}   Reviewed by: {table['reviewed']['by']} on {table['reviewed']['at']}\n"
                   + (f" * Template: {table['template']}\n" if table.get("template") else "") +
                   " * SPDX-License-Identifier: Apache-2.0\n */\n"
                   "#ifndef HEART_SIGNALS_H\n#define HEART_SIGNALS_H\n#include \"heart_core.h\"\n\n"
                   f"#define HEART_SIGNALS_REVIEWED_BY {c_string(table['reviewed']['by'])}\n\n"
                   "/* name, title, unit, type, has_range, min, max, privacy, writable, physical, safety,\n"
                   "   alert_outside_range, source, scale, offset, alert_code, alert_severity (0: sensors.out-of-range, warning) */\n"
                   "static const heart_signal_t HEART_SIGNALS[] = {\n" + "\n".join(rows) + "\n};\n"
                   "#define HEART_SIGNAL_COUNT (sizeof HEART_SIGNALS / sizeof HEART_SIGNALS[0])\n\n#endif\n")
    print(f"exported {len(rows)} signals to {out}")
    return 0


def cmd_export(a):
    """Modbus signals become property definitions for heartd's custom folder; a .h file gets every signal as a C table."""
    table = json.loads(pathlib.Path(a.table).read_text())
    errors, todo = problems(table)
    if errors or todo or not table.get("reviewed"):
        print("Export needs a sealed table: no errors, no drafts, and reviewed.", file=sys.stderr)
        return 1
    if a.out.endswith(".h"):
        return export_c(table, pathlib.Path(a.out))
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fn = {"holding": 3, "input": 4, "coil": 1, "discrete": 2}
    done = 0
    for s in table["signals"]:
        src = s["source"]
        if src["protocol"] != "modbus-tcp":
            continue
        value = {"from": "registers[0]"}
        if src.get("scale", 1) != 1:
            value["scale"] = src["scale"]
        if src.get("offset", 0):
            value["offset"] = src["offset"]
        schema = {"type": {"enum": "string"}.get(s["type"], s["type"])}
        if s.get("range") and s["type"] in ("number", "integer"):
            schema.update({"minimum": s["range"]["min"], "maximum": s["range"]["max"]} if {"min", "max"} <= set(s["range"]) else {})
        definition = {"name": s["name"], "kind": "property", "title": s["title"],
                      "description": s.get("description", s["title"]), "valueSchema": schema,
                      "writable": bool(s.get("writable")) and not s.get("safety"), "privacy": s["privacy"],
                      "native": {"protocol": "modbus-tcp", "target": src.get("target", "unit:1"),
                                 "request": {"function": fn.get(src.get("table", "holding"), 3), "register": src["register"], "count": src.get("count", 1)},
                                 "response": {"extract": {"value": value}}, "timeoutMs": 1000}}
        if s.get("unit"):
            definition["unit"] = s["unit"]
        if definition["writable"] and s.get("physical"):
            definition["physical"] = True  # writing it is a physical action (Part 6, Section 2)
        (out / f"{s['name'].rsplit('.', 1)[1]}.json").write_text(json.dumps(definition, indent=2) + "\n")
        done += 1
    print(f"exported {done} Modbus signals to {out}/")
    return 0


def main():
    p = argparse.ArgumentParser(description="Draft, check, seal and export HEART signal tables.")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft")
    d.add_argument("--system", required=True)
    d.add_argument("--prefix", help="name prefix for signals (default: the system ID)")
    d.add_argument("--template")
    d.add_argument("--modbus", action="append", help="register map CSV")
    d.add_argument("--modbus-target", default="unit:1", help="adapter target for Modbus signals")
    d.add_argument("--dbc", action="append", help="CAN database")
    d.add_argument("--header", action="append", help="C header with firmware variables")
    for name in ("check", "seal", "export"):
        c = sub.add_parser(name)
        c.add_argument("table")
        if name == "seal":
            c.add_argument("--by", required=True)
        if name == "export":
            c.add_argument("--out", required=True)
    a = p.parse_args()
    sys.exit({"draft": cmd_draft, "check": cmd_check, "seal": cmd_seal, "export": cmd_export}[a.cmd](a) or 0)


if __name__ == "__main__":
    main()
