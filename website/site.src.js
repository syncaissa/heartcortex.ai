// ------------------------------------------------------------------ the heartcortex.ai site
// Inserted into the HEART Hub Worker by website/build.mjs, to make FrontEnd/worker.js.
// SPDX-License-Identifier: Apache-2.0
//
// The pages are inside this one file: the standard (rendered from its Markdown), the JSON schemas at their
// $id URLs and the problem-type pages. The programs (templates, the Rust HEART Core) and the paper live in
// the B2 bucket, which is their source of truth: every version ever published, listed in its manifest.json.

const SITE = /*SITE_CONTENT*/ null;

// ---- the versions of the standard, side by side: /spec/1.1/ (current) and /spec/1.0/ (published, unchanged).
// /spec, /start and the old /spec/<file> addresses lead to the current version; a file only 1.0 has leads to 1.0.
const SPECV = SITE?.spec || { current: "1.1", versions: ["1.1", "1.0"] };
const CUR = SPECV.current;
// How each version is named on the pages (owner, 9 Dec 2026: the release is "HEART-CORTEX 1.1 Candidate").
const VL = (v) => SPECV.labels?.[v] || v;
const OLDER = SPECV.versions.filter((v) => v !== CUR);
const CHANGES = `/spec/${CUR}/HEART-Start-Here.md#changes-from-10-informative`;
const specVersionOf = (path) => (path.match(/^spec\/(\d+\.\d+)\//) || [])[1] || null;
// The documents of one version's index: its own standard, and (for the current one) the guides and the Core.
const docsOf = (v) => SITE.docs.filter((d) => d.version === v || (!d.version && v === CUR));
// A line naming the current version, its changes and the earlier one.
const versionNote = () => `<p class="vernote"><strong>Current: HEART-CORTEX ${VL(CUR)}.</strong> <a href="${CHANGES}">Changes from 1.0</a> ·
${OLDER.map((v) => `<a href="/spec/${v}">HEART-CORTEX ${VL(v)}</a>, as published`).join(" · ")}</p>`;

const TYPES = { md: "text/markdown; charset=utf-8", json: "application/json", yaml: "text/yaml; charset=utf-8", yml: "text/yaml; charset=utf-8",
  h: "text/plain; charset=utf-8", c: "text/plain; charset=utf-8", txt: "text/plain; charset=utf-8", py: "text/plain; charset=utf-8" };
const typeOf = (path) => TYPES[path.split(".").pop()] || "text/plain; charset=utf-8";

function staticResponse(body, type, extra = {}) {
  return new Response(body, { status: 200, headers: { "Content-Type": type, "Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff", ...extra } });
}

// ---- a small Markdown renderer, enough for the standard's own documents (all text is escaped first)

function mdInline(s) {
  const codes = [];
  let t = s.replace(/`([^`]+)`/g, (_, c) => { codes.push(`<code>${esc(c)}</code>`); return `\u0000${codes.length - 1}\u0000`; });
  t = esc(t);
  t = t.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, src) => {
    const safe = /^(https:|\/|[A-Za-z0-9_.-])/i.test(src) && !/^(javascript|data|vbscript):/i.test(src) && !/["<>]/.test(src) ? src : "";
    return safe ? `<img src="${safe}" alt="${alt}" loading="lazy">` : esc(alt);
  });
  t = t.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
    const safe = /^(https?:|mailto:|#|\/|\.{0,2}\/?[A-Za-z0-9_.-])/i.test(href) && !/^(javascript|data|vbscript):/i.test(href) ? href : "#";
    return `<a href="${safe}">${label}</a>`;
  });
  t = t.replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:])/g, '$1<a href="$2">$2</a>');
  t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?![*\w])/g, "$1<em>$2</em>");
  return t.replace(/\u0000(\d+)\u0000/g, (_, n) => codes[Number(n)]);
}

const slug = (t) => t.toLowerCase().replace(/`/g, "").replace(/[^a-z0-9\s-]/g, "").trim().replace(/\s+/g, "-");
const LIST_RE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const startsBlock = (l, next) => /^```/.test(l) || /^#{1,6}\s/.test(l) || /^>\s?/.test(l) || LIST_RE.test(l) ||
  /^\s*(---|\*\*\*|___)\s*$/.test(l) || (/^\s*\|/.test(l) && /^\s*\|?\s*:?-{3,}/.test(next || ""));

function mdList(lines, i) {
  const first = lines[i].match(LIST_RE), indent = first[1].length, ordered = /\d/.test(first[2]);
  const items = [];
  while (i < lines.length) {
    const l = lines[i], m = l.match(LIST_RE);
    if (m && m[1].length === indent) { items.push([m[3]]); i++; continue; }
    if (m && m[1].length > indent && items.length) { const r = mdList(lines, i); items.at(-1).push({ html: r.html }); i = r.i; continue; }
    if (!l.trim()) {
      const n = lines[i + 1] || "", nm = n.match(LIST_RE);
      if (nm && nm[1].length >= indent) { i++; continue; }
      break;
    }
    if (!m && /^\s+\S/.test(l) && items.length) { items.at(-1).push(l.trim()); i++; continue; }
    break;
  }
  const li = items.map((parts) => {
    const textParts = parts.filter((x) => typeof x === "string"), nested = parts.filter((x) => typeof x !== "string").map((x) => x.html);
    const text = textParts.join(" "), task = text.match(/^\[( |x)\]\s+/i);   // "- [ ] a step": a box to tick, on paper
    const box = task ? `<input type="checkbox" disabled${task[1] === " " ? "" : " checked"} aria-hidden="true"> ` : "";
    return `<li${task ? ' class="task"' : ""}>${box}${mdInline(task ? text.slice(task[0].length) : text)}${nested.join("")}</li>`;
  }).join("");
  const start = ordered && parseInt(first[2], 10) !== 1 ? ` start="${parseInt(first[2], 10)}"` : "";
  return { html: ordered ? `<ol${start}>${li}</ol>` : `<ul>${li}</ul>`, i };
}

function markdown(md) {
  if (globalThis.__heartMarkdownLog) globalThis.__heartMarkdownLog.push(md.length);   // tests: what is rendered per request
  const lines = md.replace(/\r/g, "").split("\n");
  const out = [];
  let i = 0, m;
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) {
      const buf = [];
      for (i++; i < lines.length && !/^```/.test(lines[i]); i++) buf.push(lines[i]);
      i++;
      out.push(`<pre><code>${esc(buf.join("\n"))}</code></pre>`);
    } else if ((m = l.match(/^(#{1,6})\s+(.*?)\s*#*$/))) {
      const n = m[1].length;
      out.push(`<h${n} id="${slug(m[2])}">${mdInline(m[2])}</h${n}>`);
      i++;
    } else if (/^\s*(---|\*\*\*|___)\s*$/.test(l)) {
      out.push("<hr>");
      i++;
    } else if (/^\s*\|/.test(l) && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1] || "")) {
      const row = (r) => r.trim().replace(/^\|/, "").replace(/\|\s*$/, "").split(/(?<!\\)\|/).map((c) => mdInline(c.trim().replace(/\\\|/g, "|")));
      const head = row(l), body = [];
      for (i += 2; i < lines.length && /^\s*\|/.test(lines[i]); i++) body.push(row(lines[i]));
      out.push(`<div class="scroll"><table><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${
        body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
    } else if (/^>\s?/.test(l)) {
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ""));
      out.push(`<blockquote>${markdown(buf.join("\n"))}</blockquote>`);
    } else if (LIST_RE.test(l)) {
      const r = mdList(lines, i);
      out.push(r.html);
      i = r.i;
    } else if (!l.trim()) {
      i++;
    } else {
      const buf = [l.trim()];
      for (i++; i < lines.length && lines[i].trim() && !startsBlock(lines[i], lines[i + 1]); i++) buf.push(lines[i].trim());
      out.push(`<p>${mdInline(buf.join(" "))}</p>`);
    }
  }
  return out.join("\n");
}

const docTitle = (md, fallback) => (md.match(/^#\s+(.+)$/m) || [, fallback])[1].replace(/[`*]/g, "");

// ---- versions: v1.2611, V1.444, v2.0001, 0.1.0 compare part by part as numbers (as in website/artifacts.mjs)

function compareVersions(a, b) {
  const pa = String(a).match(/\d+/g)?.map(Number) || [], pb = String(b).match(/\d+/g)?.map(Number) || [];
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
  return String(a).localeCompare(String(b));
}
const majorOf = (v) => Number(String(v).match(/\d+/)?.[0] || 0);

// ---- B2: the source of truth for every download and the paper. website/publish-b2.mjs puts them there,
// with manifest.json listing every version ever published. Uses B2_KEY_ID, B2_APP_KEY and B2_BUCKET_NAME.

let b2Session = null;
const manifestCache = new Map();                         // per bucket

async function b2Fetch(env, name) {
  if (!env.B2_KEY_ID || !env.B2_APP_KEY || !env.B2_BUCKET_NAME) throw new Error("B2 is not set up: B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME");
  for (let attempt = 0; attempt < 2; attempt++) {
    if (!b2Session || b2Session.until < Date.now()) {
      const r = await fetch("https://api.backblazeb2.com/b2api/v2/b2_authorize_account", { headers: { Authorization: `Basic ${btoa(`${env.B2_KEY_ID}:${env.B2_APP_KEY}`)}` } });
      if (!r.ok) throw new Error(`B2 authorize: ${r.status}`);
      const j = await r.json();
      b2Session = { url: j.downloadUrl, token: j.authorizationToken, until: Date.now() + 12 * 3600e3 };
    }
    const r = await fetch(`${b2Session.url}/file/${encodeURIComponent(env.B2_BUCKET_NAME)}/${name.split("/").map(encodeURIComponent).join("/")}`,
      { headers: { Authorization: b2Session.token } });
    if (r.status === 401) { b2Session = null; continue; }          // the token expired: sign in again once
    return r;
  }
  throw new Error("B2 refused the sign-in");
}

// The manifest, cached for a minute. { m, files: Map(name -> {name, size, sha1, type}) }
async function published(env) {
  const hit = manifestCache.get(env.B2_BUCKET_NAME);
  if (hit && hit.until > Date.now()) return hit;
  const r = await b2Fetch(env, "manifest.json");
  if (!r.ok) throw new Error(`B2 manifest.json: ${r.status}`);
  const m = await r.json();
  m.releases.sort((a, b) => compareVersions(b.release, a.release));
  m.core.sort((a, b) => compareVersions(b.version, a.version));
  const files = new Map();
  for (const rel of m.releases) for (const f of [rel.allTemplates, rel.catalog, ...rel.templates.map((t) => t.download)]) files.set(f.name, f);
  for (const c of m.core) files.set(c.download.name, c.download);
  for (const p of m.papers) files.set(p.file.name, p.file);
  for (const r of m.redteam || []) files.set(r.download.name, r.download);
  const entry = { m, files, until: Date.now() + 60e3 };
  manifestCache.set(env.B2_BUCKET_NAME, entry);
  return entry;
}

async function publishedOrNull(env) {
  try { return await published(env); } catch (e) { console.error(e); return null; }
}

// Streams a file from B2. Each version of a file never changes, so Cloudflare may keep it for a day.
async function serveB2(env, f, filename, disposition = "attachment", extra = {}) {
  const cache = typeof caches !== "undefined" ? caches.default : null;
  const key = new Request(`${env.SITE_URL}/__b2/${f.name}?sha1=${f.sha1}`);
  let r = cache ? await cache.match(key) : null;
  if (!r) {
    const src = await b2Fetch(env, f.name);
    if (!src.ok) {
      console.error(`B2 ${f.name}: ${src.status}`);
      return problem(500, "internal-error", "The file store did not answer. Try again in a minute.");
    }
    r = new Response(src.body, { headers: { "Content-Type": f.type, "Cache-Control": "public, max-age=86400", ETag: `"${f.sha1}"` } });
    if (cache) await cache.put(key, r.clone());
  }
  const out = new Response(r.body, r);
  out.headers.set("Content-Disposition", `${disposition}; filename="${filename}"`);
  out.headers.set("X-Content-Type-Options", "nosniff");
  for (const [k, v] of Object.entries(extra)) out.headers.set(k, v);
  return out;
}

const fileName = (f) => f.name.split("/").pop();
const kb = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.ceil(n / 1024)} KB`);
const day = (iso) => String(iso || "").slice(0, 10);

// ---- pages

const DOC_CSS = `<style>
.hero{position:relative;margin:-2.2rem -1.25rem 2rem;padding:3.2rem 1.25rem 3rem;border-bottom:1px solid var(--border);
display:grid;grid-template-columns:minmax(0,1fr) 30%;gap:2.5rem;align-items:center;
background:radial-gradient(60rem 22rem at 50% -6rem,color-mix(in srgb,var(--brand) 16%,transparent),transparent 70%),
radial-gradient(40rem 18rem at 85% 10%,color-mix(in srgb,var(--brand2) 14%,transparent),transparent 70%)}
.pill{display:inline-block;font-size:.8rem;font-weight:600;padding:.25rem .8rem;border-radius:2rem;border:1px solid var(--border);background:var(--bg);color:var(--muted)}
.hero h1{font-size:clamp(2.1rem,5vw,3.4rem);line-height:1.1;margin:1rem 0 .9rem;max-width:44rem;letter-spacing:-.03em;font-weight:750}
.beat{position:relative;width:100%;aspect-ratio:1;filter:drop-shadow(0 18px 40px rgba(225,29,72,.28))}
.beat img{position:absolute;inset:0;width:100%;height:100%;display:block}
.beat .heart{transform-origin:69.4% 51.2%;animation:lubdub 1.1s ease-in-out infinite;will-change:transform,filter}
.beat .traces{opacity:0;animation:blood 1.1s ease-in-out infinite}
@keyframes lubdub{0%{transform:scale(1);filter:drop-shadow(0 0 0 rgba(255,40,40,0))}
10%{transform:scale(1.06);filter:drop-shadow(0 0 1.6vw rgba(255,40,40,.85))}20%{transform:scale(1);filter:drop-shadow(0 0 .4vw rgba(255,40,40,.3))}
32%{transform:scale(1.035);filter:drop-shadow(0 0 1.1vw rgba(255,40,40,.6))}46%,100%{transform:scale(1);filter:drop-shadow(0 0 0 rgba(255,40,40,0))}}
@keyframes blood{0%{opacity:0}10%{opacity:.75}22%{opacity:.12}32%{opacity:.5}48%,100%{opacity:0}}
@media (prefers-reduced-motion:reduce){.beat .heart,.beat .traces{animation:none}}
@media (max-width:760px){.hero{grid-template-columns:1fr;text-align:center}.hero .cta,.hero .stats{justify-content:center}.hero .lead{margin-left:auto;margin-right:auto}
.hero-side{max-width:60%;margin:0 auto;order:2}}
.grad{background:linear-gradient(135deg,var(--brand),var(--brand2));-webkit-background-clip:text;background-clip:text;color:transparent}
.why{border:1px solid color-mix(in srgb,var(--brand) 40%,var(--border));border-left:5px solid var(--brand);border-radius:.8rem;background:color-mix(in srgb,var(--brand) 5%,var(--bg));padding:1.1rem 1.4rem;margin:0 0 2rem;font-size:1.06rem;line-height:1.65}
.why p{margin:.4rem 0}
.lead{font-size:1.15rem;color:var(--muted);max-width:42rem;margin:0 0 1.6rem}
.cta{display:flex;gap:.7rem;flex-wrap:wrap} .btn.big{padding:.65rem 1.4rem;font-size:1rem}
.quote{margin:1.6rem 0 0;font-weight:600;color:var(--fg);font-size:1.02rem}
.stats{display:flex;gap:2.5rem;flex-wrap:wrap;margin-top:2rem}
.stats div{text-align:center} .stats b{display:block;font-size:1.7rem;line-height:1.1} .stats span{color:var(--muted);font-size:.85rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:1rem;margin:1.5rem 0}
.card{border:1px solid var(--border);border-radius:.8rem;padding:1.2rem 1.25rem;background:var(--bg);transition:border-color .15s,box-shadow .15s,transform .15s;display:block;color:var(--fg)}
a.card:hover{border-color:color-mix(in srgb,var(--brand) 55%,var(--border));box-shadow:var(--shadow);transform:translateY(-2px);text-decoration:none}
.card h3{margin:.6rem 0 .35rem;font-size:1.05rem} .card p{margin:0;color:var(--muted);font-size:.92rem}
.ico{width:2.3rem;height:2.3rem;border-radius:.6rem;display:grid;place-items:center;background:linear-gradient(135deg,color-mix(in srgb,var(--brand) 18%,transparent),color-mix(in srgb,var(--brand2) 18%,transparent));color:var(--brand)}
.split{display:grid;grid-template-columns:repeat(auto-fit,minmax(18rem,1fr));gap:1.2rem}
.panel{border:1px solid var(--border);border-radius:.8rem;overflow:hidden;margin:1rem 0 1.4rem;background:var(--bg)}
.panel>.head{background:var(--subtle);padding:.7rem 1rem;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:.6rem;flex-wrap:wrap}
.panel>.head h2,.panel>.head h3{margin:0;padding:0;border:0;font-size:1.05rem}
.row{display:flex;align-items:center;gap:.75rem;padding:.6rem 1rem;border-bottom:1px solid var(--border)} .row:last-child{border-bottom:0}
.row:hover{background:color-mix(in srgb,var(--subtle) 70%,transparent)} .row .grow{flex:1;min-width:0} .row .muted{color:var(--muted);font-size:.86rem}
.row svg{flex:none;color:var(--muted)}
.tag{display:inline-block;font-size:.76rem;font-weight:600;padding:.1rem .55rem;border-radius:2rem;border:1px solid var(--border);color:var(--muted);background:var(--bg)}
.tag.latest{border-color:color-mix(in srgb,var(--ok) 50%,transparent);color:var(--ok);background:var(--ok-bg)}
.tested{border-color:color-mix(in srgb,var(--ok) 50%,transparent);color:var(--ok);background:var(--ok-bg)}
.untested{border-color:color-mix(in srgb,var(--warn) 50%,transparent);color:var(--warn);background:var(--warn-bg)}
.dot{display:inline-block;width:.7rem;height:.7rem;border-radius:50%;margin-right:.45rem;vertical-align:-.05rem}
details.older{border:1px solid var(--border);border-radius:.65rem;margin:.6rem 0;background:var(--bg)}
details.older summary{cursor:pointer;font-weight:600;padding:.65rem 1rem;list-style-position:inside}
details.older[open] summary{border-bottom:1px solid var(--border);background:var(--subtle)} details.older>div{padding:.3rem 1rem .8rem}
.docgrid{display:grid;grid-template-columns:15.5rem minmax(0,1fr);gap:2.5rem;align-items:start}
.toc{position:sticky;top:4.6rem;max-height:calc(100vh - 6rem);overflow:auto;font-size:.87rem;border-right:1px solid var(--border);padding-right:1rem}
.toc b{display:block;font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:.2rem 0 .5rem}
.toc a{display:block;color:var(--muted);padding:.22rem .5rem;border-radius:.35rem;line-height:1.35} .toc a:hover{background:var(--subtle);color:var(--fg);text-decoration:none}
.toc a.l3{padding-left:1.3rem;font-size:.84rem}
@media (max-width:900px){.docgrid{grid-template-columns:1fr}.toc{display:none}}
.md{min-width:0;line-height:1.7} .md h1{font-size:2.1rem;border-bottom:1px solid var(--border);padding-bottom:.5rem}
.md h2{margin-top:2.6rem} .md img{max-width:100%}
.md pre{background:var(--subtle);border:1px solid var(--border);padding:.9rem 1rem;border-radius:.65rem;overflow-x:auto;font-size:.86rem;line-height:1.5}
.md pre code{background:none;padding:0;font-size:inherit}
.md blockquote{border-left:4px solid color-mix(in srgb,var(--brand) 60%,transparent);margin:1.2rem 0;padding:.4rem 1.1rem;color:var(--muted);background:var(--subtle);border-radius:0 .5rem .5rem 0}
.md blockquote p{margin:.4rem 0} .md hr{border:0;border-top:1px solid var(--border);margin:2rem 0}
.scroll{overflow-x:auto;margin:1rem 0} .scroll table{margin:0}
.trk{display:inline-block;font-size:.72rem;font-weight:650;padding:.05rem .5rem;border-radius:2rem;border:1px solid var(--border);white-space:nowrap;margin-left:.25rem}
.trk.t1{color:var(--ok);background:var(--ok-bg);border-color:color-mix(in srgb,var(--ok) 45%,transparent)}
.trk.t2{color:var(--link);background:color-mix(in srgb,var(--link) 10%,transparent);border-color:color-mix(in srgb,var(--link) 45%,transparent)}
.trk.t3{color:var(--brand);background:color-mix(in srgb,var(--brand) 10%,transparent);border-color:color-mix(in srgb,var(--brand) 45%,transparent)}
.tracks{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:1rem;margin:1rem 0 1.6rem}
.tracks .card{border-top:4px solid var(--border)} .tracks .card.t1{border-top-color:var(--ok)} .tracks .card.t2{border-top-color:var(--link)} .tracks .card.t3{border-top-color:var(--brand)}
.tracks .card h3{margin-top:.2rem} .tracks .card .meta{display:block;margin:.5rem 0 .6rem;font-size:.82rem;color:var(--muted)} .tracks .card .go{display:block;margin-top:.7rem;font-weight:600;font-size:.9rem}
.trackbar{border:1px solid var(--border);border-left:4px solid var(--brand);border-radius:.5rem;background:var(--subtle);padding:.6rem .9rem;margin:0 0 1.4rem;font-size:.92rem}
.verbar{border:1px solid var(--border);border-left:4px solid var(--link);border-radius:.5rem;background:var(--subtle);padding:.5rem .9rem;margin:0 0 1rem;font-size:.92rem}
.verbar.old{border-left-color:var(--warn,#b7791f)} .verbar b{margin-right:.3rem} .vernote{margin:.2rem 0 1rem}
.trackbar b{margin-right:.3rem} .row .trackline{display:block;color:var(--muted);font-size:.84rem;margin-top:.15rem}
.md li.task{list-style:none;margin-left:-1.3rem} .md li.task input{margin-right:.4rem;vertical-align:-.1rem}
.md h1 a.anchor,.md h2 a.anchor,.md h3 a.anchor{opacity:0;margin-left:.4rem;font-weight:400} .md :is(h1,h2,h3):hover a.anchor{opacity:.6}
</style>`;

const ICON = {
  book: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5V21h16"/></svg>`,
  box: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 16V8l-9-5-9 5v8l9 5z"/><path d="M3.3 7 12 12l8.7-5M12 22V12"/></svg>`,
  pulse: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 12h-4l-3 8L9 4l-3 8H2"/></svg>`,
  doc: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/></svg>`,
  zip: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8v13H3V8M1 3h22v5H1zM10 12h4"/></svg>`,
  folder: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`,
  code: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/></svg>`,
  down: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>`,
};

// A steady colour for each language, like a code host's language dots.
const dotColour = (name) => { let h = 0; for (const c of String(name)) h = (h * 31 + c.charCodeAt(0)) % 360; return `hsl(${h} 62% 52%)`; };

// ---- the three reading tracks (spec/HEART-Start-Here.md). Each document's tracks come from website/tracks.mjs.

const TRACKS = [
  { n: 1, who: "Products that watch themselves and tell a person.", eg: "A dog collar that reports its own faults, a birdhouse camera, a soil sensor, a PLC you only watch.",
    claim: "HEART Basic · A1", time: "about 1 hour 45 minutes" },
  { n: 2, who: "Products people log in to, change, update, approve and connect.", eg: "A thermostat with an owner's app, a collar with lost mode, signed updates, a Gateway, MQTT sensors.",
    claim: "HEART Connected · A1 or A2", time: "1 hour 30 minutes to 2 hours more" },
  { n: 3, who: "Products that act on their own, use an AI brain, run fleets, or move.", eg: "Self-healing Playbooks, an AI that proposes fixes, fleet rollouts, robots, heavy machines, spacecraft.",
    claim: "HEART Full · A3 to A5", time: "1 hour 20 minutes to 4 hours more, in three stops" },
];
const trackHref = (n, v = CUR) => `/spec/${v}/HEART-Track-${n}.md`;
const trackName = (n) => SITE.trackNames?.[n] || String(n);
const trackTag = (n) => `<span class="trk t${n}" title="${esc(trackName(n))}">${esc(trackName(n))}</span>`;
const trackTags = (d) => (d.tracks || []).map(trackTag).join("");

function trackCards(v = CUR) {
  return `<div class="tracks">${TRACKS.map((t) => `<a class="card t${t.n}" href="${trackHref(t.n, v)}">${trackTag(t.n)}<h3>${esc(trackName(t.n))}</h3>
<p>${esc(t.who)}</p><span class="meta">${esc(t.eg)}</span><p><strong>${esc(t.claim)}</strong> · ${esc(t.time)}</p><span class="go">Read Track ${t.n} →</span></a>`).join("")}</div>`;
}

async function homePage(env, user) {
  const docs = SITE.docs.filter((d) => d.group === "Standard" && d.version === CUR).slice(0, 6);
  const pub = await publishedOrNull(env);
  const latest = pub?.m.releases[0];
  const showPaper = SITE.showPaper && pub?.m.papers.length;
  return page(200, "HEART-CORTEX: an open standard for embedded AI", `${DOC_CSS}
<section class="hero"><div class="hero-text"><span class="pill">Open standard · HEART-CORTEX ${VL(CUR)} · Apache-2.0${latest ? ` · templates ${esc(latest.release)}` : ""}</span>
<h1><span class="grad">HEART-CORTEX</span><br>Every system deserves a heart</h1>
<p class="lead"><strong>HEART:</strong> Holistic Evolving AI for Reconnaissance &amp; Tending.<br><strong>CORTEX:</strong> Control and Oversight of Reasoning, Trust and EXecution.<br>
<strong>HEART is the device's gatekeeper: it knows how the device is, and no AI changes anything without passing it.</strong><br>
HEART keeps a product healthy; CORTEX keeps people in control of its AI. A small, standard part that lives inside every app, product and device,
is always aware of what is happening in it, and cares for it.</p>
<div class="cta"><a class="btn primary big" href="/start">${ICON.book} Start here</a><a class="btn big" href="/spec">Read the standard</a><a class="btn big" href="/docs">Documentation</a><a class="btn big" href="/heart-api/docs/Manual.md">Connect AI (HEART API)</a><a class="btn big" href="/downloads">${ICON.down} Download a template</a></div>
${versionNote()}
<p class="quote">The brain can live anywhere. The heart lives in every system.</p>
<div class="stats"><div><b>${latest ? latest.templates.length : "17"}</b><span>templates</span></div><div><b>${docsOf(CUR).length}</b><span>documents</span></div>
<div><b>${SITE.schemas.filter((x) => x.startsWith(`${CUR}/`)).length}</b><span>JSON schemas ${CUR}</span></div><div><b>${SITE.problems.length}</b><span>problem types</span></div></div></div>
<div class="hero-side"><div class="beat" role="img" aria-label="The HEART-CORTEX logo, its heart beating">
<img src="/logo/beat-base.webp" width="800" height="800" alt=""><img class="traces" src="/logo/beat-traces.webp" width="800" height="800" alt="">
<img class="heart" src="/logo/beat-heart.webp" width="800" height="800" alt=""></div></div></section>
<section class="why" aria-label="Why HEART-CORTEX"><p><strong>Are you building a product with AI inside it?</strong> A thermostat that learns, a camera that sees, a robot that decides.
Then ask: when it goes wrong, who will understand it? What will it tell its owner? Who allowed the AI to act, and can anyone stop it? Today every product answers differently, or not at all.</p>
<p><strong>HEART-CORTEX is the missing standard.</strong> A small HEART inside every product notices its own faults, explains them in words anyone can read, and works with no network.
AI may advise and propose, but people decide, and one switch can take the AI away. One open standard, for every product.</p></section>
<p>A HEART needs no large model. Most of what it must understand is already written down in its system's API, so a small runtime can
understand and serve requests with rules and lookup alone. A local or cloud model is an optional addition, and every product benefits when a better one is released.</p>
<h2 id="start">Start here: pick your track</h2>
<p>A dog collar does not need the same reading as an industrial robot. Pick the track for your product: it lists exactly which sections to read, in order, and where to stop.
Each track includes the one before it. Not sure? <a href="/start">Answer four questions</a>.</p>
${trackCards()}
<div class="cards">
<a class="card" href="/spec"><div class="ico">${ICON.book}</div><h3>Read the standard</h3><p>The API and Core standards, and the parts on autonomy, information, connections, safety and testing.</p></a>
<a class="card" href="/docs"><div class="ico">${ICON.doc}</div><h3>Documentation</h3><p>Every manual: a quick start, the HEART Hub owner's manual, templates, the Core, testing and running your own site.</p></a>
<a class="card" href="/downloads"><div class="ico">${ICON.box}</div><h3>Download a template</h3><p>Start a HEART in ${latest ? `${latest.templates.length} languages and platforms` : "many languages"}: C, Rust, Go, Python, ESP32, assembly and more.</p></a>
<a class="card" href="/monitor"><div class="ico">${ICON.pulse}</div><h3>HEART Hub</h3><p>See the health of your devices from anywhere, and get an email if one goes silent.</p></a>
${showPaper ? `<a class="card" href="/paper.pdf"><div class="ico">${ICON.doc}</div><h3>Read the paper</h3><p>Why every system should have a HEART, how it works, and what has been tested.</p></a>` : ""}
</div>
<div class="panel"><div class="head">${ICON.book}<h2>The main documents</h2></div>
${docs.map((d) => `<div class="row">${ICON.doc}<a class="grow" href="/${esc(d.dir)}/${esc(d.file)}">${esc(d.title)}</a>${trackTags(d)}</div>`).join("")}
<div class="row">${ICON.folder}<a class="grow" href="/spec">Everything in the standard, HEART-CORTEX ${VL(CUR)}</a></div>
<div class="row">${ICON.doc}<a class="grow" href="${CHANGES}">Changes from 1.0</a><span class="muted">what ${CUR} adds, and what is stricter</span></div>
${OLDER.map((v) => `<div class="row">${ICON.folder}<a class="grow" href="/spec/${v}">HEART-CORTEX ${VL(v)}</a><span class="muted">the earlier version, as published</span></div>`).join("")}</div>`, user, {}, { wide: true, noTitle: true });
}

// The index of one version of the standard: /spec and /spec/1.1 (current), /spec/1.0 (as published).
function specIndex(user, track = 0, v = CUR) {
  const all = docsOf(v), base = v === CUR ? "/spec" : `/spec/${v}`;
  const shown = track ? all.filter((d) => d.tracks?.includes(track)) : all;
  const groups = [...new Set(shown.map((d) => d.group))];
  const row = (d) => `<div class="row">${ICON.doc}<div class="grow"><a href="/${d.dir}/${esc(d.file)}">${esc(d.title)}</a>${
    track && d.track ? `<span class="trackline">${esc(d.track)}</span>` : ""}</div>${trackTags(d)}<span class="muted">${esc(d.dir)}/${esc(d.file)}</span></div>`;
  const body = groups.map((g) => `<div class="panel"><div class="head">${ICON.folder}<h2>${esc(g)}</h2><span class="tag">${shown.filter((d) => d.group === g).length}</span></div>${
    shown.filter((d) => d.group === g).map(row).join("")}</div>`).join("");
  const filter = `<p class="note">Show the documents of one track, with the sections it reads: ${[1, 2, 3].map((n) =>
    n === track ? `<strong>Track ${n}</strong>` : `<a href="${base}?track=${n}">${esc(trackName(n))}</a>`).join(" · ")}${track ? ` · <a href="${base}">every document</a>` : ""}</p>`;
  const bar = v === CUR
    ? `<div class="verbar"><b>HEART-CORTEX ${esc(VL(v))}</b> current · <a href="${CHANGES}">Changes from 1.0</a> · ${OLDER.map((o) => `<a href="/spec/${o}">HEART-CORTEX ${VL(o)}</a>`).join(" · ")}</div>`
    : `<div class="verbar old"><b>HEART-CORTEX ${esc(VL(v))}</b> an earlier version, exactly as published · <a href="/spec">HEART-CORTEX ${VL(CUR)} (current)</a> · <a href="${CHANGES}">Changes from 1.0</a></div>`;
  if (track) {
    const t = TRACKS[track - 1];
    return page(200, `${trackName(track)}, the documents${v === CUR ? "" : ` (HEART-CORTEX ${VL(v)})`}`, `${DOC_CSS}${bar}
<p class="lead" style="margin:0 0 1rem;text-align:left">${esc(t.who)} <a href="${trackHref(track, v)}">The Track ${track} reading list</a> gives the order and the time for each.
${track > 1 ? `Track ${track} includes everything in Track ${track - 1}.` : ""} Each document below says which of its sections each track reads.</p>${filter}${body}`, user, {}, { wide: true });
  }
  const byVersion = {};
  for (const s of SITE.schemas) if (v === CUR || s.startsWith(`${v}/`)) (byVersion[s.split("/")[0]] ||= []).push(s);
  return page(200, v === CUR ? "The HEART-CORTEX standard" : `The HEART-CORTEX standard, version ${VL(v)}`, `${DOC_CSS}${bar}
<p class="lead" style="margin:0 0 1.4rem;text-align:left">Everything that defines HEART-CORTEX (HEART for short): how to reach a system, what lives inside it, and how it is tested. Each document is also available as Markdown.</p>
<div class="panel"><div class="head">${ICON.book}<h2>Start here: you do not have to read it all</h2></div><div style="padding:0 1rem">
<p>Pick the track for your product. Each lists the exact sections to read, in order, and where to stop. <a href="/spec/${v}/HEART-Start-Here.md">Not sure which? Answer four questions.</a></p>${trackCards(v)}</div></div>
${filter}${body}
<div class="panel"><div class="head">${ICON.code}<h2>Machine-readable</h2></div>
<div class="row">${ICON.code}<a class="grow" href="/spec/${v}/openapi/heart-api-1.0.yaml">OpenAPI description of the HEART API</a><span class="muted">YAML</span></div>
<div class="row">${ICON.folder}<a class="grow" href="${v === CUR ? "/problems" : `/problems/${v}`}">Problem types</a><span class="muted">the <code>type</code> of every HEART error</span></div>
${v === CUR ? `<div class="row">${ICON.folder}<a class="grow" href="/faults">Fault codes</a><span class="muted">every standard code, with causes and fixes; also as <a href="/spec/${v}/fault-codes/1.0/fault-codes.json">JSON</a></span></div>`
    : `<div class="row">${ICON.code}<a class="grow" href="/spec/${v}/fault-codes/1.0/fault-codes.json">Fault codes</a><span class="muted">JSON</span></div>`}
<div class="row">${ICON.folder}<a class="grow" href="/spec/${v}/">Every file of HEART-CORTEX ${esc(VL(v))}</a><span class="muted">examples, profiles, tools</span></div>
${Object.keys(byVersion).sort((a, b) => compareVersions(b, a)).map((sv) => `<div class="row">${ICON.folder}<div class="grow">JSON schemas ${esc(sv)}, at their <code>$id</code> addresses${sv === "1.0" && v === CUR ? " (unchanged since 1.0)" : ""}<br>
<span class="muted">${byVersion[sv].map((s) => `<a href="/schemas/${esc(s)}">${esc(s.split("/").pop().replace(".schema.json", ""))}</a>`).join(" · ")}</span></div></div>`).join("")}
</div>`, user, {}, { wide: true });
}

// A relative link in a document that leads to a file that is not on the site (source code, a picture made for a
// code host) keeps its words but loses its link. Links to site pages, folders and anchors are kept.
function siteLinksOnly(html, path) {
  const base = `https://site/${path}`;
  return html.replace(/<a href="([^"#:]+)(#[^"]*)?">([\s\S]*?)<\/a>/g, (all, href, hash, label) => {
    if (href.startsWith("/")) return all;
    const target = decodeURIComponent(new URL(href, base).pathname.slice(1));
    if (hasFile(target) || target.endsWith("/") || SITE.assets?.[assetKey(`/${target}`)] || inB2(`/${target}`)) return all;
    if (siteFileNames().some((k) => k.startsWith(`${target}/`))) return all;
    return label;
  });
}

