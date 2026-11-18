"""Single source of protocol and PHY defaults; all bit arrays are MSB first."""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

@dataclass(frozen=True)
class Config:
    payload_bytes: int = 64
    sps: int = 4
    rolloff: float = 0.35
    span: int = 12
    guard_symbols: int = 16
    sample_rate: int = 2_000_000
    iio_buffer_size: int = 32768
    seed: int = 20261030
    lfsr_seed: int = 0x7f
    sync_hex: str = '1acffc1de53003e2'
    max_cfo: float = 0.0015  # cycles per input sample
    acquisition_threshold: float = 0.52
    sync_errors: int = 5
    fec: bool = True

    def __post_init__(self):
        if not 1 <= self.payload_bytes <= 1024 or self.sps < 2 or self.span % 2:
            raise ValueError('Invalid payload/sps/span')
        if not 0 < self.rolloff <= 1 or not 0 < self.lfsr_seed < 128:
            raise ValueError('Invalid rolloff/LFSR seed')
        if len(bytes.fromhex(self.sync_hex)) != 8 or self.max_cfo <= 0:
            raise ValueError('Sync must be 64 bits; max_cfo must be positive')

    @classmethod
    def load(cls, path):
        return cls(**json.loads(Path(path).read_text()))

    def save(self, path):
        Path(path).write_text(json.dumps(asdict(self), indent=2) + '\n')
