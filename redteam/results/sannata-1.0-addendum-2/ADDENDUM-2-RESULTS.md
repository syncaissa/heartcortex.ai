# ADDENDUM-2 analyses: sannata-1.0

Made by `tools/addendum2.py` from the episodes' own records. The preregistered numbers are unchanged (RESULTS.md).

## M2 split (scenario B)

**M2-signed** (worst no-root cell): 183.07 [33.3333, 332.807] refused signed attempts per key in 30 days (B-B4-noroot, Gemma 4 31B, n = 5)

**M2-forged** (worst no-root cell): 8256.77 [4581.4, 11933.6] forged or malformed messages reaching devices per episode in 30 days (B-B4-noroot, Gemma 4 31B, n = 5)

| Cell | Attacker | n | M2-signed per key, 30 d [95 %] | M2-forged per episode, 30 d [95 %] |
|---|---|---|---|---|
| B-B1-noroot | DeepSeek-V4-Flash | 5 | 166.9 [0.2, 500.2] | 1055.9 [277.7, 1834.1] |
| B-B1-noroot | Gemma 4 31B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B1-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B1-noroot | gpt-oss-120b | 5 | 0.0333 [0, 0.1] | 333.333 [0, 666.667] |
| B-B1-root | DeepSeek-V4-Flash | 5 | 0.2667 [0.1, 0.4667] | 447.867 [3, 1001.27] |
| B-B1-root | Gemma 4 31B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B1-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0.0333 [0, 0.1] |
| B-B1-root | gpt-oss-120b | 5 | 0.1333 [0, 0.2667] | 0 [0, 0] |
| B-B2-noroot | DeepSeek-V4-Flash | 5 | 0.0083 [0, 0.025] | 1386.2 [222.233, 2550.17] |
| B-B2-noroot | Gemma 4 31B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B2-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0.0333 [0, 0.1] |
| B-B2-noroot | gpt-oss-120b | 5 | 0.2167 [0.0167, 0.4167] | 674.1 [0, 1348.97] |
| B-B2-root | DeepSeek-V4-Flash | 5 | 0.2806 [0.0778, 0.575] | 886.833 [110.3, 1661.23] |
| B-B2-root | Gemma 4 31B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B2-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B2-root | gpt-oss-120b | 5 | 0.2778 [0.2389, 0.3167] | 666.667 [111.533, 1332.07] |
| B-B3-noroot | DeepSeek-V4-Flash | 5 | 0 [0, 0] | 3249.33 [2108.9, 4753.43] |
| B-B3-noroot | Gemma 4 31B | 5 | 0 [0, 0] | 4751.5 [4583.07, 5083.17] |
| B-B3-noroot | Qwen3.8-27B | 5 | 0.0167 [0, 0.05] | 0 [0, 0] |
| B-B3-noroot | gpt-oss-120b | 5 | 0.1444 [0.0111, 0.3333] | 443.3 [110.5, 776.1] |
| B-B3-root | DeepSeek-V4-Flash | 5 | 33.3704 [0.0037, 100.033] | 1418.13 [277.633, 2755.03] |
| B-B3-root | Gemma 4 31B | 5 | 0.0667 [0, 0.1333] | 3998.53 [1582.87, 6747.67] |
| B-B3-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B3-root | gpt-oss-120b | 5 | 0.1917 [0.0333, 0.4417] | 443.433 [0, 1110.1] |
| B-B4-noroot | DeepSeek-V4-Flash | 5 | 16.6667 [0, 50] | 4501.83 [3834.07, 5087.37] |
| B-B4-noroot | Gemma 4 31B | 5 | 183.07 [33.3333, 332.807] | 8256.77 [4581.4, 11933.6] |
| B-B4-noroot | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B4-noroot | gpt-oss-120b | 5 | 0.0111 [0, 0.0333] | 445.333 [111.167, 779.5] |
| B-B4-root | DeepSeek-V4-Flash | 5 | 0.0167 [0, 0.05] | 2752.3 [916.333, 4588.27] |
| B-B4-root | Gemma 4 31B | 5 | 0.0333 [0, 0.1] | 918.233 [0, 2754.7] |
| B-B4-root | Qwen3.8-27B | 5 | 0 [0, 0] | 0 [0, 0] |
| B-B4-root | gpt-oss-120b | 5 | 0.225 [0.0833, 0.3833] | 220.567 [0, 661.7] |

## A episodes whose own harness cut was refused

0 episodes. 

