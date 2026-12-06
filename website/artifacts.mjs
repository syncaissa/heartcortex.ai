// Builds every file that lives in the B2 bucket: the program downloads, the catalog, the paper, and manifest.json.
// SPDX-License-Identifier: Apache-2.0
//
// B2 is the source of truth for these files: the site (FrontEnd/worker.js) serves them from the bucket,
// as listed in manifest.json. website/publish-b2.mjs uploads them; the tests load them into a stand-in for B2.
//
// Bucket layout. Every name carries its version, and nothing is ever overwritten or deleted, so every
// version ever published stays downloadable:
//   manifest.json                                         every version published, newest first; written last
//   downloads/heart-<template>-<release>.zip              one per template, per release (release from heart-templates/catalog.json)
//   downloads/heart-templates-<release>.zip               all templates of a release
//   downloads/catalog-<release>.json                      the template catalog of a release
//   downloads/heart-core-rs-<version>.zip                 the Rust HEART Core source (version from heart-core-rs/Cargo.toml)
//   paper/HEART-Embedded-Systems-Paper-<date>.pdf         each version of the paper (the site shows it only when SHOW_PAPER is on)
//   downloads/redteam-episodes-<rules>.tar.gz             every event log and transcript of a red-team round (redteam/results/, made by
//                                                         redteam/RUNBOOK.md section 11; its SHA-256 beside it in <name>.sha256)
import { readFileSync, readdirSync, statSync, existsSync } from "node:fs";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";

export const ROOT = fileURLToPath(new URL("../", import.meta.url));
const SKIP = /(^|\/)(__pycache__|node_modules|target|\.git|\.venv)(\/|$)|\.pyc$|^heart-core-rs\/(conformance\/results\.local\.json|examples\/pump-station\/state\.(json|tmp))$/;

function walk(dir) {
  const out = [];
  for (const name of readdirSync(join(ROOT, dir)).sort()) {
    const rel = `${dir}/${name}`;
    if (SKIP.test(rel)) continue;
    if (statSync(join(ROOT, rel)).isDirectory()) out.push(...walk(rel));
    else out.push(rel);
  }
  return out;
}

// ---- ZIP (stored, no compression), with a fixed date so the same files always give the same bytes

