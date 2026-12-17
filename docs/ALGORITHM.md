# How the compressor works

## The idea in one minute
A code for data X costs about -log2 P(X) bits, where P is the model shared by encoder and decoder. Arithmetic coding
reaches that cost within a few bytes per file, so all the gain comes from a better P. The four samples come from four very
different sources, so we recognise the type of data and use a model built for that source.

Every model works bit by bit, and both sides run the same function:
1. predict P(next bit = 1) from data that is already coded;
2. the encoder codes the real bit, the decoder recovers it, with the arithmetic coder;
3. both sides update the model with that bit.

The decoder always holds the same model as the encoder, so no statistics are sent. This is adaptive (universal) coding.

## Building blocks
**Arithmetic coder** (`coder.py`). Keeps an interval [lo, hi] of 32-bit numbers. Each bit splits it in proportion to its
probability and keeps one part. A likely bit shrinks the interval a little (few bits), an unlikely one a lot. Leading bytes
on which lo and hi agree are final and are written out.

**Counting contexts** (`tables.py`). A context is what we condition on, for example "the last 3 bytes". For each context we
count zeros and ones, and estimate P(1) = (n1 + 0.4) / (n0 + n1 + 0.8), a KT-style estimator. The pair of counts fits in
one byte. A surprise shrinks the opposite count, so recent data weighs more.

**Logistic mixing.** Several contexts give predictions p_i. We convert each to x_i = ln(p_i / (1 - p_i)), take a weighted
sum, and convert back. After each bit, weight w_i moves by rate * (bit - p) * x_i. This is online gradient descent on the
code length itself. Confident and reliable contexts gain weight automatically.

**SSE** (secondary symbol estimation). A small table learns what really happens when the mixer says, for example, 0.8, and
the final probability is the average of both.

## Choosing a model (`container.py`)
Order of the tests: JPEG scans, text, photon counts, image, otherwise general binary. The choice depends only on the structure
of the data, never on a file name. One byte tells the decoder which model was used.

The image model runs directly only when a TIFF header declares an image. Other data that looks like rows of pixels (icons and
fonts often do) is first tried on an 8 KB piece with both the image and the general model, and the smaller result decides.

Special models are attempts. If one raises an error, or does worse than a memoryless code, the general model takes over. If
nothing helps, the input is stored raw with 1 extra byte, because no code can shrink every input (counting argument).
Inputs of 200,000 bytes or more use a lighter model (`light.py`) to bound the running time.

The 192-byte MATLAB header is the same in all files except for its time stamp and length, so it is stored in 4 bytes.

## Samp1: text, 65728 -> 14970 bytes (`cm.py`)
- **Contexts:** the last 0, 1, 2, 3 and 4 bytes; the current word; the current word with the one before last; the first
  character of the line with the position in it.
- **Match model:** finds the last place where the recent 5 bytes occurred and predicts the byte that followed.
- **Decision tree:** a byte is not coded as 8 plain bits but as a walk down a tree that groups similar characters
  (vowels, consonants, digits, punctuation). Frequent characters have shorter paths, so there are fewer steps per byte.
- **Warm-up:** before coding, both sides read a short built-in text of general English and wiki markup. It was written
  for this project and contains no sample text beyond standard markup.

## Samp2: photon counts, 65728 -> 20007 bytes (`pulse.py`)
The bytes are 16-bit numbers (low byte first, starting at an odd offset). Their histogram has peaks at multiples of 48.1.
That is a detector that counts photons: value = count * gain * (1 + noise), and the count is Poisson distributed.
- The **gain**, the **row width** (3707) and the offset are detected by the encoder and sent in a few bytes.
- The **count** is coded as "is it 0? is it 1? ..." with Poisson probabilities. The rate is estimated from the recent
  pixels and from the same columns in earlier rows.
- The **value** is then coded by repeatedly halving the range of that count. Probabilities come from a noise histogram that
  is learned on the way, centred on count * gain.
- The gain drifts slowly, so it is predicted from neighbours with **recursive least squares**: linear regression whose
  solution is updated after every sample.

