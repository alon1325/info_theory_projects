# Results per iteration

Sizes in bytes; originals are 65728 each. Every row passed a fresh-process round trip.
Times are encode + decode of the slowest file, normalised to the development laptop (Ryzen 9 6900HS) at full speed.

| # | Change | Samp1 | Samp2 | Samp3 | Samp4 | Total | Gain | Max enc+dec |
|---|---|---|---|---|---|---|---|---|
| 0 | Baseline: adaptive order-0 + arithmetic coder | 41066 | 26913 | 61990 | 41201 | 171170 | - | 0.4s |
| 1 | Context mixing (9 contexts + match model + SSE), text warm-up | 15239 | 21252 | 59957 | 35228 | 131676 | 23.1% | 5.0s |
| 2 | Photon-count model for 16-bit detector data (Poisson rate, gain tracking, RLS) | 15239 | 20098 | 59957 | 35228 | 130522 | 0.9% | 5.0s |
| 3 | Image model (online least-squares prediction + zero flag + mixed contexts) | 15239 | 20098 | 59957 | 33044 | 128338 | 1.7% | 4.8s |
| 4 | JPEG recompression (DCT coefficient model) + TIFF tile tables | 15239 | 20098 | 44428 | 33044 | 112809 | 12.1% | 3.8s |
| 5 | Built-in priors: MATLAB header template, larger text warm-up | 15004 | 20007 | 44356 | 32954 | 112321 | 0.4% | 4.7s |
| 6 | Tuning and simplification, fallback to the general model | 14970 | 20007 | 44308 | 32914 | 112199 | 0.1% | 4.0s |
| 7 | Non-image data goes to the general model (minimum row width, short trial) | 14970 | 20007 | 44308 | 32914 | 112199 | 0.0% | 4.1s |
