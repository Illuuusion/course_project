"""Stop-and-wait ARQ, independent of GNU Radio and the IQ transport."""
import math
import secrets
from .packet import Packet, packetize, Assembler

MAGIC = b'DLARQ001'
NONCE_BYTES = 16
ENVELOPE_BYTES = len(MAGIC) + NONCE_BYTES


class Sender:
    """One outstanding packet. Start its ACK timer after the burst is emitted.

    max_attempts includes the initial transmission. A random transfer envelope
    makes successive sends of identical files use different transfer IDs.
    """
    def __init__(self, data, capacity=64, timeout=2.0, max_attempts=5):
        if capacity < len(MAGIC):
            raise ValueError('ARQ payload capacity must be at least 8 bytes')
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('ACK timeout must be positive and finite')
        if not isinstance(max_attempts, int) or max_attempts < 1:
            raise ValueError('max_attempts must be a positive integer')
        self.packets = packetize(MAGIC + secrets.token_bytes(NONCE_BYTES) + data, capacity)
        # Validate bounds before starting the flowgraph.
        for packet in self.packets:
            packet.pack(capacity)
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.index = 0
        self.attempts = 0
        self.transmissions = 0
        self.retransmissions = 0
        self.deadline = None
        self.in_flight = False
        self.failed = False

    @property
    def complete(self):
        return self.index == len(self.packets)

    def poll(self, now):
        if self.complete or self.failed or self.in_flight:
            return None
        if self.deadline is not None and now < self.deadline:
            return None
        if self.attempts == self.max_attempts:
            self.failed = True
            return None
        self.retransmissions += int(self.attempts > 0)
        self.attempts += 1
        self.transmissions += 1
        self.in_flight = True
        self.deadline = None
        return self.packets[self.index]

    def sent(self, packet, now):
        # A delayed ACK may arrive while a duplicate burst is being emitted.
        if not self.complete and packet == self.packets[self.index] and self.in_flight:
            self.in_flight = False
            self.deadline = now + self.timeout

    def acknowledge(self, packet):
        if self.complete or self.failed or not packet.is_ack or self.attempts == 0:
            return False
        current = self.packets[self.index]
        if (packet.transfer_id, packet.seq, packet.total, packet.payload) != (
                current.transfer_id, current.seq, current.total, b''):
            return False
        self.index += 1
        self.attempts = 0
        self.deadline = None
        self.in_flight = False
        return True


class Receiver:
    """One file per run; ACK duplicates, including the last DATA after completion."""
    def __init__(self):
        self.assembler = Assembler()
        self.transfer_id = None
        self.next_seq = 0
        self.last_data = None
        self.valid = 0
        self.duplicates = 0

    def accept(self, packet):
        if packet.is_ack:
            return None
        if self.transfer_id is None:
            if packet.seq != 0 or not packet.payload.startswith(MAGIC):
                return None
            self.transfer_id = packet.transfer_id
        if packet.transfer_id != self.transfer_id or packet.seq > self.next_seq:
            return None
        if packet.seq < self.next_seq:
            total, parts = self.assembler.transfers[self.transfer_id]
            if packet.total != total or parts.get(packet.seq) != packet.payload:
                raise ValueError('Conflicting duplicate/transfer')
            self.duplicates += 1
        else:
            data = self.assembler.add(packet)
            if data is not None:
                if len(data) < ENVELOPE_BYTES or not data.startswith(MAGIC):
                    raise ValueError('Invalid ARQ envelope')
                self.last_data = data[ENVELOPE_BYTES:]
            self.next_seq += 1
        self.valid += 1
        return Packet(packet.transfer_id, packet.seq, packet.total, b'', is_ack=True)
