import numpy as np
from digital_link.config import Config
from digital_link.packet import packetize
from digital_link.framing import FrameParser, encode_frame, encode_body, sync_bits
from digital_link.bpsk import channel, pulse_shape, BurstReceiver
from digital_link.simulate import waveform_run
from digital_link.metrics import sigma_for_ebn0


def test_same_information_bit_energy():
    n=820
    r=n/(2*(n+2))
    # Noise variance is inversely proportional to rate at equal Es=1.
    assert np.isclose(sigma_for_ebn0(4,r)**2/sigma_for_ebn0(4,1)**2,1/r)


def test_packet_loss_has_no_successful_file():
    report,recovered,*_=waveform_run(b'missing packet'*12,Config(),sigma=5)
    assert recovered is None
    assert not report['complete']
    assert report['lost_packets']==report['tx_frames']
    assert report['per']==1
    assert report['recovered_sha256'] is None


def test_crc_rejects_valid_4b5b_with_wrong_crc():
    from digital_link import block_4b5b,convolutional
    from digital_link.scrambler import Scrambler
    c=Config()
    raw=bytearray(packetize(b'CRC rejection')[0].pack())
    raw[14] ^= 1  # damage data before line/FEC encoding, retaining old CRC
    body=convolutional.encode(Scrambler().process(block_4b5b.encode(raw)))
    p=FrameParser(c)
    assert p.feed(np.r_[sync_bits(c),body])==[]
    assert p.crc_failed==1


def test_failed_cli_does_not_reuse_old_success(tmp_path):
    import json
    import os
    from pathlib import Path
    import subprocess
    import sys
    root=Path(__file__).resolve().parents[1]
    source=tmp_path/'input.bin'
    source.write_bytes(b'bounded failure test'*8)
    out=tmp_path/'result';out.mkdir()
    stale=out/'received_input.bin';stale.write_bytes(b'old successful output')
    env=dict(os.environ,PYTHONPATH=str(root/'src'),MPLCONFIGDIR=str(tmp_path/'mpl'),
             XDG_CACHE_HOME=str(tmp_path/'cache'))
    run=subprocess.run([sys.executable,'-m','digital_link.simulate',
                        '--config',str(root/'config/default.json'),'--input',str(source),
                        '--out',str(out),'--sigma','5','--ber-frames','1'],
                       cwd=tmp_path,env=env,capture_output=True,text=True,timeout=30)
    assert run.returncode==1,run.stderr
    assert json.loads((out/'simulation.json').read_text())['status']=='FAIL'
    assert not stale.exists()
