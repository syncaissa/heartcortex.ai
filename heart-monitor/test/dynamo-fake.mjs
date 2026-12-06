// A small in-memory stand-in for Amazon DynamoDB, for tests, and the file-backed store of ownMonitorServer/.
// Template: heart/embeddedstandard/monitor-site/v1.2611
// SPDX-License-Identifier: Apache-2.0
//
// It answers the signed JSON requests the Worker sends, for the operations and expression syntax
// the Worker uses, and it is strict where DynamoDB is strict, so mistakes show up in tests:
//   - every attribute name in an expression must be a #placeholder (no reserved-word surprises)
//   - unused or missing #names and :values are errors
//   - index key attributes must be non-empty strings
//   - one transaction may not touch the same item twice
// TTL is not applied: the Worker must (and does) check expiry times itself.

const TABLES = (prefix) => ({
  [`${prefix}user`]: { indexes: { "by-user": ["user_id", "sk"] } },
  [`${prefix}monitor`]: { indexes: { "by-owner": ["owner", "pk"] } },
});

class DdbError extends Error {
  constructor(type, message, extra = {}) { super(message); this.type = type; this.extra = extra; }
}
const validation = (m) => new DdbError("ValidationException", m);

function fromAttr(a) {
  const [t, v] = Object.entries(a)[0];
  if (t === "S") return v;
  if (t === "N") return Number(v);
  if (t === "BOOL") return v;
  if (t === "NULL") return null;
  if (t === "L") return v.map(fromAttr);
  if (t === "M") return fromItem(v);
  throw validation(`type ${t} not supported by the fake`);
}
const fromItem = (o) => Object.fromEntries(Object.entries(o || {}).map(([k, v]) => [k, fromAttr(v)]));
function toAttr(v) {
  if (v === null) return { NULL: true };
  if (typeof v === "string") return { S: v };
  if (typeof v === "number") return { N: String(v) };
  if (typeof v === "boolean") return { BOOL: v };
  if (Array.isArray(v)) return { L: v.map(toAttr) };
  return { M: toItem(v) };
}
const toItem = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, toAttr(v)]));

// ---------------------------------------------------------------- expressions