## Samp3: TIFF with JPEG tiles, 65728 -> 44308 bytes (`jpeg_file.py`)
JPEG data looks random to a general compressor because it is already Huffman coded. Huffman coding is not optimal here: it
spends whole bits per symbol and ignores the neighbouring blocks.
1. **Undo it** (`jpeg_bits.py`): decode the Huffman bits to quantised DCT coefficients. The encoder checks that re-encoding
   gives exactly the same bytes, otherwise that scan is treated as ordinary data.
2. **Model the coefficients** (`jpeg.py`), per 8x8 block: how many are nonzero, then for each position zero or not, size and
   sign, and finally the DC value.
3. **Border prediction:** brightness is continuous where two blocks meet. Writing both sides of the border as sums of
   cosines and equating them gives an estimate for each coefficient of the new block, *including its sign*.
4. **TIFF tables** (`tiff.py`): tile offsets are the running sum of tile sizes, so they cost almost nothing. The sizes get a
   "blank tile" flag and a prediction from neighbouring tiles: 9248 bytes become 829.

## Samp4: noisy image, 65728 -> 32914 bytes (`image.py`)
- The **row width** (512) is the lag with the highest autocorrelation.
- **Prediction:** a weighted sum of 18 neighbouring pixels, with weights learned by recursive least squares.
- **Zero flag:** 13% of the pixels are clipped to exactly 0, so "is it zero?" is a separate decision.
- **Value:** coded by bisection. Probabilities mix a logistic bell curve around the prediction, whose width follows the recent
  errors nearby, with three counting contexts and SSE.

## What each idea contributes
Output of `python tools/ablation.py`: one idea switched off at a time.

| Sample | Switched off | Bytes | Cost |
|---|---|---|---|
| 1 | **nothing (full model)** | 14970 |  |
| 1 | text warm-up | 15800 | +830 |
| 1 | grouped decision tree (plain 8 bits instead) | 15013 | +43 |
| 1 | match model | 15416 | +446 |
| 1 | word contexts | 15509 | +539 |
| 1 | SSE | 15029 | +59 |
| 1 | learning the mixing weights | 15714 | +744 |
| 2 | **nothing (full model)** | 20007 |  |
| 2 | photon model (general model instead) | 21188 | +1181 |
| 2 | rows above (rate and gain from the recent past only) | 20131 | +124 |
| 2 | gain tracking | 20515 | +508 |
| 2 | least-squares neighbour weights | 20042 | +35 |
| 3 | **nothing (full model)** | 44308 |  |
| 3 | JPEG recompression (general model instead) | 59860 | +15552 |
| 3 | TIFF table model | 47725 | +3417 |
| 3 | border prediction (sign, size, DC) | 46857 | +2549 |
| 3 | neighbour block magnitudes | 44336 | +28 |
| 4 | **nothing (full model)** | 32914 |  |
| 4 | image model (general model instead) | 35057 | +2143 |
| 4 | learning the prediction weights | 33822 | +908 |
| 4 | zero replaced by estimate | 32997 | +83 |
| 4 | count-based contexts | 33331 | +417 |
| 4 | bell curve around the prediction | 34049 | +1135 |

## Questions to be ready for
- *Why mix in the logistic domain?* The update is then the exact gradient of the code length, and a confident prediction
  (p near 0 or 1) has a strong vote.
- *How does the decoder know the probabilities?* They depend only on bits it has already decoded.
- *Why is Samp3 still 67%?* Most of what is left is noise in the coefficients. Richer contexts did not reduce it.
- *Why not more contexts?* Each must be learned from few samples (dilution) and costs time. The 5 second limit is tight in
  pure Python.
- *Is the warm-up text cheating?* It is prior knowledge about English and wiki markup, like the dictionary inside Brotli.
  Without it Samp1 would be 830 bytes larger.
- *Were settings tuned on the samples?* Yes, learning rates and similar constants were. Results change little around the
  chosen values, so it is mild tuning, but sizes on new files of the same kind may be slightly worse.