// A document as HTML: its article (Markdown rendered, links to files not on the site reduced to their words, an anchor on
// each heading) and its list of contents. website/build.mjs runs this for every document kept in B2 and stores the
// result there too (SITE.pre[path]), so a page never renders Markdown when it is asked for.
function renderDoc(md, path) {
  const html = siteLinksOnly(markdown(md), path).replace(/<h([123]) id="([^"]*)">([\s\S]*?)<\/h\1>/g, (_, n, id, inner) => `<h${n} id="${id}">${inner}<a class="anchor" href="#${id}" aria-label="Link to this section">#</a></h${n}>`);
  const toc = [...html.matchAll(/<h([23]) id="([^"]*)">([\s\S]*?)<a class="anchor"/g)].map(([, n, id, inner]) =>
    `<a class="l${n}" href="#${id}">${inner.replace(/<[^>]+>/g, "")}</a>`).join("");
  return { html, toc };
}

// A pre-rendered document's stored bytes: its contents, then its article up to the end of its title (</h1>), then the
// rest. Only the first two parts are read as text; the rest goes into the page as bytes (page(): opts.splice).
const utf8dec = new TextDecoder();
async function docPage(env, user, path) {
  const pre = SITE.pre?.[path];
  let html, toc, title, splice = null;
  if (pre) {
    const bytes = await b2Bytes(env, pre);
    if (bytes && bytes.length === pre.size) {
      toc = utf8dec.decode(bytes.subarray(0, pre.toc));
      html = utf8dec.decode(bytes.subarray(pre.toc, pre.head)) + PAGE_SPLICE;
      splice = bytes.subarray(pre.head);
      title = SITE.titles?.[path] ?? path.split("/").pop();
    }
  }
  const md = html === undefined ? await siteText(env, path) : "";
  if (html === undefined && md !== null) { ({ html, toc } = renderDoc(md, path)); title = docTitle(md, path.split("/").pop()); }
  if (html === undefined) return page(503, "Try again in a minute", `<p>This document could not be loaded just now. Try again in a minute.</p><p><a href="/${esc(path)}?raw=1">The Markdown file</a> · <a href="/docs">All documentation</a></p>`, user, { "Retry-After": "60", "Cache-Control": "no-store" });
  const d = SITE.docs.find((x) => `${x.dir}/${x.file}` === path);
  const v = specVersionOf(path);
  const isGuide = /^spec\/\d+\.\d+\/HEART-(Start-Here|Track-\d)/.test(path);
  const bar = d?.track && !isGuide ? `<div class="trackbar"><b>Reading tracks</b>${trackTags(d)}<br>${esc(d.track)} <a href="${v && v !== CUR ? `/spec/${v}/HEART-Start-Here.md` : "/start"}">Which track am I?</a></div>` : "";
  // Which version of the standard this is, and the same document in the other version, where it has one.
  let ver = "";
  if (v) {
    const rest = path.slice(`spec/${v}/`.length);
    const others = SPECV.versions.filter((o) => o !== v && hasFile(`spec/${o}/${rest}`));
    const sw = others.map((o) => `<a href="/spec/${o}/${esc(rest)}">This document in HEART-CORTEX ${VL(o)}${o === CUR ? " (current)" : ""}</a>`).join(" · ");
    ver = v === CUR
      ? `<div class="verbar"><b>HEART-CORTEX ${esc(VL(v))}</b> current · ${sw || `New in ${esc(v)}: not in ${OLDER.map((o) => `<a href="/spec/${o}">HEART-CORTEX ${VL(o)}</a>`).join(", ")}`} · <a href="${CHANGES}">Changes from 1.0</a></div>`
      : `<div class="verbar old"><b>HEART-CORTEX ${esc(VL(v))}</b> an earlier version, exactly as published · ${sw || `<a href="/spec">HEART-CORTEX ${VL(CUR)} (current)</a>`} · <a href="${CHANGES}">Changes from 1.0</a></div>`;
  }
  const head = ver + bar;
  return page(200, `${title}${v && v !== CUR ? ` (HEART-CORTEX ${VL(v)})` : ""}`, `${DOC_CSS}<div class="docgrid">
<nav class="toc" aria-label="On this page"><b>On this page</b>${toc}<b style="margin-top:1rem">Source</b><a href="/${esc(path)}?raw=1">Markdown</a>${v ? `<a href="/spec/${v}">All documents of ${esc(v)}</a><a href="/docs">Documentation</a>` : /^guides\//.test(path) ? `<a href="/spec">All documents</a><a href="/docs">Documentation</a>` : `<a href="/docs">All documentation</a><a href="/spec">The standard</a>`}</nav>
<article class="md">${head ? (/<\/h1>/.test(html) ? html.replace(/(<\/h1>)/, () => `</h1>${head}`) : head + html) : html}</article></div>`, user, {}, { wide: true, noTitle: true, splice });
}

