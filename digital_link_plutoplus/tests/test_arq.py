from dataclasses import replace
import numpy as np
import pytest
from digital_link.arq import Sender, Receiver
from digital_link.bpsk import BurstReceiver, pulse_shape, channel
from digital_link.config import Config
from digital_link.framing import FrameParser, encode_frame
from digital_link.packet import Packet, Assembler


def ack(packet):
    return Packet(packet.transfer_id,packet.seq,packet.total,b'',is_ack=True)


def test_ack_wire_format_and_crc():
    packet=Packet(123,0,3,b'',is_ack=True)
    raw=packet.pack()
    assert Packet.unpack(raw)==packet
    assert len(raw)==82
    damaged=bytearray(raw);damaged[9]^=1
    with pytest.raises(ValueError,match='CRC'):Packet.unpack(damaged)
    with pytest.raises(ValueError,match='ACK payload'):replace(packet,payload=b'x').pack()
    with pytest.raises(ValueError,match='ACK'):Assembler().add(packet)


@pytest.mark.parametrize('data',[b'',b'hello',bytes(range(256))])
def test_stop_and_wait(data):
    sender=Sender(data);receiver=Receiver()
    for expected in sender.packets:
        packet=sender.poll(0)
        assert packet==expected
        assert sender.poll(100) is None  # no ACK timer before waveform emission
        sender.sent(packet,100)
        assert sender.poll(100.5) is None
        response=receiver.accept(Packet.unpack(packet.pack()))
        assert sender.acknowledge(Packet.unpack(response.pack()))
    assert sender.complete
    assert sender.poll(1e6) is None
    assert receiver.last_data==data
    assert receiver.next_seq==len(sender.packets)


def test_timeout_and_retry_limit():
    sender=Sender(b'file',timeout=1,max_attempts=3)
    for attempt in range(3):
        packet=sender.poll(attempt)
        assert packet==sender.packets[0]
        sender.sent(packet,attempt)
        assert sender.poll(attempt+.99) is None
    assert sender.poll(3) is None
    assert sender.failed and not sender.complete
    assert sender.transmissions==3 and sender.retransmissions==2
    assert not sender.acknowledge(ack(packet))


def test_ack_must_match_the_outstanding_packet():
    sender=Sender(bytes(range(128)))
    packet=sender.packets[0]
    assert not sender.acknowledge(ack(packet))
    assert sender.poll(0)==packet
    for invalid in [packet,replace(ack(packet),seq=1),replace(ack(packet),transfer_id=1),
                    replace(ack(packet),total=4),replace(ack(packet),payload=b'x')]:
        assert not sender.acknowledge(invalid)
    assert sender.acknowledge(ack(packet))
    assert not sender.acknowledge(ack(packet))
    sender.sent(packet,10)  # late completion of an already acknowledged duplicate
    assert sender.poll(10)==sender.packets[1]


def test_lost_final_ack_duplicate_is_acknowledged_again():
    sender=Sender(b'short');receiver=Receiver()
    packet=sender.poll(0);sender.sent(packet,0)
    response=receiver.accept(packet)
    assert receiver.last_data==b'short'
    duplicate=sender.poll(sender.timeout)
    assert receiver.accept(duplicate)==response
    assert receiver.duplicates==1 and receiver.next_seq==1
    assert sender.acknowledge(response)
    assert sender.complete


def test_receiver_rejects_ack_out_of_order_and_conflicting_duplicates():
    sender=Sender(bytes(range(200)))
    receiver=Receiver()
    assert receiver.accept(sender.packets[1]) is None
    first=sender.packets[0]
    assert receiver.accept(first)==ack(first)
    assert receiver.accept(ack(first)) is None
    assert receiver.accept(replace(first,transfer_id=1)) is None
    assert receiver.accept(sender.packets[2]) is None
    with pytest.raises(ValueError,match='Conflicting'):
        receiver.accept(replace(first,payload=b'x'*64))
    with pytest.raises(ValueError,match='Conflicting'):
        receiver.accept(replace(first,total=5))


def test_new_transfer_of_same_file_ignores_old_ack():
    old=Sender(b'same file');new=Sender(b'same file')
    assert old.packets[0].transfer_id!=new.packets[0].transfer_id
    new.poll(0)
    assert not new.acknowledge(ack(old.packets[0]))


@pytest.mark.parametrize('timeout,attempts',[(0,3),(-1,3),(float('nan'),3),
                                           (float('inf'),3),(1,0),(1,1.5)])
def test_invalid_arq_settings(timeout,attempts):
    with pytest.raises(ValueError):Sender(b'',timeout=timeout,max_attempts=attempts)


@pytest.mark.parametrize('fec',[False,True])
def test_bpsk_recovers_lost_data_and_lost_final_ack(fec):
    c=Config(fec=fec)
    data=bytes(range(150))
    sender=Sender(data);receiver=Receiver()
    data_phy,ack_phy=BurstReceiver(c),BurstReceiver(c)
    data_parser,ack_parser=FrameParser(c),FrameParser(c)
    lost_data=lost_ack=False

    def receive(packet,phy,parser):
        iq=pulse_shape(encode_frame(packet,c),c)
        iq=channel(np.r_[iq,np.zeros(64)],noise_sigma=.03,cfo=.0005,phase=.4)
        return [p for burst in phy.feed(iq) for p in parser.feed(burst.bits)]

    now=0
    for _ in range(20):
        packet=sender.poll(now)
        if packet is None:break
        sender.sent(packet,now)
        if packet.seq==1 and not lost_data:
            lost_data=True
        else:
            for decoded in receive(packet,data_phy,data_parser):
                response=receiver.accept(decoded)
                if decoded.seq==len(sender.packets)-1 and not lost_ack:
                    lost_ack=True
                    continue
                for decoded_ack in receive(response,ack_phy,ack_parser):
                    sender.acknowledge(decoded_ack)
        now+=sender.timeout+.01
    assert lost_data and lost_ack
    assert sender.complete and receiver.last_data==data
    assert sender.retransmissions==2
    assert receiver.duplicates==1
