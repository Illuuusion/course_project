"""Network byte order: magic(2), version(1), flags(1), id(4), seq(2),
total(2), length(2), payload with zero padding, CRC32(4)."""
from dataclasses import dataclass
import hashlib
import struct
import zlib
HEADER = struct.Struct('!2sBBIHHH')
LAST = 1
ACK = 2

@dataclass(frozen=True)
class Packet:
    transfer_id: int
    seq: int
    total: int
    payload: bytes
    is_ack: bool = False

    def pack(self, capacity=64):
        if not 0 <= self.seq < self.total <= 4096 or len(self.payload) > capacity:
            raise ValueError('Packet bounds')
        if self.is_ack and self.payload:
            raise ValueError('ACK payload must be empty')
        if not self.is_ack and self.seq < self.total-1 and len(self.payload) != capacity:
            raise ValueError('Only last packet may be short')
        flags = ACK if self.is_ack else (LAST if self.seq == self.total-1 else 0)
        body = HEADER.pack(b'DL', 1, flags,
                           self.transfer_id, self.seq, self.total, len(self.payload))
        body += self.payload.ljust(capacity, b'\0')
        return body + struct.pack('!I', zlib.crc32(body))

    @classmethod
    def unpack(cls, raw, capacity=64):
        if len(raw) != HEADER.size + capacity + 4:
            raise ValueError('Packet size')
        if zlib.crc32(raw[:-4]) != struct.unpack('!I', raw[-4:])[0]:
            raise ValueError('CRC32 mismatch')
        magic, version, flags, ident, seq, total, length = HEADER.unpack(raw[:HEADER.size])
        if magic != b'DL' or version != 1 or not 0 <= seq < total <= 4096 or length > capacity:
            raise ValueError('Packet header')
        is_ack = flags == ACK
        if (is_ack and length != 0) or (not is_ack and (
                flags != (LAST if seq == total-1 else 0) or (seq < total-1 and length != capacity))):
            raise ValueError('Packet flags/length')
        if any(raw[HEADER.size+length:-4]):
            raise ValueError('Nonzero padding')
        return cls(ident, seq, total, raw[HEADER.size:HEADER.size+length], is_ack)

def packetize(data, capacity=64):
    total = max(1, (len(data)+capacity-1)//capacity)
    ident = int.from_bytes(hashlib.sha256(data).digest()[:4], 'big')
    return [Packet(ident, i, total, data[i*capacity:(i+1)*capacity]) for i in range(total)]

class Assembler:
    def __init__(self):
        self.transfers = {}

    def add(self, packet):
        if packet.is_ack:
            raise ValueError('ACK is not file data')
        total, parts = self.transfers.setdefault(packet.transfer_id, (packet.total, {}))
        if total != packet.total or (packet.seq in parts and parts[packet.seq] != packet.payload):
            raise ValueError('Conflicting duplicate/transfer')
        parts[packet.seq] = packet.payload
        if len(parts) == total:
            data = b''.join(parts[i] for i in range(total))
            if int.from_bytes(hashlib.sha256(data).digest()[:4], 'big') != packet.transfer_id:
                raise ValueError('Transfer digest prefix mismatch')
            return data
        return None