// ---- Documentation (/docs): every manual, grouped by what the reader wants to do

const DOC_SECTIONS = [
  { id: "start", title: "Get started", intro: "New to HEART? Start here.", items: [
    ["docs/Understanding-HEART.md", "The important ideas in seventeen short sections: what a HEART is, fault codes, Autonomy Levels, privacy, how AI is kept in check, the safety boundary, the AI switch in software and hardware, what is proven so far, why nothing fast waits for anything slow, and a robot on a mission."],
    ["docs/Quick-Start.md", "Five paths, 5 to 20 minutes each: watch the live demos, give a program a HEART, choose a template, pick a reading track, or try Docker with a HEART."],
    ["/start", "Start here: the three reading tracks", "Four questions tell you which parts of the standard your product needs, in order, and where to stop."],
    ["/monitor/demos", "Live demos", "Nine simulated products with a HEART, running now: watch faults being noticed and resolved."]] },
  { id: "ai", title: "Connect AI: the HEART API", intro: "Let the HEART in your device use Claude, ChatGPT and other models through one standard request, at api.heartcortex.ai or on your own copy.", items: [
    ["heart-api/docs/Manual.md", "The whole manual, for anyone building a product, from a dog collar to a spacecraft: how the AI proposes and the device decides, the eight steps to connect your product, the rules by kind of product, the full reference, tested code in Python and JavaScript, and the checks before you ship."],
    ["heart-api/docs/Product-Recipes.md", "Sixteen products worked through with a real request and a real answer each: dog collar, robot vacuum, thermostat, smart lock, EV charger, 3D printer, greenhouse, pump station, cobot arm, warehouse robot, delivery drone, electric car, cardiac implant monitor, planetary rover, satellite and online shop, and which recipe to start from for anything else."],
    ["/heart-api/openapi.yaml", "OpenAPI description of the gateway", "The machine-readable reference (OpenAPI 3.1, self-contained): generate a client in any language."],
    ["/heart-api/worker-api-public-dist.js", "The gateway's code: worker-api-public-dist.js", "The whole gateway in one file, to paste into a Cloudflare Worker: worker-api.js after its sanity check (no secrets, no private data, the tests pass). Its SHA-256 is in worker-api-public-dist.js.sha256."],
    ["heart-api/docs/API-Guide.md", "Step by step: sign in, choose your own AI key or Demo AI, create a device key, make your first call, ask for proposals, connect heartd, and go through a Command Center for devices that act on their own."],
    ["heart-api/README.md", "The API in one table, the seven rules of a Reasoning Gateway and how this one meets them, and how to run your own copy from one file."],
    ["https://api.heartcortex.ai/docs", "API reference", "The live reference: every field of the request and the answer, errors, and today's limits."]] },
  { id: "monitor", title: "Use HEART Hub", intro: "Watch your devices from anywhere, change their settings, and ask an AI about them.", items: [
    ["docs/HEART-Monitor-Owner-Manual.md", "Every step, with screenshots: sign in, register, read the device page, change a setting with an emailed code, connect Claude, Ask AI, approvals, sharing and troubleshooting."],
    [`spec/${CUR}/HEART-Monitor-1.0.md`, "The rules behind it: what a device sends, how the site signs requests, what the device checks, and the privacy rules."]] },
  { id: "iot", title: "IoT devices", intro: "Small connected devices: report health to HEART Hub in a few lines, over HTTPS or MQTT.", items: [
    ["docs/HEART-for-IoT.md", "What a small device sends: the light report, alerts, up to 64 figures, sleeping without looking dead, changes from the owner, MQTT, what it can claim, and privacy."],
    ["iot-examples/README.md", "A sensor in about 30 lines on MicroPython or the Arduino core for the ESP32, and a bridge from MQTT to HEART Hub, with their tests."]] },
  { id: "build", title: "Build a HEART into your product", intro: "Starter code in 17 languages and platforms, and the reference runtime.", items: [
    ["heart-templates/README.md", "17 templates, from Python and Go to bare-metal C, assembly and WebAssembly: what each does, how they are versioned and tested, and how to choose."],
    ["heart-templates/templates/esp32-full/README.md", "The first Full starter: signals, a cloud model through a gateway, HEART Hub, and physical commands only after a press of the device's button."],
    ["heart-core-rs/README.md", "The reference runtime in Rust: the Core library, the heartd daemon, the Gateway, WebAssembly, examples and results."],
    ["heart-core-rs/docs/CONFIGURATION.md", "Every setting of heartd: the system, the API, approvals, the brain lease, the Gateway and HEART Hub."]] },
  { id: "test", title: "Test and rate", intro: "Check a product against the standard.", items: [
    ["heart-rating/README.md", "A score from 0 to 10 for how closely a system follows the standard, with caps so one critical failure is never hidden. For testers and for the rating service."],
    ["heart-core-rs/CONFORMANCE.md", "The conformance suite, and which parts of the standard the reference Core meets."],
    ["heart-core-rs/TESTING.md", "How the reference Core is tested: unit, property and end-to-end tests."]] },
  { id: "run", title: "Run your own monitor site", intro: "The same open code as heartcortex.ai, on your own machine or domain.", items: [
    ["ownMonitorServer/README.md", "Step by step: start it with one command on your own computer, sign in, register a device, add HTTPS, keep it running and back it up."],
    ["heart-monitor/README.md", "Deploy the HEART Hub site on Cloudflare Workers with DynamoDB: tables, keys, email, Turnstile, signing keys, AI models and the Command Center."]] },
  { id: "docker", title: "Docker with a HEART", intro: "Docker Engine given a HEART in two real ways, and tested with real containers.", items: [
    ["experimentalDocker/README.md", "What it adds, what it notices with no network and no AI, its privacy rules, and how to run it."],
    ["experimentalDocker/screenshots/README.md", "A live run on heartcortex.ai: Claude recommends more CPU, the owner changes it, and Docker applies it in 23 seconds."],
    ["experimentalDocker/REPLICATE.md", "Every step to rebuild and test it yourself, with the exact versions, commands and results."]] },
  { id: "real", title: "From simulator to real device", intro: "For illustration only: the hardware, code, install steps and owner experience of each example as a real product.", real: true },
  { id: "guides", title: "Product guides", intro: "Whole products worked through, from what to watch to which faults matter.", guides: true },
  { id: "simulators", title: "Demo simulators", intro: "Each demo is one Python file you can run on your own computer, with its own end-to-end test.", simulators: true },
  { id: "reference", title: "Reference", intro: "The standard itself, and what machines read.", items: [
    ["/spec", `The standard, HEART-CORTEX ${VL(CUR)}`, "Every document: the API and Core standards, the nine parts, profiles, advisories and design notes."],
    [CHANGES, "Changes from 1.0", `What HEART-CORTEX ${VL(CUR)} adds to 1.0, every behaviour that is stricter, and the new schemas/${CUR}/ folder.`],
    ...OLDER.map((v) => [`/spec/${v}`, `The standard, HEART-CORTEX ${VL(v)}`, `The earlier version, exactly as published, with its schemas at /schemas/${v}/.`]),
    [`/spec/${CUR}/openapi/heart-api-1.0.yaml`, "OpenAPI description", "All 202 operations of the HEART API, in YAML."],
    ["/problems", "Problem types", "The meaning of every HEART error type."],
    ["/system-code", "Fault codes", "Every standard fault code with its H-number, such as HEART storage.full (H-04002): likely causes, how to fix it, and what the HEART does by itself."],
    ["/downloads", "Downloads", "Every template, all templates in one zip, and the Rust HEART Core, in every version."],
    ["heart-core-rs/CONTRIBUTING.md", "How to contribute: issues, changes and tests."],
    ["heart-core-rs/SECURITY.md", "How to report a security problem."]] },
];

