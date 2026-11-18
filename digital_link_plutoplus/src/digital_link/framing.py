import numpy as np
from .config import Config
from . import block_4b5b, convolutional, viterbi
from .scrambler import Scrambler
from .packet import Packet, HEADER

# Fixed, public training sequence; generated once from a specified LFSR convention.
PREAMBLE = np.tile(Scrambler().process(np.zeros(64, dtype=np.uint8)), 2)

def sync_bits(config):
    return block_4b5b.bits(bytes.fromhex(config.sync_hex))

def training(config):
    return np.r_[PREAMBLE, sync_bits(config)]

def body_length(config):
    n = (HEADER.size + config.payload_bytes + 4) * 10
    return 2*(n+2) if config.fec else n

def encode_body(packet, config=Config()):
    a = Scrambler(config.lfsr_seed).process(block_4b5b.encode(packet.pack(config.payload_bytes)))
    return convolutional.encode(a) if config.fec else a

def decode_body(values, config=Config()):
    decoded = viterbi.decode(values) if config.fec else values
    raw = block_4b5b.decode(Scrambler(config.lfsr_seed).process(decoded))
    return Packet.unpack(raw, config.payload_bytes)

def encode_frame(packet, config=Config()):
    return np.r_[training(config), encode_body(packet, config)]

class FrameParser:
    """Incremental, bounded buffer. On invalid body retry one bit after sync.
    Both sync polarities resolve BPSK pi ambiguity. No fixed bit discard.
    """
    def __init__(self, config=Config()):
        self.config = config
        self.buffer = np.array([], dtype=np.uint8)
        self.accepted = 0
        self.rejected = 0
        self.crc_failed = 0
        self.invalid_5b = 0

    def reset(self):
        self.buffer = np.array([], dtype=np.uint8)

    def feed(self, values):
        self.buffer = np.r_[self.buffer, np.asarray(values, dtype=np.uint8)]
        c = self.config
        word, n = sync_bits(c), body_length(c)
        found, pos = [], 0
        while pos + len(word) <= len(self.buffer):
            errors = np.count_nonzero(self.buffer[pos:pos+len(word)] != word)
            invert = errors >= len(word)-c.sync_errors
            if errors > c.sync_errors and not invert:
                pos += 1
                continue
            if pos + len(word) + n > len(self.buffer):
                break
            body = self.buffer[pos+len(word):pos+len(word)+n] ^ int(invert)
            try:
                packet = decode_body(body, c)
            except ValueError as exc:
                self.rejected += 1
                if 'CRC32' in str(exc):
                    self.crc_failed += 1
                elif '5B' in str(exc):
                    self.invalid_5b += 1
                pos += 1
                continue
            found.append(packet)
            self.accepted += 1
            pos += len(word)+n
        self.buffer = self.buffer[pos:]
        return found
