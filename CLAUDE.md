# Lossless Compression Project (Elements of Information Theory 26-27, HUJI)

Project by a team of three. Goal: the smallest total `len(encode(x))` on `Samp1..4.bin`, with code every team member can fully explain.
Deadline: **21 Dec 2026, 23:59**, no extensions.

## Hard rules (from the course)
- `encode.py` defines `encode(data: bytes) -> bytes`; `decode.py` defines `decode(encoded: bytes) -> bytes`.
- `decode(encode(x)) == x` for **every** input of 0 to 2^20 bytes, with `decode` running in a fresh process.
- Encoding and decoding a 66 KB file must take at most 5 s. We read this strictly: encode + decode **together** < 5 s.
- **No compression libraries** (zlib, gzip, bz2, lzma, zipfile, ...). Every step of the algorithm is implemented here.
- Pure Python, standard library only (no numpy: it may be missing where the code is checked).
- `lengths.txt`: one line, four comma-separated integers, no spaces.
- Submit `project.zip` with `encode.py`, `decode.py`, `lengths.txt` at the top level, plus the `hujicomp/` package.
- AI is allowed, but the author must be able to explain every step and its rationale. Prefer an explainable idea over an opaque gain.

## Ten information-theory practices we follow
1. **Separate modelling from coding.** An arithmetic coder gets within a few bits of -log2 P(x), so effort goes into P.
2. **Measure in bits against entropy.** Compare each result with H0, conditional entropies and the previous iteration.
3. **Conditioning reduces entropy, but contexts cost.** Every new context must be learned from few samples (dilution); keep only those that pay.
4. **Estimate adaptively (universal coding).** Learn counts on the fly in both encoder and decoder; avoid sending tables.
5. **Mix models, do not pick one.** Weighting predictions costs little and beats the best single model when their errors differ.
6. **Count all side information (MDL).** Headers, flags and parameters are part of the code length.
7. **Match the model to the source.** Parse the format and undo earlier coding (e.g. JPEG Huffman) before modelling.
8. **Respect the counting bound.** No code shrinks everything: keep a raw fallback so expansion is at most 1 byte.
9. **Keep encoder and decoder identical.** One shared model function, updated only from already-coded data, deterministic arithmetic.
10. **Do not overfit or leak.** Never store sample content in the code. Built-in priors must be general format or language knowledge.

## Three advanced techniques
1. **Context mixing + arithmetic coding** (PAQ family): many context models, online logistic mixing, SSE refinement.
2. **JPEG recompression**: undo Huffman coding, model the DCT coefficients, rebuild the identical bitstream.
3. **Source-specific predictive modelling**: 2-D neighbourhood contexts for images; pulse count + residual for detector data.

## Safety net
Special models (JPEG, pulse, image) are attempts. On an error, or a result worse than a memoryless code, `container.choose`
falls back to the general model, and finally to a raw copy. Errors are recorded in `container.failures`; the tests require
that list to stay empty on normal inputs, so the fallback never hides a bug.

## Workflow: one big change per iteration
1. State the hypothesis and expected gain in bits.
2. Make the change.
3. Run `python tests/test_roundtrip.py` (must pass).
4. Run `python tools/bench.py "what changed"`: checks round trip in a fresh process, times both directions, appends to `RESULTS.md`.
5. Report bytes per sample, the gain over the previous iteration and the time. Revert changes that do not pay.
6. After changing a model, run `python tools/ablation.py` and remove ideas that no longer pay.
7. Before submitting: `python tools/make_submission.py`, which rebuilds and checks `lengths.txt` and `submission/project.zip`.
8. Then run `python tests/test_files.py FOLDER ...` to test that ZIP on real files of many types.

Names and ID numbers live in `members.txt` and `submission/` only: both are ignored by git, because the repository is public.
Never report a size that has not passed a round trip.
Commit and push to `origin/main` after each iteration that passes its tests (requested by the author). Never push failing code.
