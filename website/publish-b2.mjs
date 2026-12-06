// Uploads the program downloads, the catalog, the paper and manifest.json to the B2 bucket.
// SPDX-License-Identifier: Apache-2.0
//
//   set -a; . ~/.config/heart/b2_etc.env; set +a      # B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME, B2_BUCKET_ID
//   node website/publish-b2.mjs                    # upload what changed
//   node website/publish-b2.mjs --check            # only say what would change
//   node website/publish-b2.mjs --only=paper       # publish only some kinds: templates, core, paper, redteam (comma-separated)
//
// B2 is the source of truth for these files: the site serves them from the bucket. Every file name carries
// its version, and a published version is never changed: if its files differ, this stops and asks for a new
// version number. Older versions stay listed in manifest.json and downloadable. manifest.json is uploaded
// last, so the site never points at a file that is not there yet. Nothing is ever deleted.
import { buildArtifacts, mergeManifest } from "./artifacts.mjs";

const { B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME, B2_BUCKET_ID } = process.env;
if (!B2_KEY_ID || !B2_APP_KEY || !B2_BUCKET_NAME || !B2_BUCKET_ID) {
  console.error("Set B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME and B2_BUCKET_ID (for example from ~/.config/heart/b2_etc.env).");
  process.exit(1);
}
const check = process.argv.includes("--check");
const replace = process.argv.includes("--replace");
const onlyArg = process.argv.find((a) => a.startsWith("--only="));
const only = onlyArg ? new Set(onlyArg.slice(7).split(",").filter(Boolean)) : null;
if (only && ![...only].every((k) => ["templates", "core", "paper", "redteam"].includes(k))) {
  console.error("--only takes templates, core, paper and/or redteam, comma-separated.");
  process.exit(1);
}

async function b2(url, opts) {
  const r = await fetch(url, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`${url.split("/").pop()}: ${r.status} ${j.code || ""} ${j.message || ""}`);
  return j;
}

const auth = await b2("https://api.backblazeb2.com/b2api/v2/b2_authorize_account",
  { headers: { Authorization: `Basic ${Buffer.from(`${B2_KEY_ID}:${B2_APP_KEY}`).toString("base64")}` } });
const call = (op, body) => b2(`${auth.apiUrl}/b2api/v2/${op}`, { method: "POST", headers: { Authorization: auth.authorizationToken }, body: JSON.stringify(body) });

const existing = new Map();
for (let start = null; ;) {
  const r = await call("b2_list_file_names", { bucketId: B2_BUCKET_ID, maxFileCount: 1000, ...(start ? { startFileName: start } : {}) });
  for (const f of r.files) existing.set(f.fileName, f.contentSha1);
  if (!(start = r.nextFileName)) break;
}

// The manifest of everything published so far (none yet on the first run).
let old = null;
if (existing.has("manifest.json")) {
  const r = await fetch(`${auth.downloadUrl}/file/${B2_BUCKET_NAME}/manifest.json`, { headers: { Authorization: auth.authorizationToken } });
  if (!r.ok) throw new Error(`could not read manifest.json: ${r.status}`);
  old = await r.json();
}
const { manifest, uploads, conflicts, manifestFile } = mergeManifest(old, buildArtifacts(), { replace, only });
if (conflicts.length) {
  console.error(`These versions are already published with different contents:\n  ${conflicts.join("\n  ")}\n` +
    "Raise the version (heart-templates/catalog.json \"release\", or heart-core-rs/Cargo.toml \"version\") and publish again,\n" +
    "or, only for a version nobody has downloaded yet, run with --replace.");
  process.exit(2);
}

let upload = null;
async function put(f) {
  for (let attempt = 0; attempt < 3; attempt++) {
    upload ||= await call("b2_get_upload_url", { bucketId: B2_BUCKET_ID });
    const r = await fetch(upload.uploadUrl, { method: "POST", body: f.data, headers: {
      Authorization: upload.authorizationToken, "X-Bz-File-Name": encodeURIComponent(f.name), "Content-Type": f.type,
      "Content-Length": String(f.data.length), "X-Bz-Content-Sha1": f.sha1 } });
    if (r.ok) return;
    upload = null;                                   // B2 asks clients to get a new upload URL after a failure
    if (attempt === 2) throw new Error(`upload ${f.name}: ${r.status} ${await r.text()}`);
  }
}

const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.ceil(n / 1024)} KB`);
for (const f of uploads) {
  // Already in the bucket with these bytes (uploaded by hand before the manifest listed it): list it, do not send it again.
  if (existing.get(f.name) === f.sha1) { console.log(`  in bucket ${f.name} (${size(f.data.length)})`); continue; }
  console.log(`  ${check ? "would put" : "upload   "} ${f.name} (${size(f.data.length)})`);
  if (!check) await put(f);
}
if (uploads.length) {
  console.log(`  ${check ? "would put" : "upload   "} manifest.json`);
  if (!check) await put(manifestFile);
}
const v = (list, key) => list.map((x) => x[key]).join(", ") || "none";
console.log(`\n${B2_BUCKET_NAME}: ${uploads.length ? `${uploads.length} new file${uploads.length === 1 ? "" : "s"}${check ? " would be" : ""} published` : "nothing new"}.\n` +
  `  template releases: ${v(manifest.releases, "release")}\n  HEART Core: ${v(manifest.core, "version")}\n  paper: ${v(manifest.papers, "version")}\n  red-team episodes: ${v(manifest.redteam, "rules")}`);
