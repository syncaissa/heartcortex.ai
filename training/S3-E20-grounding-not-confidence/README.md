# S3-E20: Grounding, Not Confidence

You'll play the model and hand the HEART Core an invented value, rerun the standard's model-free recall trial, and
turn the pump skid's Modbus registers into capabilities you can preview without sending anything.

| Example | What you'll see |
|---|---|
| [ex1-where-did-45-come-from](ex1-where-did-45-come-from/) | "A bit more flow please" and a model's 45, claimed as `stated`: the Core asks "What value do you want for litresPerMin?" and logs `security.model.ungrounded`. The same Intent goes on when 45 was really said; an invented target is `security.model.invented`; 150 is refused by the schema |
| [ex2-recall-trial-no-model](ex2-recall-trial-no-model/) | The spec's own trial: 219 targets, 86% first choice, 94% in the shortlist, 2 of 3 unanswerable rejected, and every miss. Then the scores inside one request: the poem's 0.289 is a tie, not a probability |
| [ex3-pump-skid-definition](ex3-pump-skid-definition/) | Register 0 = 1234 becomes 123.4 cm; "set flow 45" previews as Modbus function 6, register 20, not sent; 150, a low tank and a smuggled G-code line are refused; an unsafe definition is refused when it loads |

All three need only Python 3 and the files in this repository. They use no model and no network, start nothing in
the background, and only read files. The scripts are teaching copies of the reference Core's checks
(`heart-core-rs/crates/heart-core/src/serve.rs`, `custom.rs`, `schema.rs`), in Python with the standard library.
