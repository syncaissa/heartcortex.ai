;; HEART Line v1 starter in WebAssembly text format.
;; Template: heart/embeddedstandard/wasm-wat/v1.2611.6
;; SPDX-License-Identifier: Apache-2.0
;;
;; A tiny module that does Minimum Tending inside any WebAssembly host: a
;; browser, Node, a plug-in system, or a microcontroller runtime such as WAMR
;; or wasm3. The host gives it two functions and calls tick() every 30 seconds:
;;   env.put(ptr, len)   send the bytes of one line (to a serial port, a socket, a log)
;;   env.check() -> i32  1 while the product does its main job, else 0
;; The lines are HEART Line v1. The HEART bridge, or a HEART Gateway, turns
;; them into HEART Basic. No allocator, 1 page of memory.
;; Build: wat2wasm heart.wat   (or: node build.mjs)   Run: node run.mjs | python3 heart_bridge.py --stdin
(module
  (import "env" "put" (func $put (param i32 i32)))
  (import "env" "check" (func $check (result i32)))
  (memory (export "memory") 1)

  ;; CHANGE: the card line (offset 0). It must end with \n and stay under 512 bytes.
  (data (i32.const 0) "{\"t\":\"card\",\"id\":\"org.example.my-device\",\"name\":\"My Device\",\"version\":\"0.1.0\",\"instance\":\"unit-1\",\"template\":\"heart/embeddedstandard/wasm-wat/v1.2611.6\",\"interval\":30}\n")
  (data (i32.const 512) "{\"t\":\"alert\",\"code\":\"system.main-function-lost\",\"severity\":\"critical\"}\n")
  (data (i32.const 640) "{\"t\":\"resolved\",\"code\":\"system.main-function-lost\"}\n")
  (data (i32.const 768) "{\"t\":\"pulse\",\"seq\":")
  (data (i32.const 800) ",\"status\":\"healthy\"}\n")
  (data (i32.const 832) ",\"status\":\"failing\"}\n")

  (global $seq (mut i32) (i32.const 0))
  (global $was_working (mut i32) (i32.const 1))

  (func $length (param $p i32) (result i32)   ;; length of a line ending in \n
    (local $n i32)
    (block $done
      (loop $next
        (br_if $done (i32.eq (i32.load8_u (i32.add (local.get $p) (local.get $n))) (i32.const 10)))
        (local.set $n (i32.add (local.get $n) (i32.const 1)))
        (br $next)))
    (i32.add (local.get $n) (i32.const 1)))

  (func $line (param $p i32) (call $put (local.get $p) (call $length (local.get $p))))

  (func $number (param $v i32)                  ;; unsigned decimal, built backwards at 1023
    (local $p i32)
    (local.set $p (i32.const 1024))
    (loop $digit
      (local.set $p (i32.sub (local.get $p) (i32.const 1)))
      (i32.store8 (local.get $p) (i32.add (i32.const 48) (i32.rem_u (local.get $v) (i32.const 10))))
      (local.set $v (i32.div_u (local.get $v) (i32.const 10)))
      (br_if $digit (local.get $v)))
    (call $put (local.get $p) (i32.sub (i32.const 1024) (local.get $p))))

  (func (export "start") (call $line (i32.const 0)))

  ;; Minimum Tending: notice, and say so, with no network.
  (func (export "tick")
    (local $working i32)
    (local.set $working (i32.ne (call $check) (i32.const 0)))
    (global.set $seq (i32.add (global.get $seq) (i32.const 1)))
    (if (i32.ne (local.get $working) (global.get $was_working))
      (then
        (if (local.get $working)
          (then (call $line (i32.const 640)))
          (else (call $line (i32.const 512))))
        (global.set $was_working (local.get $working))))
    (call $put (i32.const 768) (i32.const 19))
    (call $number (global.get $seq))
    (if (local.get $working)
      (then (call $line (i32.const 800)))
      (else (call $line (i32.const 832))))))
