import hashlib
import numpy as np
import pytest
from digital_link import block_4b5b as b45, convolutional as cc, viterbi
from digital_link.config import Config
from digital_link.scrambler import Scrambler
from digital_link.packet import Packet, packetize, Assembler
from digital_link.framing import encode_frame, FrameParser, sync_bits, body_length

@pytest.mark.parametrize('n', range(16))
def test_4b5b_table(n):
    raw = bytes([(n << 4)|n])
    encoded = b45.encode(raw)
    expected = [int(b) for b in f'{b45.TABLE[n]:05b}']*2
    assert encoded.tolist() == expected
    assert b45.decode(encoded) == raw

@pytest.mark.parametrize('n', [n for n in range(32) if n not in b45.TABLE])
def test_invalid_5b(n):
    with pytest.raises(ValueError):
        b45.decode([int(b) for b in f'{n:05b}']*2)

@pytest.mark.parametrize('values', [np.zeros(997,dtype=np.uint8), np.ones(997,dtype=np.uint8),
                                  np.arange(998,dtype=np.uint8)%2,
                                  np.random.default_rng(35).integers(0,2,997,dtype=np.uint8)])
def test_scrambler(values):
    a, b = Scrambler(), Scrambler()
    encoded = a.process(values)
    assert np.array_equal(b.process(encoded), values)
    a.reset()
    assert np.array_equal(a.process(values), encoded)
    a.reset()
    split = np.r_[a.process(values[:71]), a.process(values[71:])]
    assert np.array_equal(split, encoded)


def test_pn_known_and_period():
    pn = Scrambler().process(np.zeros(254,dtype=np.uint8))
    assert pn[:16].tolist() == [1,1,1,1,1,1,1,0,0,0,0,1,1,1,0,1]
    assert np.array_equal(pn[:127],pn[127:])

@pytest.mark.parametrize('source,expected', [([], '0000'), ([1], '111011'),
    ([1,0,1,1], '111000010111'), ([0,0,0], '0000000000')])
def test_convolution_vectors(source,expected):
    encoded = cc.encode(source)
    assert ''.join(map(str,encoded)) == expected
    assert np.array_equal(viterbi.decode(encoded),source)


def test_viterbi_all_single_errors():
    source = np.random.default_rng(51).integers(0,2,96,dtype=np.uint8)
    coded = cc.encode(source)
    for i in range(len(coded)):
        noisy = coded.copy()
        noisy[i] ^= 1
        assert np.array_equal(viterbi.decode(noisy),source), i

@pytest.mark.parametrize('size',[0,1,63,64,65,512])
def test_packet_roundtrip(size):
    raw = bytes(range(256))*2
    data = raw[:size]
    packets = packetize(data)
    assembler = Assembler()
    output = None
    for packet in reversed(packets):
        rebuilt = Packet.unpack(packet.pack())
        output = assembler.add(rebuilt)
    assert output == data
    assert hashlib.sha256(output).digest() == hashlib.sha256(data).digest()


def test_crc_detect_every_single_bit():
    raw = packetize(b'CRC-32 test')[0].pack()
    for i in range(len(raw)*8):
        damaged = bytearray(raw)
        damaged[i//8] ^= 1 << (i%8)
        with pytest.raises(ValueError, match='CRC'):
            Packet.unpack(damaged)


def test_duplicate_conflict_and_missing():
    packets = packetize(bytes(range(200)))
    a = Assembler()
    assert a.add(packets[0]) is None
    assert a.add(packets[0]) is None
    p = packets[0]
    with pytest.raises(ValueError):
        a.add(Packet(p.transfer_id,p.seq,p.total,b'x'*64))
    assert a.add(packets[-1]) is None

@pytest.mark.parametrize('fec',[True,False])
@pytest.mark.parametrize('invert',[False,True])
def test_stream_chunks_noise_prefix_phase(fec,invert):
    c = Config(fec=fec)
    data = 'Проверка UTF-8\0\xff'.encode()+bytes(range(256))
    packets = packetize(data)
    stream = np.r_[np.random.default_rng(8).integers(0,2,117),
                   encode_frame(packets[0],c)[350:],  # truncated preceding burst
                   *[encode_frame(p,c)^int(invert) for p in packets]]
    parser, assembler, output = FrameParser(c), Assembler(), None
    for offset in range(0,len(stream),53):
        for p in parser.feed(stream[offset:offset+53]):
            output = assembler.add(p)
    assert output == data
    assert parser.accepted == len(packets)
    assert len(parser.buffer) < body_length(c)+64


def test_parser_bad_body_then_resync_and_reset():
    c = Config()
    packet = packetize(b'resync')[0]
    bad = np.r_[sync_bits(c),np.zeros(body_length(c),dtype=np.uint8)]
    parser = FrameParser(c)
    assert parser.feed(bad) == []
    assert parser.rejected >= 1
    assert parser.feed(encode_frame(packet,c)) == [packet]
    parser.feed(encode_frame(packet,c)[:150])
    parser.reset()
    assert parser.feed(encode_frame(packet,c)) == [packet]


def test_crc_standard_check_vector():
    import zlib
    assert zlib.crc32(b'123456789')==0xcbf43926
    assert b45.to_bytes(b45.bits(b'\x00\xff\x81\x42'))==b'\x00\xff\x81\x42'


def test_end_to_end_controlled_bit_flips():
    from digital_link.framing import training
    c=Config()
    data=bytes(range(256))
    assembler=Assembler();parser=FrameParser(c)
    result=None
    for packet in packetize(data,c.payload_bytes):
        frame=encode_frame(packet,c)
        # Three isolated, reproducible channel errors per protected frame.
        frame[len(training(c))+np.array([20,300,900])] ^= 1
        for recovered in parser.feed(frame):
            result=assembler.add(recovered)
    assert result==data