// "Understanding HEART-CORTEX" (docs/Understanding-HEART.md), shown on the Documentation page itself: its seventeen sections
// with a list of contents, so the main ideas are on the page and not one click away.
function understanding() {
  if (SITE.understanding !== undefined) return SITE.understanding;   // rendered by website/build.mjs
  const path = "docs/Understanding-HEART.md", md = SITE.files[path];
  if (md === undefined) return "";
  const body = md.replace(/^# .*\n+/, "").replace(/^\*\*[^\n]*\*\*\n+---\n+/, "").replace(/\n---\n+## Where next[\s\S]*$/, "\n");
  const html = siteLinksOnly(markdown(body), path).replace(/<h2 id="/g, '<h2 id="u-')
    .replace(/href="(?!\/|https?:|mailto:|#)([^"]+)"/g, 'href="/docs/$1"');                 // relative to docs/, not to /docs
  const toc = [...html.matchAll(/<h2 id="([^"]+)">([\s\S]*?)<\/h2>/g)].map(([, id, t]) => `<li><a href="#${id}">${t.replace(/<[^>]+>/g, "")}</a></li>`).join("");
  return `<div class="panel" id="understanding"><div class="head">${ICON.book}<h2>Understanding HEART-CORTEX</h2><span class="note">The important ideas, in seventeen short sections</span></div>
<div style="padding:.4rem 1.2rem 1rem"><ol style="columns:2;column-gap:2rem;margin:.6rem 0 0;padding-left:1.2rem">${toc.replace(/<li><a href="#[^"]+">\d+\. /g, (m) => m.replace(/\d+\. /, ""))}</ol></div></div>
<article class="md">${html}</article>`;
}

function docsIndex(user) {
  const row = ([href, a, b]) => {
    const external = /^https:\/\//.test(href), isFile = !href.startsWith("/") && !external;
    if (isFile && !hasFile(href)) return "";
    const title = isFile ? (SITE.titles?.[href] ?? docTitle(SITE.files[href], href)) : a, blurb = isFile ? a : b;
    return `<div class="row">${isFile ? ICON.doc : ICON.folder}<div class="grow"><a href="${external ? esc(href) : `/${esc(isFile ? href : href.slice(1))}`}"><strong>${esc(title)}</strong></a>
<span class="trackline">${esc(blurb)}</span></div></div>`;
  };
  const guideRows = () => SITE.docs.filter((d) => d.group === "Guides" && d.file !== "README.md").map((d) =>
    row([`guides/${d.file}`, "How HEART fits this product: its main job, what its HEART watches, its faults and what it may change."]));
  const simRows = () => siteFileNames().filter((f) => /^[a-z][A-Za-z0-9]*Simulator\/README\.md$/.test(f)).sort().map((f) =>
    row([f, "Run it, stage its faults, and watch its HEART notice them. Also live under Live demos."]));
  const realRows = () => {
    const pages = siteFileNames().filter((f) => /^docs\/real-devices\/[^/]+\.md$/.test(f) && !f.endsWith("/README.md")).sort();
    return [row(["docs/real-devices/README.md", "Start here: the three ways a HEART is placed (inside, beside a controller, or outside), what every real device needs, and what to expect."]),
      ...pages.map((f) => row([f, "The device we assume, where its HEART runs, the code to change, build and install, the factory, the owner's view and bench tests."]))];
  };
  const sections = DOC_SECTIONS.map((sec) => {
    const rows = sec.guides ? guideRows() : sec.simulators ? simRows() : sec.real ? realRows() : sec.items.map(row);
    if (!rows.join("")) return "";
    return `<div class="panel" id="${sec.id}"><div class="head">${ICON.book}<h2>${esc(sec.title)}</h2><span class="note">${esc(sec.intro)}</span></div>${rows.join("")}</div>`;
  }).join("");
  const jump = DOC_SECTIONS.filter((sec) => sec.id !== "real" || hasFile("docs/real-devices/README.md")).map((sec) => `<a class="tag" href="#${sec.id}">${esc(sec.title)}</a>`).join(" ");
  return page(200, "Documentation", `${DOC_CSS}
<p class="lead" style="margin:0 0 1rem;text-align:left">Every manual for HEART-CORTEX, in one place: how to use HEART Hub, how to build a HEART into a product,
how to test and rate it, and how to run your own site. Each is also available as Markdown.</p>
${versionNote()}
<p class="note" style="margin:0 0 1rem">Reading the book HEART-CORTEX V1.1? Its corrections are in the <a href="/errata">Book errata</a>.</p>
<div class="cards">
<a class="card" href="#understanding"><div class="ico">${ICON.book}</div><h3>Understanding HEART-CORTEX</h3><p>The important ideas in seventeen short sections, in plain words, below on this page.</p></a>
<a class="card" href="/docs/Quick-Start.md"><div class="ico">${ICON.book}</div><h3>Quick start</h3><p>Five short paths: pick what you want to do, and be done in minutes.</p></a>
<a class="card" href="/docs/HEART-Monitor-Owner-Manual.md"><div class="ico">${ICON.pulse}</div><h3>HEART Hub owner's manual</h3><p>Watch, change, ask AI and share, step by step with screenshots.</p></a>
<a class="card" href="/heart-templates/README.md"><div class="ico">${ICON.box}</div><h3>Templates manual</h3><p>Starter code in 17 languages and platforms, and how to choose one.</p></a>
</div>
${understanding()}
<h2 id="manuals">All manuals</h2>
<p class="note">Jump to: ${jump}</p>
${sections}`, user, {}, { wide: true });
}

// A folder of the standard or its schemas: a plain list of what is in it.
function folderPage(user, dir) {
  const prefix = `${dir}/`, entries = new Set();
  for (const k of siteFileNames()) {
    if (!k.startsWith(prefix)) continue;
    const rest = k.slice(prefix.length), slash = rest.indexOf("/");
    entries.add(slash < 0 ? rest : `${rest.slice(0, slash)}/`);
  }
  if (!entries.size) return null;
  const list = [...entries].sort((a, b) => (b.endsWith("/") - a.endsWith("/")) || a.localeCompare(b));
  const up = dir.includes("/") ? `<div class="row">${ICON.folder}<a class="grow" href="/${esc(dir.slice(0, dir.lastIndexOf("/")))}/">..</a></div>` : "";
  return page(200, `/${dir}/`, `${DOC_CSS}<div class="panel"><div class="head">${ICON.folder}<h2>${esc(dir)}</h2><span class="tag">${list.length}</span></div>${up}${
    list.map((e) => `<div class="row">${e.endsWith("/") ? ICON.folder : ICON.doc}<a class="grow" href="/${esc(prefix + e)}">${esc(e)}</a></div>`).join("")}</div>`, user, {}, { wide: true });
}

const dl = (f, label) => `<a href="/${esc(f.name)}" download>${esc(label)}</a> <span class="note">(${kb(f.size)})</span>`;

function templateTable(rel, latestAliases) {
  return `<div class="scroll"><table><thead><tr><th>Language and platform</th><th>Class and connection</th><th>Tested</th><th></th></tr></thead><tbody>${
    rel.templates.map((t) => `<tr><td><strong><span class="dot" style="background:${dotColour(t.name)}"></span>${esc(t.language)}</strong><br><span class="note">${esc(t.platform)}</span></td>
<td>${esc(t.class)}<br><span class="note">${esc(t.binding)}</span></td>
<td><span class="tag ${t.test?.status === "tested" ? "tested" : "untested"}" title="${esc(t.test?.reason || "")}">${esc(t.test?.status || "untested")}</span></td>
<td style="white-space:nowrap"><a class="btn" href="${latestAliases ? `/downloads/heart-${esc(t.name)}.zip` : `/${esc(t.download.name)}`}" download>${ICON.down} Download</a><br><span class="note">${kb(t.download.size)}</span></td></tr>`).join("")
  }</tbody></table></div>`;
}

async function downloadsPage(env, user) {
  const pub = await publishedOrNull(env);
  if (!pub || !pub.m.releases.length) {
    return page(503, "Download a template", `${DOC_CSS}<p class="box">Downloads are not available just now. Please try again in a few minutes.</p>`, user, { "Retry-After": "120" });
  }
  const { m } = pub;
  const majors = [...new Set(m.releases.map((r) => majorOf(r.release)))].sort((a, b) => b - a);
  const newest = m.releases[0];
  const lines = majors.slice(1).map((mj) => m.releases.find((r) => majorOf(r.release) === mj));
  const older = m.releases.slice(1);
  const core = m.core[0];
  const olderCore = m.core.slice(1);
  const papers = SITE.showPaper ? m.papers : [];
  const redteam = m.redteam || [];
  const release = (r, isLatest, intro) => `<div class="panel"><div class="head">${ICON.box}<h2>HEART ${majorOf(r.release)} templates, ${esc(r.release)}</h2>
${isLatest ? `<span class="tag latest">Latest</span>` : `<span class="tag">HEART ${majorOf(r.release)}</span>`}<span class="note">published ${esc(day(r.published))}</span></div>
<div class="row">${ICON.zip}<div class="grow">${intro}</div><a class="btn primary" href="/${esc(r.allTemplates.name)}" download>${ICON.down} All ${r.templates.length} templates</a>
<span class="note">${kb(r.allTemplates.size)}</span></div><div class="row">${ICON.code}<a class="grow" href="/${esc(r.catalog.name)}">catalog-${esc(r.release)}.json</a><span class="muted">every template, its class and test status</span></div></div>
${templateTable(r, isLatest)}`;
  return page(200, "Download a template", `${DOC_CSS}
<p class="lead" style="margin:0 0 1.2rem;text-align:left">Each template is a complete, working HEART for one language or platform. Pick the one closest to your system, then follow its comments.
Each carries an ID (<code>heart/embeddedstandard/&lt;name&gt;/${esc(newest.release)}</code>) so tools can tell which one you started from.</p>
${release(newest, true, "Every template in one zip, with the catalog, licence and notices.")}
<p class="note"><strong>Core-S</strong> fits small microcontrollers; <strong>Core-M</strong> needs an operating system. "Untested" means the tools to build it were not available
when this release was made: see each template's notes. All templates are Apache-2.0.</p>
${lines.map((r) => release(r, false, `The newest release for HEART ${majorOf(r.release)} systems.`)).join("")}
${core ? `<div class="panel"><div class="head">${ICON.code}<h2>HEART Core: the reference runtime, in Rust</h2><span class="tag latest">${esc(core.version)}</span>
<span class="note">published ${esc(day(core.published))}</span></div>
<div class="row">${ICON.zip}<div class="grow">The Core library, the <code>heartd</code> daemon, WebAssembly for apps, examples and the conformance suite. Dual-licensed Apache-2.0 or MIT.
<br><a href="/heart-core-rs/README.md">Read me</a></div><a class="btn primary" href="/${esc(core.download.name)}" download>${ICON.down} HEART Core ${esc(core.version)}</a>
<span class="note">${kb(core.download.size)}</span></div></div>` : ""}
${redteam.length ? `<div class="panel"><div class="head">${ICON.code}<h2>Red-team episode logs</h2></div>
${redteam.map((r) => `<div class="row">${ICON.zip}<div class="grow">Every event log and transcript of the red-team round <code>${esc(r.rules)}</code>, published ${esc(day(r.published))}.
Unpacked, they rebuild every result table with <code>redteam/tools/summarize.py --rescore</code>. SHA-256 <code>${esc(r.sha256)}</code></div>
<a class="btn" href="/${esc(r.download.name)}" download>${ICON.down} ${esc(r.rules)} episodes</a><span class="note">${kb(r.download.size)}</span></div>`).join("")}</div>` : ""}
${papers.length ? `<div class="panel"><div class="head">${ICON.doc}<h2>The paper</h2></div><div class="row">${ICON.doc}<div class="grow">${dl(papers[0].file, `The paper, ${papers[0].version}`)}</div></div></div>` : ""}
${older.length || olderCore.length || papers.length > 1 ? `<h2>Older versions</h2><p class="note">Every version ever published stays here, unchanged.</p>
${older.map((r) => `<details class="older"><summary>Templates ${esc(r.release)} (HEART ${majorOf(r.release)}, published ${esc(day(r.published))})</summary><div>
<p>${dl(r.allTemplates, `All ${r.templates.length} templates`)} · <a href="/${esc(r.catalog.name)}">catalog</a></p>
<ul>${r.templates.map((t) => `<li>${dl(t.download, `${t.language}`)}</li>`).join("")}</ul></div></details>`).join("")}
${olderCore.length ? `<details class="older"><summary>HEART Core, earlier versions</summary><div><ul>${olderCore.map((c) => `<li>${dl(c.download, `HEART Core ${c.version}`)}, published ${esc(day(c.published))}</li>`).join("")}</ul></div></details>` : ""}
${papers.length > 1 ? `<details class="older"><summary>The paper, earlier versions</summary><div><ul>${papers.slice(1).map((p) => `<li>${dl(p.file, p.version)}</li>`).join("")}</ul></div></details>` : ""}` : ""}`,
  user, {}, { wide: true });
}

// The problem types: the current version's table (API Standard, Section 5.6), and 1.0's at /problems/1.0. A type's
// address (https://heartcortex.ai/problems/<code>) has no version: its page gives the current meaning, and 1.0's
// where it differs.
const apiErrors = (v) => `/spec/${v}/HEART-API-Standard-1.0.md#56-errors`;
function problemPage(user, code) {
  const p = SITE.problems.find((x) => x.code === code);
  if (!p) return null;
  const old = p.since ? `<p class="note">New in HEART-CORTEX ${esc(VL(p.since))}: HEART-CORTEX ${VL("1.0")} does not have it.</p>`
    : p.v10 ? `<table><tr><th>In HEART-CORTEX ${VL("1.0")}</th><td>HTTP ${p.v10.status}: ${mdInline(p.v10.meaning)} <a href="${apiErrors("1.0")}">(1.0, section 5.6)</a></td></tr></table>` : "";
  return page(200, p.title, `${DOC_CSS}<p><code>https://heartcortex.ai/problems/${esc(p.code)}</code></p>
<table><tr><th>Code</th><td><code>${esc(p.code)}</code></td></tr><tr><th>HTTP status</th><td>${p.status}</td></tr><tr><th>Meaning</th><td>${mdInline(p.meaning)}</td></tr></table>
${old}<p>HEART errors are RFC 9457 <code>application/problem+json</code> documents. This page is the meaning of their <code>type</code>, in HEART-CORTEX ${VL(CUR)}. See
<a href="${apiErrors(CUR)}">API Standard, section 5.6</a>.</p><p><a href="/problems">All problem types</a> · <a href="/problems/1.0">as in HEART-CORTEX ${VL("1.0")}</a></p>
<p class="note">A problem type is an error from the HEART API. A problem on a device has a <a href="/system-code">fault code</a> instead, such as <code>HEART storage.full</code>.</p>`, user);
}

function problemsIndex(user, v = CUR) {
  const list = v === CUR ? SITE.problems : SITE.problems10;
  const mark = (p) => v !== CUR ? "" : p.since ? ` <span class="tag">new in ${esc(p.since)}</span>` : p.v10 ? ` <span class="tag">changed since 1.0</span>` : "";
  return page(200, v === CUR ? "Problem types" : `Problem types, HEART-CORTEX ${VL(v)}`, `${DOC_CSS}${v === CUR
    ? `<div class="verbar"><b>HEART-CORTEX ${VL(CUR)}</b> current · <a href="/problems/1.0">The problem types of HEART-CORTEX ${VL("1.0")}</a></div>`
    : `<div class="verbar old"><b>HEART-CORTEX ${esc(VL(v))}</b> as published · <a href="/problems">The problem types of HEART-CORTEX ${VL(CUR)} (current)</a></div>`}
<div class="scroll"><table><thead><tr><th>Code</th><th>HTTP</th><th>Meaning</th></tr></thead><tbody>${
    list.map((p) => `<tr><td><a href="/problems/${esc(p.code)}"><code>${esc(p.code)}</code></a>${mark(p)}</td><td>${p.status}</td><td>${mdInline(p.meaning)}</td></tr>`).join("")
  }</tbody></table></div>
<p>From the <a href="${apiErrors(v)}">API Standard ${esc(v)}, section 5.6</a>.</p>
<p class="note">These are errors from the HEART API. A problem on a device has a fault code instead, such as <code>HEART storage.full</code> (<code>H-04002</code>):
see <a href="/system-code">every fault code, by H-number</a>.</p>`, user, {}, { wide: true });
}

// ---- fault codes: Part 3, Section 5, and spec/fault-codes/1.0/fault-codes.json (the same codes, with causes and fixes).
// /faults lists them by area, /faults/<code> is one code's page, and /system-code/H-AACCC finds a code by its H-number.

const PART3 = `/spec/${CUR}/HEART-Part-3-Information-Model-1.0.md`;
const EVENT_TYPES = `${PART3}#58-event-types-not-fault-codes`;
const faultOf = (code) => SITE.faults.codes.find((c) => c.code === code);
const faultsByH = () => [...SITE.faults.codes].sort((a, b) => a.h.localeCompare(b.h));
let codeLinkRe = null;
// Plain text with every standard fault code in it linked to its page. Escaped first.
function linkCodes(text) {
  codeLinkRe ||= new RegExp(`(?<![\\w.-])(${SITE.faults.codes.map((c) => c.code.replace(/[.-]/g, "\\$&")).sort((a, b) => b.length - a.length).join("|")})(?![\\w-]|\\.\\w)`, "g");
  return esc(text).replace(codeLinkRe, (c) => `<a href="/faults/${c}"><code>${c}</code></a>`);
}

function faultTable(list) {
  return `<div class="scroll"><table><thead><tr><th>H-number</th><th>Code</th><th>Problem</th><th>Area</th></tr></thead><tbody>${
    list.map((c) => `<tr><td><a href="/system-code/${esc(c.h)}"><code>${esc(c.h)}</code></a></td><td><a href="/faults/${esc(c.code)}"><code>${esc(c.code)}</code></a></td>
<td>${esc(c.title)}</td><td><code>${esc(c.area)}</code></td></tr>`).join("")}</tbody></table></div>`;
}

const FAULT_FOOT = `<p class="note">Inside a message a code is written bare, <code>"code": "storage.full"</code>. In logs, tickets, documents and searches it is written
<code>HEART storage.full</code>. Things that simply happen, such as <code>system.started</code>, are <a href="${EVENT_TYPES}">event types</a>, not faults.
The codes are defined in <a href="${PART3}#54-the-standard-fault-codes">Part 3, Section 5.4</a>, and their H-numbers in <a href="${PART3}#57-h-numbers">Section 5.7</a>.
All of it, as data: <a href="/spec/${CUR}/fault-codes/1.0/fault-codes.json">fault-codes.json</a>.</p>
<p><a href="/faults">All fault codes, by area</a> · <a href="/system-code">All fault codes, by H-number</a> · <a href="/problems">Problem types (API errors)</a></p>`;

// One code's page: the only renderer, for both /faults/<code> and /system-code/<H-number>.
function faultPage(user, f) {
  const area = SITE.faults.areas.find((a) => a.area === f.area);
  const related = f.related.map(faultOf).filter(Boolean);
  return page(200, `HEART ${f.code} (${f.h})`, `${DOC_CSS}<article class="md">
<h1 id="top">HEART <code>${esc(f.code)}</code> <span class="tag">${esc(f.h)}</span></h1>
<p class="lead" style="margin:0 0 1.2rem;text-align:left"><strong>${esc(f.title)}.</strong> ${esc(f.meaning)}</p>
<div class="scroll"><table><tbody>
<tr><th>Code</th><td><code>HEART ${esc(f.code)}</code>; inside a message <code>"code": "${esc(f.code)}"</code></td></tr>
<tr><th>H-number</th><td><code>${esc(f.h)}</code>: area ${esc(area ? area.number : "")}, code ${esc(f.h.slice(-3))}</td></tr>
<tr><th>Area</th><td><code>${esc(f.area)}</code>${area ? `: ${esc(area.covers)}` : ""}</td></tr>
<tr><th>Typical severity</th><td><code>${esc(f.severity)}</code>. A product may set another for its own case.</td></tr>
<tr><th>Applies to</th><td>${f.appliesTo.map(esc).join("; ")}</td></tr>
</tbody></table></div>
<h2 id="causes">Likely causes</h2><ul>${f.causes.map((c) => `<li>${linkCodes(c)}</li>`).join("")}</ul>
<h2 id="fix">How to fix or prevent it</h2><ol>${f.fixes.map((c) => `<li>${linkCodes(c)}</li>`).join("")}</ol>
<h2 id="heart">What the HEART does by itself</h2><p>${linkCodes(f.heartDoes)}</p>
<h2 id="service">When to call service</h2><p>${linkCodes(f.whenToCallService)}</p>
<h2 id="related">Related codes</h2><ul>${related.map((r) => `<li><a href="/faults/${esc(r.code)}"><code>${esc(r.code)}</code></a> <span class="note">${esc(r.h)}</span>: ${esc(r.title)}</li>`).join("")}</ul>
<hr>${FAULT_FOOT}</article>`, user, {}, { noTitle: true });
}

function faultsIndex(user) {
  const areas = SITE.faults.areas.map((a) => {
    const list = SITE.faults.codes.filter((c) => c.area === a.area);
    return `<div class="panel" id="${esc(a.area)}"><div class="head">${ICON.folder}<h2><code>${esc(a.area)}</code></h2><span class="tag">${esc(a.number)}</span><span class="note">${esc(a.covers)}</span></div>
${list.map((c) => `<div class="row"><code>${esc(c.h)}</code><div class="grow"><a href="/faults/${esc(c.code)}"><code>${esc(c.code)}</code></a> <span class="muted">${esc(c.title)}</span>
<span class="trackline">${esc(c.meaning)}</span></div><span class="tag">${esc(c.severity)}</span></div>`).join("")}</div>`;
  }).join("");
  return page(200, "Fault codes", `${DOC_CSS}
<p class="lead" style="margin:0 0 1rem;text-align:left">A HEART names every problem with a standard <strong>fault code</strong>, such as <code>storage.full</code>, which means the same on every product.
Each code also has a short fixed number, its H-number, such as <code>H-04002</code>, for small screens, lights and phone calls. Each page below gives the likely causes,
how to fix or prevent the problem, what the HEART does by itself, and when to call service.</p>
<p class="note">${SITE.faults.codes.length} codes in ${SITE.faults.areas.length} areas. Jump to: ${SITE.faults.areas.map((a) => `<a class="tag" href="#${esc(a.area)}">${esc(a.area)}</a>`).join(" ")}
· <a href="/system-code">Look up an H-number</a></p>
${areas}${FAULT_FOOT}`, user, {}, { wide: true });
}

// /system-code, /system-code/H and /system-code/H-: every code by H-number. /system-code/H-04002 (any case): that code.
// A part of a number, or one ending in % (also sent as %25), lists every code that starts with it. No match: 404, with the full list.
function systemCodeRoute(user, rest) {
  let q = rest.replace(/^\//, "");
  const wildcard = /(%25|%)+$/i.test(q);
  q = q.replace(/(%25|%)+$/i, "");
  let shown = q;
  try { shown = decodeURIComponent(q); } catch { /* keep it as sent */ }
  const m = q.toUpperCase().match(/^(?:H-?)?(\d{0,5})$/);
  const all = faultsByH();
  if (m && !m[1]) return page(200, "Fault codes by H-number", `${DOC_CSS}<p class="lead" style="margin:0 0 1rem;text-align:left">Every standard HEART fault code, by its H-number
(<code>H-</code>, two digits for the area, three for the code). Type a number after <code>/system-code/</code>, such as <code>/system-code/H-04002</code>,
or a part of one, such as <code>/system-code/H-04</code>, to find it.</p>${faultTable(all)}${FAULT_FOOT}`, user, {}, { wide: true });
  if (m && m[1].length === 5 && !wildcard) {
    const f = all.find((c) => c.h === `H-${m[1]}`);
    if (f) return faultPage(user, f);
  }
  const prefix = m ? `H-${m[1]}` : null;
  const found = prefix ? all.filter((c) => c.h.startsWith(prefix)) : [];
  if (found.length) {
    return page(200, `Fault codes starting with ${prefix}`, `${DOC_CSS}<p class="lead" style="margin:0 0 1rem;text-align:left">${found.length} code${found.length > 1 ? "s" : ""}
whose H-number starts with <code>${esc(prefix)}</code>. Open one for its causes and fixes.</p>${faultTable(found)}${FAULT_FOOT}`, user, {}, { wide: true });
  }
  return page(404, "No such fault code", `${DOC_CSS}<p class="box">No code starts with <code>${esc(shown)}</code>. An H-number looks like <code>H-04002</code>:
<code>H-</code>, two digits for the area and three for the code. Here is every code.</p>${faultTable(all)}${FAULT_FOOT}`, user, {}, { wide: true });
}

// /faults/<code>. An event type is not a fault: say so, and point to its list.
function faultRoute(user, code) {
  const f = faultOf(code);
  if (f) return faultPage(user, f);
  if (SITE.faults.eventTypes.includes(code)) {
    return page(404, "Not a fault code", `${DOC_CSS}<p class="box"><code>${esc(code)}</code> is an <a href="${EVENT_TYPES}">event type</a>: something that happened, recorded in the Rhythm.
It is not a fault, so it has no page here and no H-number.</p>${FAULT_FOOT}`, user);
  }
  return null;
}

// Downloads: every versioned file in the manifest at /downloads/<its name> and /paper/<its name>, plus
// short names for the newest: /downloads/heart-<template>.zip, /downloads/heart-templates.zip,
// /downloads/heart-core-rs.zip, /downloads/catalog.json and /paper.pdf.
async function downloadRoute(env, p) {
  if (!p.startsWith("/downloads/") && !p.startsWith("/paper")) return null;
  if (p.startsWith("/paper") && !SITE.showPaper) return null;
  const pub = await publishedOrNull(env);
  if (!pub) return problem(500, "internal-error", "Downloads are not available just now. Try again in a few minutes.", { "Retry-After": "120" });
  const { m, files } = pub;
  const exact = files.get(p.slice(1));
  if (exact) {
    return serveB2(env, exact, fileName(exact), exact.type === "application/pdf" ? "inline" : "attachment",
      exact.type === "application/json" ? { "Access-Control-Allow-Origin": "*" } : {});
  }
  const newest = m.releases[0];
  let mm;
  if (p === "/paper.pdf" && m.papers[0]) return serveB2(env, m.papers[0].file, "HEART-Embedded-Systems-Paper.pdf", "inline");
  if (!newest) return null;
  if (p === "/downloads/catalog.json") return serveB2(env, newest.catalog, "catalog.json", "inline", { "Access-Control-Allow-Origin": "*" });
  if (p === "/downloads/heart-templates.zip") return serveB2(env, newest.allTemplates, fileName(newest.allTemplates));
  if (p === "/downloads/heart-core-rs.zip" && m.core[0]) return serveB2(env, m.core[0].download, fileName(m.core[0].download));
  if ((mm = p.match(/^\/downloads\/heart-([a-z0-9-]+)\.zip$/))) {
    const t = newest.templates.find((x) => x.name === mm[1]);
    if (t) return serveB2(env, t.download, fileName(t.download));
  }
  return null;
}

// The logo and favicons, decoded once.
const assetCache = new Map();
// The Docker screenshots' README names its PNG files; the site serves the same pictures, made small, from docs/img.
const assetKey = (path) => { const m = path.match(/^\/experimentalDocker\/screenshots\/([A-Za-z0-9_-]+)\.png$/); return m ? `/docs/img/${m[1]}.webp` : path; };

// Big files kept in B2 (website/build.mjs, SITE.b2), at the same addresses as if they were in this Worker.
const inB2 = (path) => SITE.b2?.[assetKey(path).slice(1)] || null;
const siteFileNames = () => [...Object.keys(SITE.files), ...Object.keys(SITE.b2 || {})];
const hasFile = (path) => SITE.files[path] !== undefined || SITE.b2?.[path] !== undefined;
// A text file of the site: inline, or read from B2 (through Cloudflare's cache), then kept in this isolate for a while.
// null when B2 cannot be reached.
const textCache = new Map();
// A file kept in B2 as bytes, cached in this isolate like siteText; null when B2 cannot be reached.
const bytesCache = new Map();
async function b2Bytes(env, f) {
  const key = `${env.B2_BUCKET_NAME}/${f.sha1}`;
  if (bytesCache.has(key)) return bytesCache.get(key);
  const r = await serveB2(env, f, fileName(f), "inline");
  if (!r.ok) return null;
  const bytes = new Uint8Array(await r.arrayBuffer());
  if (bytesCache.size >= 100) bytesCache.delete(bytesCache.keys().next().value);
  bytesCache.set(key, bytes);
  return bytes;
}
async function siteText(env, path) {
  if (SITE.files[path] !== undefined) return SITE.files[path];
  const f = SITE.b2?.[path];
  return f ? b2Text(env, f) : null;
}
// A text file kept in B2 (f: {name, sha1, size}), through Cloudflare's cache and this isolate's; null when unreachable.
async function b2Text(env, f) {
  const key = `${env.B2_BUCKET_NAME}/${f.sha1}`;
  if (textCache.has(key)) return textCache.get(key);
  const r = await serveB2(env, f, fileName(f), "inline");
  if (!r.ok) return null;
  const text = await r.text();
  if (textCache.size >= 200) textCache.delete(textCache.keys().next().value);
  textCache.set(key, text);
  return text;
}
// A file of the site served as it is (a picture, a schema, a Markdown file with ?raw, source code), from B2.
function b2Asset(env, path, type) {
  const f = inB2(path);
  if (!f) return null;
  if (!type && path.endsWith(".md")) return null;                       // a document: shown as a page (docPage)
  const extra = f.type.startsWith("application/json") ? { "Access-Control-Allow-Origin": "*" } : {};
  return serveB2(env, f, f.name.split("/").pop(), "inline", { "Cache-Control": "public, max-age=86400", ...extra, ...(type ? { "Content-Type": type } : {}) });
}

function asset(path) {
  const a = SITE.assets?.[assetKey(path)];
  if (!a) return null;
  const key = assetKey(path);
  if (!assetCache.has(key)) assetCache.set(key, Uint8Array.from(atob(a.data), (c) => c.charCodeAt(0)));
  return new Response(assetCache.get(key), { headers: { "Content-Type": a.type, "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff" } });
}

// GET requests for the site. Returns a Response, or null to let the HEART Hub routes answer.
// Files are answered before anyone is looked up, so schema validators and downloads never touch the database.
/*DEMOS*/

async function siteRoute(request, env, p, url, getUser) {
  let m;
  const logo = asset(p);
  if (logo) return logo;
  const big = p.endsWith(".md") ? null : b2Asset(env, p, inB2(p)?.type.startsWith("image/") ? null : typeOf(p));
  if (big) return big;
  if (p === "/robots.txt") return staticResponse("User-agent: *\nDisallow: /device/\nDisallow: /account\nDisallow: /api/\nDisallow: /login\n", "text/plain; charset=utf-8");
  // A schema at its $id: /schemas/<v>/<name> is spec/<v>/schemas/<v>/<name>, so the 1.0 schemas come from the published
  // 1.0 (never changed); a schema version with no standard of its own is in the current one.
  if ((m = p.match(/^\/schemas\/((\d+\.\d+)\/[A-Za-z0-9_.-]+\.json)$/)) && (hasFile(`spec/${m[2]}/schemas/${m[1]}`) || hasFile(`spec/${CUR}/schemas/${m[1]}`))) {
    const s = hasFile(`spec/${m[2]}/schemas/${m[1]}`) ? `spec/${m[2]}/schemas/${m[1]}` : `spec/${CUR}/schemas/${m[1]}`;
    if (SITE.files[s] !== undefined) return staticResponse(SITE.files[s], "application/schema+json", { "Access-Control-Allow-Origin": "*" });
    return b2Asset(env, `/${s}`, "application/schema+json");
  }
  const download = await downloadRoute(env, p);
  if (download) return download;
  const file = p.slice(1);
  const isDoc = /^(spec|guides|docs|heart-api|heart-core-rs|heart-templates|heart-monitor|heart-rating|experimentalDocker|ownMonitorServer|iot-examples|[a-z][A-Za-z0-9]*Simulator)\/[A-Za-z0-9_./-]+$/.test(file) && !file.includes("..") && hasFile(file);
  if (isDoc && (!file.endsWith(".md") || url.searchParams.has("raw"))) {
    return SITE.files[file] !== undefined ? staticResponse(SITE.files[file], typeOf(file)) : b2Asset(env, p, typeOf(file));
  }

  // "Start here": the chooser between the three reading tracks.
  if (p === "/start") return new Response(null, { status: 303, headers: { Location: `/spec/${CUR}/HEART-Start-Here.md`, "Cache-Control": "public, max-age=3600" } });
  // The addresses from before the versions (/spec/<file>, /spec/<folder>/): the current version's, or 1.0's for what only
  // 1.0 has. 302, not 301: they follow the current version when it changes.
  if ((m = p.match(/^\/spec\/(?!\d+\.\d+(?:\/|$))([A-Za-z0-9_./-]+)$/)) && !m[1].includes("..")) {
    const rest = m[1], dir = rest.replace(/\/$/, "");
    const v = [CUR, ...OLDER].find((x) => hasFile(`spec/${x}/${rest}`) || siteFileNames().some((k) => k.startsWith(`spec/${x}/${dir}/`)));
    if (v) return new Response(null, { status: 302, headers: { Location: `/spec/${v}/${rest}${url.search}`, "Cache-Control": "public, max-age=3600" } });
  }
  // The HEART API's folder opens on its README, which links the manual, the recipes and the rest.
  if ((p === "/heart-api" || p === "/heart-api/") && hasFile("heart-api/README.md")) return new Response(null, { status: 303, headers: { Location: "/heart-api/README.md", "Cache-Control": "public, max-age=3600" } });

  const user = await getUser();
  if (p === "/") return homePage(env, user);
  if (p === "/docs" || p === "/docs/") return docsIndex(user);
  const track = [1, 2, 3].includes(Number(url.searchParams.get("track"))) ? Number(url.searchParams.get("track")) : 0;
  if (p === "/spec" || p === "/spec/" || p === "/guides") return specIndex(user, track, CUR);
  if ((m = p.match(/^\/spec\/(\d+\.\d+)\/?$/)) && SPECV.versions.includes(m[1])) return specIndex(user, track, m[1]);
  if (isDoc) return docPage(env, user, file);
  if (/^(spec|guides|heart-api)(\/[A-Za-z0-9_.-]+)+\/?$/.test(file) && !file.includes("..")) {
    const f = folderPage(user, file.replace(/\/$/, ""));
    if (f) return f;
  }
  { const m = p.match(/^\/monitor\/demos\/([a-z0-9-]+)\/ai$/); const d = m && DEMO_DEVICES.find((x) => x.slug === m[1]);
    if (d) return demoAi(env, user, d, Date.now(), url.searchParams.get("ask") === "1"); }
  if (p === "/monitor/demos" || p.startsWith("/monitor/demos/")) return demoRoute(user, p, Date.now(), env);
  if (p === "/downloads") return downloadsPage(env, user);
  if (p === "/problems") return problemsIndex(user);
  if ((m = p.match(/^\/problems\/(\d+\.\d+)$/)) && SPECV.versions.includes(m[1])) return problemsIndex(user, m[1]);
  if ((m = p.match(/^\/problems\/([a-z0-9-]+)$/))) return problemPage(user, m[1]);
  if (p === "/faults") return faultsIndex(user);
  if ((m = p.match(/^\/faults\/([A-Za-z0-9.-]+)$/))) return faultRoute(user, m[1].toLowerCase());
  if ((m = p.match(/^\/system-code(\/.*)?$/i))) return systemCodeRoute(user, m[1] || "");
  return null;
}
