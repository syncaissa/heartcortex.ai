// Template: heart/embeddedstandard/wasm-wat/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
// Assembles heart.wat into heart.wasm with the wabt package (npm install wabt),
// or set WABT_DIR to a folder whose node_modules holds it.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(process.env.WABT_DIR ? `${process.env.WABT_DIR}/` : import.meta.url);
const wabt = await require("wabt")();
const module = wabt.parseWat("heart.wat", readFileSync(new URL("heart.wat", import.meta.url), "utf8"));
module.validate();
writeFileSync(new URL("heart.wasm", import.meta.url), Buffer.from(module.toBinary({}).buffer));
console.error("built heart.wasm");
