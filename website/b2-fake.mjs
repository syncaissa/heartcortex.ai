// A stand-in for Backblaze B2, for tests: sign-in and private downloads by file name, from memory.
// SPDX-License-Identifier: Apache-2.0
export const B2_TEST = { B2_KEY_ID: "b2-test-key-id", B2_APP_KEY: "b2-test-app-key" };
const DOWNLOAD = "https://f000.backblazeb2.test";

export function installFakeB2() {
  const buckets = new Map();                             // bucket -> Map(name -> { data, type })
  const calls = { authorize: 0, download: 0 };
  const real = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const req = input instanceof Request ? input : new Request(input, init);
    if (req.url === "https://api.backblazeb2.com/b2api/v2/b2_authorize_account") {
      calls.authorize++;
      const ok = req.headers.get("Authorization") === `Basic ${btoa(`${B2_TEST.B2_KEY_ID}:${B2_TEST.B2_APP_KEY}`)}`;
      return ok ? Response.json({ downloadUrl: DOWNLOAD, authorizationToken: "b2-test-token", apiUrl: "https://api000.backblazeb2.test" })
        : Response.json({ code: "unauthorized" }, { status: 401 });
    }
    if (req.url.startsWith(`${DOWNLOAD}/file/`)) {
      calls.download++;
      if (req.headers.get("Authorization") !== "b2-test-token") return Response.json({ code: "unauthorized" }, { status: 401 });
      const [bucket, ...rest] = new URL(req.url).pathname.slice("/file/".length).split("/").map(decodeURIComponent);
      const f = buckets.get(bucket)?.get(rest.join("/"));
      return f ? new Response(f.data, { headers: { "Content-Type": f.type } }) : Response.json({ code: "not_found" }, { status: 404 });
    }
    return real(input, init);
  };
  return {
    calls,
    put(bucket, file) { if (!buckets.has(bucket)) buckets.set(bucket, new Map()); buckets.get(bucket).set(file.name, file); },
    has(bucket, name) { return buckets.get(bucket)?.has(name) || false; },
  };
}
