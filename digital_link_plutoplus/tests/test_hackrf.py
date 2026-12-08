import hashlib
import json
from pathlib import Path
import runpy
import sys

import numpy as np
import pytest
from scipy.signal import resample_poly

from digital_link import hackrf, pluto
from digital_link.bpsk import BurstReceiver, channel
from digital_link.config import Config
from digital_link.framing import FrameParser
from digital_link.packet import Assembler


def test_hackrf_cs8_decodes_at_pluto_rate(tmp_path, monkeypatch):
    data = bytes(range(155))
    path = tmp_path / 'input.bin'
    path.write_bytes(data)
    monkeypatch.setattr(hackrf.shutil, 'which', lambda _: '/fake/hackrf_transfer')
    cycle = None

    def transfer(command, *, check, timeout):
        nonlocal cycle
        assert check and timeout > 0
        cycle = Path(command[command.index('-t') + 1]).read_bytes()
        assert command[command.index('-s') + 1] == '8000000'
        assert command[command.index('-b') + 1] == '1750000'
        assert command[command.index('-a') + 1] == '0'
        assert command[command.index('-p') + 1] == '0'
        assert command[-2:] == ['-d', 'test-serial']
        samples = int(command[command.index('-n') + 1])
        assert '-R' in command and samples % (len(cycle) // 2) == 0
        assert samples <= 8_000_000

    monkeypatch.setattr(hackrf.subprocess, 'run', transfer)
    config = Config(max_cfo=20_000 / 2_000_000)
    report = hackrf.transmit(path, config, frequency=915_000_000, seconds=1,
                             gain=0, serial='test-serial')
    assert report['source_sha256'] == hashlib.sha256(data).hexdigest()

    iq = np.frombuffer(cycle, dtype=np.int8).reshape(-1, 2).astype(np.float32)
    rx = resample_poly((iq[:, 0] + 1j * iq[:, 1]) / 127, 1, hackrf.OVERSAMPLE)
    rx = channel(rx, noise_sigma=0.02, cfo=16_200 / 2_000_000, phase=1.5, timing=0.4)
    receiver, parser, assembler = BurstReceiver(config), FrameParser(config), Assembler()
    completed = []
    for start in range(0, len(rx), 8192):
        for burst in receiver.feed(rx[start:start + 8192]):
            for packet in parser.feed(burst.bits):
                result = assembler.add(packet)
                if result is not None:
                    completed.append(result)
    assert completed == [data]


def test_pluto_capture_first_uses_existing_decoder(tmp_path, monkeypatch):
    blocks = pytest.importorskip('gnuradio.blocks')
    radio = Path(__file__).resolve().parents[1] / 'scripts/radio.py'
    config = Config()
    data = b'Capture then decode on the RX host.'
    from digital_link.simulate import transmit
    _, _, waveform, _ = transmit(data, config)
    # 0.02 seconds at the actual default RX rate.
    iq = np.pad(waveform, (257, 40_000 - len(waveform) - 257))
    monkeypatch.setattr(pluto, 'inspect', lambda uri: {'uri': uri})
    monkeypatch.setattr(pluto, 'make_source', lambda *args: blocks.vector_source_c(iq))
    monkeypatch.chdir(tmp_path)
    Path('config').mkdir()
    Path('results').mkdir()
    config.save('config/default.json')
    output = Path('results/received.bin')
    monkeypatch.setattr(sys, 'argv', [str(radio), 'rx', '--uri', 'ip:mock',
                                    '--frequency', '915000000', '--bandwidth', '1000000',
                                    '--seconds', '0.02', '--capture-first', '--output', str(output)])
    runpy.run_path(str(radio), run_name='__main__')
    assert output.read_bytes() == data
    assert json.loads(Path('results/pluto_rx_run.json').read_text())['complete']
