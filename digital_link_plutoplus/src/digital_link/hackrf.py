"""Finite HackRF TX using the same frames and symbol rate as the Pluto receiver."""
from dataclasses import replace
import hashlib
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .bpsk import pulse_shape
from .framing import body_length, encode_frame, training
from .packet import packetize


OVERSAMPLE = 4
TX_BANDWIDTH = 1_750_000


def write_cycle(stream, packets, config):
    """Write one pass of the file as interleaved signed 8-bit I and Q."""
    tx_config = replace(config, sps=config.sps * OVERSAMPLE,
                        sample_rate=config.sample_rate * OVERSAMPLE)
    silence = bytes(config.iio_buffer_size * OVERSAMPLE * 2)
    for packet in packets:
        wave = pulse_shape(encode_frame(packet, config), tx_config)
        iq = np.empty((len(wave), 2), dtype=np.int8)
        # RRC taps have unit energy, so increasing sps lowers sample amplitude.
        scale = 127 * 0.5 * np.sqrt(OVERSAMPLE)
        iq[:, 0] = np.clip(np.rint(wave.real * scale), -127, 127)
        iq[:, 1] = np.clip(np.rint(wave.imag * scale), -127, 127)
        stream.write(iq.tobytes())
        stream.write(silence)


def transmit(input_path, config, *, frequency, seconds, gain, serial):
    """Send only complete passes during the requested airtime."""
    tool = shutil.which('hackrf_transfer')
    if tool is None:
        raise RuntimeError('hackrf_transfer is missing. On macOS run brew install hackrf.')

    max_bytes = 4096 * config.payload_bytes
    with Path(input_path).open('rb') as source:
        data = source.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f'Input exceeds the protocol limit of {max_bytes} bytes')

    packets = packetize(data, config.payload_bytes)
    sample_rate = config.sample_rate * OVERSAMPLE
    symbols = len(training(config)) + body_length(config)
    frame_samples = (symbols - 1 + config.span + 2 * config.guard_symbols) * config.sps * OVERSAMPLE + 1
    cycle_samples = len(packets) * (frame_samples + config.iio_buffer_size * OVERSAMPLE)
    repeats = int(seconds * sample_rate) // cycle_samples
    if repeats == 0:
        raise ValueError(f'This file needs at least {cycle_samples / sample_rate:.3f} s for one pass')
    samples = repeats * cycle_samples
    airtime = samples / sample_rate

    with TemporaryDirectory(prefix='dl-hackrf-') as directory:
        path = Path(directory) / 'data.cs8'
        with path.open('wb') as stream:
            write_cycle(stream, packets, config)
        command = [tool, '-t', str(path), '-f', str(frequency), '-s', str(sample_rate),
                   '-b', str(TX_BANDWIDTH), '-x', str(gain), '-a', '0', '-p', '0',
                   '-n', str(samples)]
        if repeats > 1:
            command.append('-R')
        if serial:
            command.extend(['-d', serial])
        subprocess.run(command, check=True, timeout=airtime + 10)

    return {'source_sha256': hashlib.sha256(data).hexdigest(),
            'packets_per_pass': len(packets), 'passes': repeats,
            'tx_sample_rate': sample_rate, 'tx_bandwidth': TX_BANDWIDTH,
            'nominal_airtime_seconds': airtime}
