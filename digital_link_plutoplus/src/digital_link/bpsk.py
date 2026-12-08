"""Finite burst PHY: RRC, training based timing/CFO/phase acquisition and DD PLL.
No reference payload is used for synchronization. Input/output are complex IQ.
"""
from dataclasses import dataclass
import numpy as np
from scipy.fft import fft, ifft
from scipy.signal import upfirdn, fftconvolve, find_peaks
from scipy.optimize import minimize_scalar
from .config import Config
from .framing import training, body_length


def map_bits(values):
    return (1.0 - 2.0*np.asarray(values, dtype=np.float64)).astype(np.complex128)


def rrc(config=Config()):
    a, sps = config.rolloff, config.sps
    t = np.arange(-config.span*sps//2, config.span*sps//2+1)/sps
    taps = np.empty(len(t))
    for i, x in enumerate(t):
        if abs(x) < 1e-12:
            taps[i] = 1+a*(4/np.pi-1)
        elif abs(abs(4*a*x)-1) < 1e-10:
            taps[i] = a/np.sqrt(2)*((1+2/np.pi)*np.sin(np.pi/(4*a)) +
                                    (1-2/np.pi)*np.cos(np.pi/(4*a)))
        else:
            taps[i] = (np.sin(np.pi*x*(1-a)) + 4*a*x*np.cos(np.pi*x*(1+a)))/(np.pi*x*(1-(4*a*x)**2))
    return taps/np.linalg.norm(taps)  # Es=1 for every transmitted BPSK symbol


def pulse_shape(values, config=Config(), guards=True):
    shaped = upfirdn(rrc(config), map_bits(values), up=config.sps)
    guard = np.zeros(config.guard_symbols*config.sps if guards else 0)
    return np.r_[guard, shaped, guard].astype(np.complex64)


def channel(samples, noise_sigma=0.0, cfo=0.0, phase=0.0, timing=0.0, seed=20261030):
    """Complex AWGN sigma per real component; CFO cycles/sample.
    Positive timing is fractional-sample delay using linear interpolation.
    """
    if noise_sigma < 0 or timing < 0:
        raise ValueError('Noise and delay must be nonnegative')
    x = np.asarray(samples, dtype=np.complex128)
    n = np.arange(len(x)+int(np.ceil(timing)))
    x = np.interp(n-timing, np.arange(len(x)), x.real, left=0, right=0) + 1j*np.interp(
        n-timing, np.arange(len(x)), x.imag, left=0, right=0)
    x *= np.exp(1j*(phase+2*np.pi*cfo*n))
    rng = np.random.default_rng(seed)
    return x + noise_sigma*(rng.standard_normal(len(x))+1j*rng.standard_normal(len(x)))


@dataclass
class Burst:
    bits: np.ndarray
    symbols: np.ndarray
    sample_start: float
    cfo: float
    phase: float
    score: float


class BurstReceiver:
    """Incremental acquisition, bounded IQ history, explicit discontinuity reset.
    Correlate a known RRC training waveform over a CFO bank. Estimate fractional
    timing and residual CFO from the unprotected header, then track phase on data.
    This is a burst synchronizer; it does not implement a sampling-clock PLL.
    """
    def __init__(self, config=Config()):
        self.config = config
        self.taps = rrc(config)
        self.known = map_bits(training(config))
        self.reference = pulse_shape(training(config), config, guards=False).astype(np.complex128)
        self.frame_symbols = len(self.known)+body_length(config)
        self.wave_length = (self.frame_symbols-1)*config.sps+len(self.taps)
        self.buffer = np.array([], dtype=np.complex128)
        self.offset = 0
        self.discontinuities = 0
        self.acquisitions = 0
        # Bound the grid spacing even when the hardware search range is widened.
        half_bins = max(1, int(np.ceil(config.max_cfo / (Config().max_cfo / 4))))
        self.frequencies = np.linspace(-config.max_cfo, config.max_cfo, 2 * half_bins + 1)
        self.frequency_step = config.max_cfo / half_bins
        n = np.arange(len(self.reference))
        templates = self.reference * np.exp(2j * np.pi * self.frequencies[:, None] * n)
        self.templates = templates[:, ::-1].conj()
        self.template_fft = None

    def reset(self):
        self.offset += len(self.buffer)
        self.buffer = np.array([], dtype=np.complex128)
        self.discontinuities += 1

    def _acquire(self):
        x, ref = self.buffer, self.reference
        energy = fftconvolve(np.abs(x)**2, np.ones(len(ref)), mode='valid')
        norm = np.sqrt(np.maximum(energy, 1e-20)*np.vdot(ref, ref).real)
        best = np.zeros(len(norm))
        freq_index = np.zeros(len(norm), dtype=int)
        # A power-of-two FFT lets successive chunks reuse the template bank.
        fft_size = 1 << (len(x) + len(ref) - 2).bit_length()
        if self.template_fft is None or self.template_fft.shape[1] != fft_size:
            self.template_fft = fft(self.templates, n=fft_size, axis=1)
        spectrum = fft(x, n=fft_size)
        for i, template_fft in enumerate(self.template_fft):
            corr = ifft(spectrum * template_fft)[len(ref)-1:len(x)]
            score = np.abs(corr)/norm
            update = score > best
            best[update], freq_index[update] = score[update], i
        peaks, _ = find_peaks(best, height=self.config.acquisition_threshold,
                              distance=len(ref)//2)
        if len(best) and best[0] >= self.config.acquisition_threshold:
            peaks = np.r_[0, peaks]
        if not len(peaks):
            return None
        start = int(peaks[0])
        # Subsample peak interpolation; refined below using known symbols.
        delta = 0.0
        if 0 < start < len(best)-1:
            l, m, r = best[start-1:start+2]
            den = l-2*m+r
            if abs(den) > 1e-12:
                delta = float(np.clip(0.5*(l-r)/den, -0.5, 0.5))
        return start, delta, self.frequencies[freq_index[start]], float(best[start])

    def _demodulate(self, start, delta, coarse, score):
        c = self.config
        # Include a small margin to interpolate safely near a frame boundary.
        lo = max(0, start-4)
        hi = min(len(self.buffer), start+self.wave_length+4)
        raw = self.buffer[lo:hi]
        time = np.arange(len(raw))
        matched = np.convolve(raw*np.exp(-2j*np.pi*coarse*time), self.taps)
        base = start-lo + len(self.taps)-1
        train_n = np.arange(len(self.known))*c.sps

        def sample(positions):
            return np.interp(positions, np.arange(len(matched)), matched.real) + 1j*np.interp(
                positions, np.arange(len(matched)), matched.imag)

        def fit(timing):
            z = sample(base+timing+train_n)*self.known
            # Grid first: bounded scalar minimization alone can find a sidelobe.
            grid = np.linspace(-self.frequency_step, self.frequency_step, 31)
            objective = lambda f: -abs(np.sum(z*np.exp(-2j*np.pi*f*train_n)))
            k = int(np.argmin([objective(f) for f in grid]))
            low, high = grid[max(0,k-1)], grid[min(len(grid)-1,k+1)]
            result = minimize_scalar(objective, bounds=(low, high), method='bounded',
                                     options={'xatol': 1e-10})
            f = result.x
            gain = np.mean(z*np.exp(-2j*np.pi*f*train_n))
            quality = abs(gain)**2/max(np.mean(abs(z)**2), 1e-20)
            return quality, f, gain

        timing_fit = minimize_scalar(lambda t: -fit(t)[0], bounds=(delta-0.75, delta+0.75),
                                     method='bounded', options={'xatol': 0.01})
        delay = timing_fit.x
        _, residual, gain = fit(delay)
        n = np.arange(self.frame_symbols)*c.sps
        symbols = sample(base+delay+n)*np.exp(-2j*np.pi*residual*n)
        symbols *= np.exp(-1j*np.angle(gain))/max(abs(gain), 1e-12)
        # Decision-directed first-order phase loop after header. Resolves slow
        # residual carrier drift; absolute polarity came from known training.
        phase = 0.0
        for i in range(len(self.known), len(symbols)):
            y = symbols[i]*np.exp(-1j*phase)
            error = np.angle(y*(1 if y.real >= 0 else -1))
            phase += 0.035*np.clip(error, -0.5, 0.5)
            symbols[i] = y
        return Burst((symbols.real < 0).astype(np.uint8), symbols,
                     self.offset+start+delay, coarse+residual, float(np.angle(gain)), score)

    def feed(self, samples):
        self.buffer = np.r_[self.buffer, np.asarray(samples, dtype=np.complex128)]
        result = []
        while len(self.buffer) >= self.wave_length+8:
            candidate = self._acquire()
            if candidate is None:
                # Retain enough to include a header straddling the next chunk.
                discard = len(self.buffer)-self.wave_length
                self.buffer = self.buffer[discard:]
                self.offset += discard
                break
            start, delta, coarse, score = candidate
            if start+self.wave_length+4 > len(self.buffer):
                self.buffer = self.buffer[start:]
                self.offset += start
                break
            burst = self._demodulate(*candidate)
            result.append(burst)
            self.acquisitions += 1
            discard = start+self.wave_length
            self.buffer = self.buffer[discard:]
            self.offset += discard
        return result
