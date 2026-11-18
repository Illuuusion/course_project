import numpy as np
import pytest
from digital_link.config import Config
from digital_link.bpsk import map_bits, rrc, pulse_shape, channel, BurstReceiver
from digital_link.packet import packetize, Assembler
from digital_link.framing import encode_frame, FrameParser


def test_mapping_and_rrc():
    assert map_bits([0,1]).tolist() == [1+0j,-1+0j]
    h = rrc()
    assert np.allclose(h,h[::-1])
    assert np.isclose(np.sum(h*h),1)
    auto = np.convolve(h,h)
    center = len(h)-1
    assert max(abs(auto[center+4:center+25:4])) < 0.004

@pytest.mark.parametrize('cfo,phase,timing,noise',[
    (0,0,0,0), (0,np.pi,0,0), (0,1.37,0.43,0.12),
    (0.0007,2.4,1.3,0.18), (-0.0011,-2.7,0.7,0.15),
    (0,0.8,0.2,0.35)])
def test_phy_offsets(cfo,phase,timing,noise):
    c = Config()
    data = b'\0\xff'+ 'Учебная BPSK'.encode()+bytes(range(100))
    packets = packetize(data)
    tx = np.concatenate([pulse_shape(encode_frame(p,c),c) for p in packets])
    rx = channel(tx, noise_sigma=noise,cfo=cfo,phase=phase,timing=timing,seed=38)
    rx = np.r_[np.zeros(137),rx,np.zeros(300)]
    receiver, parser, assembler = BurstReceiver(c), FrameParser(c), Assembler()
    output = None
    for i in range(0,len(rx),1021):
        for burst in receiver.feed(rx[i:i+1021]):
            for packet in parser.feed(burst.bits):
                output = assembler.add(packet)
    assert output == data
    assert parser.accepted == len(packets)
    assert len(receiver.buffer) <= receiver.wave_length+8


def test_discontinuity_reacquire():
    c = Config()
    packet = packetize(b'reacquisition')[0]
    x = pulse_shape(encode_frame(packet,c),c)
    r = BurstReceiver(c)
    assert r.feed(x[:1200]) == []
    r.reset()
    bursts = r.feed(np.r_[x[4000:],x,np.zeros(300)])
    p = FrameParser(c)
    found = [v for b in bursts for v in p.feed(b.bits)]
    assert found == [packet]
    assert r.discontinuities == 1
