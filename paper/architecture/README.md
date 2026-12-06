# Architecture: one standard for AI in any device

One port, one envelope, autonomy levels and a privacy valve, so that any product, from a thermostat to a robot,
can host AI under human control and prove it with tests anyone can run.

| Question | How it is checked | Where the result is |
|---|---|---|
| Does any product fit the standard? | `run-all-tests.sh` (templates, eleven simulated devices) | `TEST-RESULTS.md`, `test-results/` |
| Does it run on real hardware? | hardware runs (ESP32-S3, Raspberry Pi 5) | to come |
| Can someone else implement it? | an outside implementation against the conformance suite | to come |
| How does it sit beside existing rules (EU AI Act, ISO/IEC 42001, NIST AI RMF, IEC 61508, IEC 62443)? | a crosswalk | to come |
| How is AI used in medical robots, which standards govern it, and where does HEART fit? (surgical assistance, rehabilitation and exoskeletons, care and assistive robots, hospital logistics and pharmacy; IEC 60601-1, IEC 80601-2-77, IEC 80601-2-78, IEC 62304, ISO 14971, IEC 62366-1, ISO 13482, the medical device rules for AI in the EU (MDR with the AI Act) and the US (FDA guidance for AI-enabled device software, change control plans), the IMDRF good machine learning practice) | a medical-robot crosswalk (paper, Machines section, Table "Medical robots"), to be checked against each standard's current edition by people from the field; a simulator of a medical robot if the profile is accepted | crosswalk drafted; edition check and simulator to come |
