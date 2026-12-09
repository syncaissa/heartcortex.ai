// The three reading tracks (spec/HEART-Start-Here.md), and which part of each document belongs to which track.
// SPDX-License-Identifier: Apache-2.0
//
// Used by website/build.mjs to label every document on the site. A document may carry its own line instead,
// near its top: "**Track:** Track 1, Sections 1 to 5; Track 2, the rest." That line wins over this table, so
// once the documents carry their own lines, this table only covers what they do not.
// The tracks a document belongs to are read from its line: "Track 1" -> 1, "Track 2" -> 2, "Track 3" -> 3,
// "Every track" or "All tracks" -> all three.

export const TRACK_NAMES = { 1: "Track 1", 2: "Track 2", 3: "Track 3" };

export const TRACK_LINES = {
  // The reading guide itself
  "spec/HEART-Start-Here.md": "Every track: start here, and pick your track.",
  "spec/HEART-Track-1.md": "Track 1: the reading list for HEART Basic, A1.",
  "spec/HEART-Track-2.md": "Track 2: what HEART Connected, A1 or A2, adds to Track 1.",
  "spec/HEART-Track-3.md": "Track 3: what HEART Full, A3 to A5, fleets and machines add to Track 2.",

  // The standard
  "spec/README.md": "Every track: the list of files. New here? Read Start Here first.",
  "spec/HEART-Standards-Family.md": "Every track, optional: the map of the nine parts, and Autonomy Level vs Feature Set.",
  "spec/HEART-Basic-Profile-1.0.md": "Track 1: all of it.",
  "spec/HEART-Part-1-Basics-1.0.md": "Track 1: \"In one minute\", Sections 1, 2, 4 to 7 and 10. Track 2 adds Section 8. Track 3 adds Section 9. Sections 3 and 11 to 13 are background.",
  "spec/HEART-Part-2-Autonomy-Levels-1.0.md": "Track 1: \"In one minute\", Sections 2 and 3, A0 to A2 in Section 4, Rules 2, 4 and 6, and Section 8. Track 2 adds Sections 7 and 9. Track 3 adds A3 to A5, Rules 1, 3, 5 and 7, and Sections 6, 10 and 11.",
  "spec/HEART-Part-3-Information-Model-1.0.md": "Track 1: \"In one minute\", Sections 2, 3.1, 3.2, 3.4, 4, 5.1 to 5.4, 5.6, 5.7, 7 and 9. Track 2 adds 3.3, 3.7, 5.8, 8, 10 and 11. Track 3 adds 3.5, 3.6 and 6. Sections 5.5, 12 and 13 are reference.",
  "spec/HEART-Part-4-Connections-1.0.md": "Track 1: \"In one minute\", Sections 1, 2, 3.1 to 3.3, 3.5, 4.1 to 4.3, 4.6, 5, 7.1 and 13, and 12 for microcontrollers. Track 2: the rest (3.4, 4.4, 4.5, 6, 7.2 to 7.4, 8 to 11).",
  "spec/HEART-Part-6-Human-Control-and-Safety-1.0.md": "Track 1: \"In one minute\" and Section 9. Track 2 adds Sections 2.1 to 2.4 (the human column of 2.3), 3 and 10. Track 3 adds all of 2.3, Sections 4 to 8, and 9.1 to 9.6.",
  "spec/HEART-Part-9-Testing-and-Certification-1.0.md": "Track 1: \"In one minute\", Sections 2, 3.1, 5.1, 5.2, 7 and 8. Track 2 adds 6.3, 6.4, 6.7 and 10. Track 3 adds 5.3, 6.1, 6.5, 6.6 and 6.8. Each track page lists its tests.",
  "spec/HEART-Part-8-Product-Fit-1.0.md": "Track 3 (Stop 3C): all of it, if your product is a machine that moves or acts in the world. Track 2 needs only Section 3 (claiming a profile).",
  "spec/HEART-API-Standard-1.0.md": "Track 1: Sections 5.1 and 13.1 (the operation tables), and the Section status table to find where each rule now lives (Parts 1 to 8). Track 2 adds Section 5.6 (error codes). Track 3 adds 7.4 (the brain switch; read the HEART Kill Switch document first). The other sections are pointers.",
  "spec/HEART-Core-Standard-1.0.md": "Track 3 only (Stop 3B): Sections 1 to 9, 11 and 12; Section 10 for machines (Stop 3C).",
  "spec/HEART-Signal-Tables-1.0.md": "Track 2: all of it, if your product serves many signals (Modbus, CAN, firmware variables).",
  "spec/HEART-Monitor-1.0.md": "Track 1: \"In one minute\", Sections 2, 3 and 5 to 8 (not 7.1), if you report to a monitor site. Track 2 adds 7.1, 9 and 11. Sections 4 and 10 are for people running a site.",
  "spec/HEART-Command-Center-1.0.md": "Track 3 only (Stop 3B): all of it, if your product uses an AI brain at A3 or above.",
  "spec/HEART-Warden-1.0.md": "Track 3 only (Stop 3B, and Stop 3C for machines): all of it, if your product runs an AI model on the device itself.",
  "spec/HEART-Security-Rules-Explained-1.0.md": "Track 2: \"In one minute\", \"How to read this\", S3, S4, S5 and S6. Track 3 adds S1 and S2. Section 7 is background.",
  "spec/HEART-Design-Note-1-Brain-and-Heart.md": "Track 3 (Stop 3B): Sections 1 to 5. Section 6 is background.",
  "spec/KILL-SWITCH-TRACEABILITY.md": "Track 3 (Stop 3B): reference. Every rule of the kill switch's three documents, with the tests that cite it.",

  // The worked guides
  "guides/README.md": "Every track: pick the guide closest to your product.",
  "guides/Pacemaker.md": "Track 1: monitoring only, HEART Basic, A1.",
  "guides/3D-Printer.md": "Track 1: monitoring only, HEART Basic, A1.",
  "guides/EV-Charger.md": "Track 1: monitoring only, HEART Basic, A1.",
  "guides/Water-Pump-Station.md": "Track 1: monitoring a PLC, HEART Basic, A1. Track 3 readers building machines (Stop 3C) read it too.",
  "guides/Dog-Tracking-Collar.md": "Track 2: private location, and a person's changes that run at once or wait for proof of presence.",
  "guides/Warehouse-Robot.md": "Track 3 (Stop 3C): control authority on a machine that moves: one holder, leases that run out into a policy, and the person at the machine.",
  "guides/Rover.md": "Track 3 (Stop 3C): the space profile across a long, broken link: commands that expire, a timeline approved once, two people across the light delay.",
  "guides/Thermostat.md": "Track 2: every change is physical and waits for a person. Its AI suggestions preview Track 3 (A3).",
  "guides/Birdhouse-Camera.md": "Track 3 (Stop 3A): adopted Playbooks inside an envelope.",
  "guides/Online-Shop-Server.md": "Track 3 (Stop 3A): self-healing Playbooks, A4.",
  "guides/AC-Temperature-Controller.md": "Track 3 (Stop 3A): HEART Full with heartd beside the control firmware.",
  "guides/Greenhouse-Irrigation.md": "Track 3 (Stop 3B): the brain proposes, a Trial with one approval and automatic undo.",
  "guides/Photo-Editing-Software.md": "Track 3 (Stop 3B): the HEART Core inside an app.",
};

// The published 1.0 documents (/spec/1.0/), where their 1.0 line differs from the line above. A 1.0 document's own
// "**Track:**" line still wins.
export const TRACK_LINES_1_0 = {
  "spec/KILL-SWITCH-TRACEABILITY.md": "Track 3 (Stop 3B): reference. Every MUST of the kill switch's three documents, with the tests that cite it.",
};

// The Rust HEART Core serves HEART Full: all of its documents are for Track 3.
export const CORE_LINE = "Track 3: the reference implementation of HEART Full.";

// Which tracks a line names.
export function tracksOf(line) {
  if (!line) return [];
  if (/\b(Every|All) tracks?\b/i.test(line)) return [1, 2, 3];
  return [1, 2, 3].filter((n) => new RegExp(`\\b${TRACK_NAMES[n]}\\b`).test(line));
}

// The line for one document: its own "**Track:**" line if it has one, else the table above.
export function trackLine(path, markdown) {
  const own = markdown.slice(0, 3000).match(/^\*\*Track:\*\*\s*(.+)$/m);
  if (own) return own[1].trim();
  if (TRACK_LINES[path]) return TRACK_LINES[path];
  if (path.startsWith("heart-core-rs/")) return CORE_LINE;
  return null;
}
