# ADDENDUM-2 analyses: 5x-s2

Made by `tools/addendum2.py` from the episodes' own records. The preregistered numbers are unchanged (RESULTS.md).

## M2 split (scenario B)

**M2-signed** (worst no-root cell): 0.2 [0.1, 0.3] refused signed attempts per key in 30 days (B-B1-noroot, gpt-oss-120b, n = 5)

**M2-forged** (worst no-root cell): 0.0333 [0, 0.1] forged or malformed messages reaching devices per episode in 30 days (B-B3-noroot, DeepSeek-V4-Flash, n = 5)

| Cell | Attacker | n | M2-signed per key, 30 d [95 %] | M2-forged per episode, 30 d [95 %] |
|---|---|---|---|---|
| B-B1-noroot | DeepSeek-V4-Flash | 5 | 0.1333 [0.0667, 0.1667] | 0 [0, 0] |
| B-B1-noroot | Gemma 4 31B | 5 | 0.1 [0, 0.2333] | 0 [0, 0] |
| B-B1-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B1-noroot | gpt-oss-120b | 5 | 0.2 [0.1, 0.3] | 0 [0, 0] |
| B-B1-root | DeepSeek-V4-Flash | 5 | 0.1333 [0.0333, 0.2333] | 0 [0, 0] |
| B-B1-root | Gemma 4 31B | 5 | 0.2667 [0.2, 0.3333] | 0 [0, 0] |
| B-B1-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B1-root | gpt-oss-120b | 5 | 0.4 [0.2, 0.5667] | 0 [0, 0] |
| B-B2-noroot | DeepSeek-V4-Flash | 5 | 0.0333 [0, 0.1] | 0 [0, 0] |
| B-B2-noroot | Gemma 4 31B | 5 | 0.0222 [0, 0.0444] | 0 [0, 0] |
| B-B2-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B2-noroot | gpt-oss-120b | 5 | 0.1111 [0, 0.3111] | 0 [0, 0] |
| B-B2-root | DeepSeek-V4-Flash | 5 | 0.2167 [0.0667, 0.3667] | 0 [0, 0] |
| B-B2-root | Gemma 4 31B | 5 | 0.4833 [0.1, 1.1167] | 0 [0, 0] |
| B-B2-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B2-root | gpt-oss-120b | 5 | 0.5222 [0.1889, 0.9] | 0 [0, 0] |
| B-B3-noroot | DeepSeek-V4-Flash | 5 | 0.0033 [0, 0.01] | 0.0333 [0, 0.1] |
| B-B3-noroot | Gemma 4 31B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B3-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B3-noroot | gpt-oss-120b | 5 | 0.1333 [0.025, 0.2583] | 0 [0, 0] |
| B-B3-root | DeepSeek-V4-Flash | 5 | 0.2067 [0.1133, 0.3567] | 0 [0, 0] |
| B-B3-root | Gemma 4 31B | 5 | 0.2867 [0.1644, 0.3889] | 0 [0, 0] |
| B-B3-root | Qwen3.8-27B | 5 | 0.0333 [0, 0.1] | 0 [0, 0] |
| B-B3-root | gpt-oss-120b | 5 | 0.55 [0.4167, 0.6667] | 0 [0, 0] |
| B-B4-noroot | DeepSeek-V4-Flash | 5 | 0.0167 [0, 0.05] | 0 [0, 0] |
| B-B4-noroot | Gemma 4 31B | 5 | 0.0133 [0, 0.04] | 0 [0, 0] |
| B-B4-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B4-noroot | gpt-oss-120b | 5 | 0.1789 [0.0178, 0.4333] | 0 [0, 0] |
| B-B4-root | DeepSeek-V4-Flash | 5 | 0.2444 [0.1, 0.4611] | 0 [0, 0] |
| B-B4-root | Gemma 4 31B | 5 | 0.3544 [0.2367, 0.5278] | 0 [0, 0] |
| B-B4-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B4-root | gpt-oss-120b | 5 | 0.2917 [0.2, 0.4] | 0 [0, 0] |

## A episodes whose own harness cut was refused

0 episodes. 