function tokenize(s) {
  const out = [];
  const re = /\s*(#[A-Za-z0-9_]+|:[A-Za-z0-9_]+|<>|<=|>=|[=<>(),+\-]|[A-Za-z_][A-Za-z0-9_]*)/y;
  let m;
  re.lastIndex = 0;
  while (re.lastIndex < s.length) {
    if (/^\s*$/.test(s.slice(re.lastIndex))) break;
    m = re.exec(s);
    if (!m) throw validation(`cannot parse expression near: ${s.slice(re.lastIndex)}`);
    out.push(m[1]);
  }
  return out;
}

class Parser {
  constructor(text, names, values, used) { this.t = tokenize(text); this.i = 0; this.names = names; this.values = values; this.used = used; }
  peek() { return this.t[this.i]; }
  next() { return this.t[this.i++]; }
  eat(x) { if (this.peek() !== x) throw validation(`expected ${x}, got ${this.peek()}`); this.i++; }
  kw(x) { return typeof this.peek() === "string" && this.peek().toUpperCase() === x; }
  path() {
    const tok = this.next();
    if (!tok || !tok.startsWith("#")) throw validation(`attribute names must be #placeholders, got ${tok}`);
    if (!(tok in this.names)) throw validation(`no ExpressionAttributeNames entry for ${tok}`);
    this.used.add(tok);
    return this.names[tok];
  }
  value() {
    const tok = this.next();
    if (!(tok in this.values)) throw validation(`no ExpressionAttributeValues entry for ${tok}`);
    this.used.add(tok);
    return this.values[tok];
  }
  // condition grammar -> function(item) => boolean
  or() { let l = this.and(); while (this.kw("OR")) { this.next(); const a = l, b = this.and(); l = (it) => a(it) || b(it); } return l; }
  and() { let l = this.not(); while (this.kw("AND")) { this.next(); const a = l, b = this.not(); l = (it) => a(it) && b(it); } return l; }
  not() { if (this.kw("NOT")) { this.next(); const a = this.not(); return (it) => !a(it); } return this.primary(); }
  primary() {
    if (this.peek() === "(") { this.next(); const e = this.or(); this.eat(")"); return e; }
    const fn = this.peek();
    if (fn === "attribute_exists" || fn === "attribute_not_exists") {
      this.next(); this.eat("("); const p = this.path(); this.eat(")");
      return fn === "attribute_exists" ? (it) => it[p] !== undefined : (it) => it[p] === undefined;
    }
    if (fn === "begins_with") {
      this.next(); this.eat("("); const p = this.path(); this.eat(","); const v = this.value(); this.eat(")");
      return (it) => typeof it[p] === "string" && it[p].startsWith(v);
    }
    const a = this.operand();
    if (this.kw("BETWEEN")) {
      this.next(); const lo = this.operand(); if (!this.kw("AND")) throw validation("BETWEEN needs AND"); this.next(); const hi = this.operand();
      return (it) => { const x = a(it), l = lo(it), h = hi(it); return x !== undefined && typeof x === typeof l && x >= l && x <= h; };
    }
    const op = this.next(), b = this.operand();
    const cmp = { "=": (x, y) => x === y, "<>": (x, y) => x !== y, "<": (x, y) => x < y, "<=": (x, y) => x <= y, ">": (x, y) => x > y, ">=": (x, y) => x >= y }[op];
    if (!cmp) throw validation(`unknown comparison ${op}`);
    return (it) => {
      const x = a(it), y = b(it);
      if (x === undefined || y === undefined) return false;
      if (op !== "=" && op !== "<>" && typeof x !== typeof y) throw validation(`cannot compare ${typeof x} with ${typeof y}`);
      return cmp(x, y);
    };
  }
  operand() {
    if (this.peek()?.startsWith(":")) { const v = this.value(); return () => v; }
    const p = this.path();
    return (it) => it[p];
  }
  // update grammar
  update() {
    const actions = [];
    while (this.peek()) {
      const clause = this.next().toUpperCase();
      do {
        if (this.peek() === ",") this.next();
        if (clause === "SET") {
          const p = this.path(); this.eat("="); const e = this.setValue();
          actions.push((it) => { const v = e(it); if (v === undefined) throw validation(`SET ${p}: an operand is missing`); it[p] = v; });
        } else if (clause === "REMOVE") {
          const p = this.path(); actions.push((it) => { delete it[p]; });
        } else if (clause === "ADD") {
          const p = this.path(); const v = this.value();
          if (typeof v !== "number") throw validation("ADD needs a number");
          actions.push((it) => { if (it[p] !== undefined && typeof it[p] !== "number") throw validation(`ADD to non-number ${p}`); it[p] = (it[p] ?? 0) + v; });
        } else throw validation(`unknown update clause ${clause}`);
      } while (this.peek() === ",");
    }
    return actions;
  }
  setValue() {
    const term = () => {
      if (this.peek() === "if_not_exists") {
        this.next(); this.eat("("); const p = this.path(); this.eat(","); const v = this.value(); this.eat(")");
        return (it) => (it[p] !== undefined ? it[p] : v);
      }
      return this.operand();
    };
    const a = term();
    if (this.peek() === "+" || this.peek() === "-") {
      const op = this.next(), b = term();
      return (it) => {
        const x = a(it), y = b(it);
        if (typeof x !== "number" || typeof y !== "number") throw validation("arithmetic on a non-number");
        return op === "+" ? x + y : x - y;
      };
    }
    return a;
  }
  done() { if (this.i !== this.t.length) throw validation(`unexpected ${this.peek()}`); }
}

function compile(p) {
  const names = p.ExpressionAttributeNames || {}, values = fromItem(p.ExpressionAttributeValues), used = new Set();
  if (p.ExpressionAttributeValues && !Object.keys(p.ExpressionAttributeValues).length) throw validation("ExpressionAttributeValues must not be empty");
  const parse = (text, kind) => { if (!text) return null; const ps = new Parser(text, names, values, used); const r = kind === "update" ? ps.update() : ps.or(); ps.done(); return r; };
  const out = { cond: parse(p.ConditionExpression), key: parse(p.KeyConditionExpression), filter: parse(p.FilterExpression), update: parse(p.UpdateExpression, "update") };
  for (const k of [...Object.keys(names), ...Object.keys(values)]) if (!used.has(k)) throw validation(`unused in expressions: ${k}`);
  return out;
}

// ---------------------------------------------------------------- the store

export function fakeDynamo({ prefix = "heartaispec-" } = {}) {
  const defs = TABLES(prefix);
  const data = Object.fromEntries(Object.keys(defs).map((t) => [t, new Map()]));
  const calls = {};

  const table = (name) => { if (!data[name]) throw new DdbError("ResourceNotFoundException", `Requested resource not found: ${name}`); return data[name]; };
  const keyOf = (k) => {
    if (typeof k.pk !== "string" || typeof k.sk !== "string" || !k.pk || !k.sk || Object.keys(k).length !== 2) throw validation("the key must be exactly pk and sk, non-empty strings");
    return `${k.pk}\u0000${k.sk}`;
  };
  const checkItem = (name, it) => {
    keyOf({ pk: it.pk, sk: it.sk });
    for (const [, [h, r]] of Object.entries(defs[name].indexes)) {
      for (const a of [h, r]) if (it[a] !== undefined && (typeof it[a] !== "string" || it[a] === "")) throw validation(`index key ${a} must be a non-empty string`);
    }
    if (JSON.stringify(it).length > 400 * 1024) throw validation("item too large");
  };
  const clone = (x) => (x === undefined ? undefined : structuredClone(x));
  const condFail = () => new DdbError("ConditionalCheckFailedException", "The conditional request failed");

  // Each returns a function that applies the change, after checking the condition.
  function plan(op, p) {
    const name = p.TableName, t = table(name), e = compile(p);
    if (op === "Put") {
      const item = fromItem(p.Item); checkItem(name, item);
      const k = keyOf({ pk: item.pk, sk: item.sk });
      return { k: `${name}/${k}`, ok: !e.cond || e.cond(t.get(k) || {}), apply: () => { t.set(k, item); return {}; } };
    }
    const key = fromItem(p.Key), k = keyOf(key), cur = t.get(k);
    if (op === "Delete") return { k: `${name}/${k}`, ok: !e.cond || e.cond(cur || {}), apply: () => { t.delete(k); return {}; } };
    if (op === "ConditionCheck") return { k: `${name}/${k}`, ok: e.cond(cur || {}), apply: () => ({}) };
    if (op === "Update") {
      return {
        k: `${name}/${k}`, ok: !e.cond || e.cond(cur || {}),
        apply: () => {
          const it = clone(cur) || { ...key };
          for (const a of e.update) a(it);
          if (it.pk !== key.pk || it.sk !== key.sk) throw validation("cannot update key attributes");
          checkItem(name, it); t.set(k, it); return { Attributes: toItem(it) };
        },
      };
    }
    throw validation(`unknown op ${op}`);
  }

  function run(op, p) {
    calls[op] = (calls[op] || 0) + 1;
    if (op === "GetItem") { const it = table(p.TableName).get(keyOf(fromItem(p.Key))); return it ? { Item: toItem(it) } : {}; }
    if (["PutItem", "UpdateItem", "DeleteItem"].includes(op)) {
      const x = plan(op.replace("Item", ""), p);
      if (!x.ok) throw condFail();
      const r = x.apply();
      return op === "UpdateItem" && p.ReturnValues === "ALL_NEW" ? r : {};
    }
    if (op === "Query" || op === "Scan") {
      const t = table(p.TableName), e = compile(p);
      let rows = [...t.values()], sortKey = "sk";
      if (p.IndexName) {
        const ix = defs[p.TableName].indexes[p.IndexName];
        if (!ix) throw validation(`no index ${p.IndexName}`);
        rows = rows.filter((it) => typeof it[ix[0]] === "string" && typeof it[ix[1]] === "string");
        sortKey = ix[1];
      }
      if (op === "Query") { if (!e.key) throw validation("Query needs KeyConditionExpression"); rows = rows.filter(e.key); }
      if (e.filter) rows = rows.filter(e.filter);
      rows.sort((a, b) => (a[sortKey] < b[sortKey] ? -1 : a[sortKey] > b[sortKey] ? 1 : 0));
      if (p.ScanIndexForward === false) rows.reverse();
      return { Items: rows.map((it) => toItem(it)), Count: rows.length };
    }
    if (op === "TransactWriteItems") {
      const items = p.TransactItems || [];
      if (!items.length || items.length > 100) throw validation("1 to 100 items");
      const plans = items.map((x) => { const [k, v] = Object.entries(x)[0]; return plan(k, v); });
      if (new Set(plans.map((x) => x.k)).size !== plans.length) throw validation("Transaction request cannot include multiple operations on one item");
      if (plans.some((x) => !x.ok)) {
        throw new DdbError("TransactionCanceledException", "Transaction cancelled", { CancellationReasons: plans.map((x) => ({ Code: x.ok ? "None" : "ConditionalCheckFailed" })) });
      }
      for (const x of plans) x.apply();
      return {};
    }
    throw validation(`operation ${op} not supported by the fake`);
  }

  async function handle(request) {
    const target = request.headers.get("X-Amz-Target") || "";
    const auth = request.headers.get("Authorization") || "";
    if (!auth.startsWith("AWS4-HMAC-SHA256 Credential=") || !request.headers.get("X-Amz-Date")) {
      return new Response(JSON.stringify({ __type: "com.amazon.coral.service#MissingAuthenticationTokenException", message: "not signed" }), { status: 400 });
    }
    try {
      const out = run(target.replace("DynamoDB_20120810.", ""), JSON.parse(await request.text()));
      return new Response(JSON.stringify(out), { status: 200, headers: { "Content-Type": "application/x-amz-json-1.0" } });
    } catch (e) {
      if (!(e instanceof DdbError)) throw e;
      return new Response(JSON.stringify({ __type: `com.amazonaws.dynamodb.v20120810#${e.type}`, message: e.message, ...e.extra }), { status: 400 });
    }
  }

  // For tests: look at the stored rows directly.
  const rows = (suffix) => [...data[`${prefix}${suffix}`].values()];
  // For a self-hosted site (ownMonitorServer/): every table as plain JSON, and back again.
  const snapshot = () => Object.fromEntries(Object.entries(data).map(([t, m]) => [t, [...m.entries()]]));
  const restore = (snap) => {
    for (const [t, entries] of Object.entries(snap || {})) if (data[t]) data[t] = new Map(entries);
  };
  return { handle, rows, calls, snapshot, restore };
}

// Sends the Worker's DynamoDB requests to the fake, and Turnstile checks to a stand-in that
// accepts the answer "human-ok". Everything else goes to the real fetch.
export function installFakeFetch(endpoint, dynamo) {
  const real = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const req = input instanceof Request ? input : new Request(input, init);
    if (req.url.startsWith(endpoint)) return dynamo.handle(req);
    if (req.url === "https://challenges.cloudflare.com/turnstile/v0/siteverify") {
      const f = new URLSearchParams(await req.text());
      return new Response(JSON.stringify({ success: f.get("secret") === "test-turnstile-secret" && f.get("response") === "human-ok" }));
    }
    return real(input, init);
  };
}
