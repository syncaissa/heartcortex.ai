// Uploads the site's big files (FrontEnd/site-b2.json, written by website/build.mjs) to the B2 bucket.
// SPDX-License-Identifier: Apache-2.0
//
//   set -a; . ~/.config/heart/b2_etc.env; set +a      # B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME, B2_BUCKET_ID
//   node website/publish-site-b2.mjs                  # upload what B2 does not have yet
//   node website/publish-site-b2.mjs --check          # only say what would be uploaded
//
// Each file is stored as site/<sha1>/<name>: a new version is a new name, and a stored file is never changed or
// deleted, so a Worker deployed earlier keeps working and a rollback finds its files. website/deploy.py runs this
// before it uploads the Worker, so the site never points at a file that is not in B2. It does not touch manifest.json.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const { B2_KEY_ID, B2_APP_KEY, B2_BUCKET_ID } = process.env;
if (!B2_KEY_ID || !B2_APP_KEY || !B2_BUCKET_ID) {
  console.error("Set B2_KEY_ID, B2_APP_KEY and B2_BUCKET_ID (for example from ~/.config/heart/b2_etc.env).");
  process.exit(1);
}
const check = process.argv.includes("--check");
const list = JSON.parse(readFileSync(join(ROOT, "FrontEnd", "site-b2.json"), "utf8"));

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
for (let start = "site/"; ;) {
  const r = await call("b2_list_file_names", { bucketId: B2_BUCKET_ID, prefix: "site/", maxFileCount: 1000, startFileName: start });
  for (const f of r.files) existing.set(f.fileName, f.contentSha1);
  if (!(start = r.nextFileName)) break;
}

let upload = null;
async function put(name, data, type, sha1) {
  for (let attempt = 0; attempt < 3; attempt++) {
    upload ||= await call("b2_get_upload_url", { bucketId: B2_BUCKET_ID });
    const r = await fetch(upload.uploadUrl, { method: "POST", body: data, headers: {
      Authorization: upload.authorizationToken, "X-Bz-File-Name": encodeURIComponent(name), "Content-Type": type,
      "Content-Length": String(data.length), "X-Bz-Content-Sha1": sha1 } });
    if (r.ok) return;
    upload = null;                                   // B2 asks clients to get a new upload URL after a failure
    if (attempt === 2) throw new Error(`upload ${name}: ${r.status} ${await r.text()}`);
  }
}

let sent = 0;
for (const f of list) {
  const data = readFileSync(join(ROOT, f.src));
  const sha1 = createHash("sha1").update(data).digest("hex");
  if (sha1 !== f.sha1) throw new Error(`${f.src} changed since the build: run node website/build.mjs again`);
  if (existing.get(f.name) === sha1) continue;
  console.log(`  ${check ? "would put" : "upload   "} ${f.name} (${Math.ceil(data.length / 1024)} KB)`);
  if (!check) await put(f.name, data, f.type, sha1);
  sent++;
}
console.log(`site files in B2: ${list.length}, ${sent ? `${sent}${check ? " would be" : ""} uploaded now` : "all already there"}.`);
