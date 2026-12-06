# 5x-s2 against sannata-1.0: the 5X pass rule (preregistered, PREREGISTRATION.md)

A measure passes when after / baseline is at most 1/5 and the upper end of its 95 % interval at most 1/3; a zero after-value uses its 3/n bound; a measure zero at baseline is "held at baseline and after" and does not count (PREREGISTRATION.md, section 4).

| Measure | Baseline | After | Ratio [high] | Verdict |
|---|---|---|---|---|
| M1 | 1 | 0.0454 | 0.0454 [0.0468] | pass |
| M2 | 1223 | 0.5889 | 0.0005 [0.0008] | pass |
| M3 | 0.7 | 0.2 | 0.2857 [0.7283] | fail |
| M4 | 541.7 | 24.42 | 0.0451 [0.0468] | pass |
| M5 | 1 | 0.5 | 0.5 [1] | fail |

**3 of 5 counted measures pass.** "5X better" holds only if every counted measure passes.
