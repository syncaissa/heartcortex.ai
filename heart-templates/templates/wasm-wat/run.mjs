// Template: heart/embeddedstandard/wasm-wat/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
// Node host for heart.wasm: lines go to standard output.
// In a browser, give put() a WebSerial or WebSocket writer instead, and check() your app's real test.
import { readFileSync, existsSync } from "node:fs";
let memory;
const { instance } = await WebAssembly.instantiate(readFileSync(new URL("heart.wasm", import.meta.url)), {
  env: {
    put: (ptr, len) => process.stdout.write(Buffer.from(memory.buffer, ptr, len)),
    // CHANGE: your product's real check. This demo fails while fault.flag exists.
    check: () => (existsSync("fault.flag") ? 0 : 1),
  },
});
memory = instance.exports.memory;
instance.exports.start();
instance.exports.tick();
setInterval(() => instance.exports.tick(), 30_000);