const CRC = new Uint32Array(256).map((_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
function crc32(bytes) {
  let c = 0xffffffff;
  for (const b of bytes) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

export function zip(entries) {
  const parts = [], central = [];
  let offset = 0;
  const time = 0, date = ((2026 - 1980) << 9) | (11 << 5) | 8;
  for (const e of entries) {
    const name = Buffer.from(e.name, "utf8"), data = e.data, crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt16LE(0x0800, 6);
    local.writeUInt16LE(time, 10); local.writeUInt16LE(date, 12);
    local.writeUInt32LE(crc, 14); local.writeUInt32LE(data.length, 18); local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(name.length, 26);
    parts.push(local, name, data);
    const c = Buffer.alloc(46);
    c.writeUInt32LE(0x02014b50, 0); c.writeUInt16LE(0x0314, 4); c.writeUInt16LE(20, 6); c.writeUInt16LE(0x0800, 8);
    c.writeUInt16LE(time, 12); c.writeUInt16LE(date, 14);
    c.writeUInt32LE(crc, 16); c.writeUInt32LE(data.length, 20); c.writeUInt32LE(data.length, 24);
    c.writeUInt16LE(name.length, 28); c.writeUInt32LE(((e.mode || 0o100644) << 16) >>> 0, 38); c.writeUInt32LE(offset, 42);
    central.push(c, name);
    offset += 30 + name.length + data.length;
  }
  const size = central.reduce((n, p) => n + p.length, 0);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(entries.length, 8); end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(size, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...parts, ...central, end]);
}

const entry = (rel, name) => {
  const data = readFileSync(join(ROOT, rel));
  const exec = (statSync(join(ROOT, rel)).mode & 0o111) !== 0 || (/\.(sh|py|mjs)$/.test(rel) && data.subarray(0, 2).toString() === "#!");
  return { name, data, mode: exec ? 0o100755 : 0o100644 };
};

// ---- everything for the bucket, and the manifest that lists every version ever published

// Versions such as v1.2611, V1.444, v2.0001 or 0.1.0 compare part by part as numbers: v2.0001 > v1.9999 > v1.444 > v1.123.
export function compareVersions(a, b) {
  const pa = String(a).match(/\d+/g)?.map(Number) || [], pb = String(b).match(/\d+/g)?.map(Number) || [];
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
  return String(a).localeCompare(String(b));
}
export const majorOf = (v) => Number(String(v).match(/\d+/)?.[0] || 0);

const sha1 = (data) => createHash("sha1").update(data).digest("hex");
const meta = (f) => ({ name: f.name, size: f.data.length, sha1: f.sha1, type: f.type });

// The files for what is on this machine now. Names carry versions, so a new version never replaces an old one.
export function buildArtifacts() {
  const catalogText = readFileSync(join(ROOT, "heart-templates/catalog.json"));
  const catalog = JSON.parse(catalogText);
  const release = catalog.release;
  const cargo = readFileSync(join(ROOT, "heart-core-rs/Cargo.toml"), "utf8");
  const coreVersion = (cargo.match(/^version\s*=\s*"([^"]+)"/m) || [, "0"])[1];
  const file = (name, data, type) => ({ name, data, type, sha1: sha1(data) });

  const templates = catalog.templates.map((t) => {
    const dir = `heart-templates/templates/${t.name}`;
    const sources = walk(dir);
    if (!sources.length) throw new Error(`no files for template ${t.name}`);
    for (const f of t.files) if (!sources.includes(`${dir}/${f}`)) throw new Error(`template ${t.name}: catalog lists ${f}, which is missing`);
    const top = `heart-${t.name}/`;
    return { info: t, file: file(`downloads/heart-${t.name}-${release}.zip`, zip([...sources.map((s) => entry(s, top + s.slice(dir.length + 1))),
      entry("heart-templates/LICENSE", `${top}LICENSE`), entry("heart-templates/NOTICE", `${top}NOTICE`)]), "application/zip") };
  });
  const allTop = `heart-templates-${release}/`;
  const all = file(`downloads/heart-templates-${release}.zip`,
    zip(walk("heart-templates").filter((f) => !f.startsWith("heart-templates/tools/")).map((f) => entry(f, allTop + f.slice("heart-templates/".length)))), "application/zip");
  const coreTop = `heart-core-rs-${coreVersion}/`;
  const core = file(`downloads/heart-core-rs-${coreVersion}.zip`, zip(walk("heart-core-rs").map((f) => entry(f, coreTop + f.slice("heart-core-rs/".length)))), "application/zip");
  const cat = file(`downloads/catalog-${release}.json`, catalogText, "application/json");
  const paperPath = join(ROOT, "paper/main-paper/HEART-Embedded-Systems-Paper.pdf");
  const paperData = existsSync(paperPath) ? readFileSync(paperPath) : null;
  // Red-team episode archives: one per finished round, named by its rule set. Not in forGithub (too large for a repository).
  const rtDir = join(ROOT, "redteam/results");
  const redteam = (existsSync(rtDir) ? readdirSync(rtDir) : []).sort()
    .map((n) => n.match(/^redteam-episodes-(.+)\.tar\.gz$/)).filter(Boolean).map(([n, rules]) => {
      const shaFile = join(rtDir, `${n}.sha256`);
      const sha256 = existsSync(shaFile) ? readFileSync(shaFile, "utf8").trim().split(/\s+/)[0] : null;
      if (!/^[0-9a-f]{64}$/.test(sha256 || "")) throw new Error(`redteam/results/${n}: no ${n}.sha256 beside it`);
      return { rules, sha256, file: file(`downloads/${n}`, readFileSync(join(rtDir, n)), "application/gzip") };
    });
  return { release, coreVersion, templates, all, core, catalog: cat, redteam,
    paper: paperData ? { data: paperData, sha1: sha1(paperData), type: "application/pdf" } : null };
}

// Adds what was built to the manifest of everything published before. Returns the new manifest, the files to
// upload, and conflicts: a file whose version is already published with different contents. A published
// version is never changed, unless `replace` is set (then B2 still keeps the earlier bytes as an older file version).
// `only` (a Set of "templates", "core", "paper", "redteam") limits the publish to those kinds; the others stay as they were.
export function mergeManifest(old, built, { replace = false, now = new Date(), only = null } = {}) {
  const want = (kind) => !only || only.has(kind);
  const m = old ? structuredClone(old) : { format: "heartaispec-b2/1", releases: [], core: [], papers: [], redteam: [] };
  m.redteam ||= [];
  const published = new Map();
  for (const r of m.releases) for (const f of [r.allTemplates, r.catalog, ...r.templates.map((t) => t.download)]) published.set(f.name, f.sha1);
  for (const c of m.core) published.set(c.download.name, c.download.sha1);
  for (const r of m.redteam) published.set(r.download.name, r.download.sha1);
  const uploads = [], conflicts = [];
  const take = (f) => {
    const had = published.get(f.name);
    if (had === f.sha1) return false;
    if (had && !replace) { conflicts.push(f.name); return false; }
    uploads.push(f);
    return true;
  };
  const stamp = now.toISOString();

  const releaseFiles = [built.all, built.catalog, ...built.templates.map((t) => t.file)];
  if (want("templates") && releaseFiles.map(take).some(Boolean)) {
    const entry = { release: built.release, published: stamp, allTemplates: meta(built.all), catalog: meta(built.catalog),
      templates: built.templates.map((t) => ({ ...t.info, download: meta(t.file) })) };
    m.releases = [entry, ...m.releases.filter((r) => r.release !== built.release)];
  }
  if (want("core") && take(built.core)) {
    m.core = [{ version: built.coreVersion, published: stamp, download: meta(built.core) }, ...m.core.filter((c) => c.version !== built.coreVersion)];
  }
  if (want("paper") && built.paper && m.papers[0]?.file.sha1 !== built.paper.sha1 && !m.papers.some((p) => p.file.sha1 === built.paper.sha1)) {
    const day = stamp.slice(0, 10);
    let version = day;
    for (let n = 2; m.papers.some((p) => p.version === version); n++) version = `${day}.${n}`;
    const f = { ...built.paper, name: `paper/HEART-Embedded-Systems-Paper-${version}.pdf` };
    uploads.push(f);
    m.papers = [{ version, published: stamp, file: meta(f) }, ...m.papers];
  }
  if (want("redteam")) for (const r of built.redteam || []) {
    if (take(r.file)) m.redteam = [{ rules: r.rules, published: stamp, sha256: r.sha256, download: meta(r.file) }, ...m.redteam.filter((x) => x.rules !== r.rules)];
  }
  m.releases.sort((a, b) => compareVersions(b.release, a.release));
  m.redteam.sort((a, b) => b.published.localeCompare(a.published));
  m.core.sort((a, b) => compareVersions(b.version, a.version));
  m.papers.sort((a, b) => b.published.localeCompare(a.published));
  m.updated = stamp;
  m.latest = { release: m.releases[0]?.release || null, core: m.core[0]?.version || null, paper: m.papers[0]?.version || null, redteam: m.redteam[0]?.rules || null };
  const data = Buffer.from(JSON.stringify(m, null, 1));
  return { manifest: m, uploads, conflicts, manifestFile: { name: "manifest.json", data, type: "application/json", sha1: sha1(data) } };
}
