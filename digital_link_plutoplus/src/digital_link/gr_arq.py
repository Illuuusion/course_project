"""GNU Radio ARQ adapters. DATA and ACK use the same finite-burst BPSK PHY.

Idle sources emit zero IQ to keep live SDR/feedback branches scheduled. Flowgraph
owners stop on sender.complete/failed; receivers stay alive to ACK duplicates.
"""
from collections import deque
from pathlib import Path
import threading
import time
import numpy as np
import pmt
from gnuradio import gr
from .arq import Sender, Receiver
from .bpsk import pulse_shape
from .config import Config
from .framing import encode_frame
from .gr_blocks import sizes
from .packet import Packet


def message(raw):
    return pmt.init_u8vector(len(raw), list(raw))


def unpack_message(value, capacity):
    if not pmt.is_u8vector(value):
        raise ValueError('Expected packet bytes')
    return Packet.unpack(bytes(pmt.u8vector_elements(value)), capacity)


class Transmitter(gr.sync_block):
    def __init__(self, filename='examples/message.txt', config_path='config/default.json',
                 timeout=2.0, max_attempts=5, pad_samples=0, drop_first_seq=-1):
        self.c = Config.load(config_path)
        gr.sync_block.__init__(self, 'Stop-and-wait DATA / BPSK + RRC',
                               in_sig=None, out_sig=[np.complex64])
        self.sender = Sender(Path(filename).read_bytes(), self.c.payload_bytes, timeout, max_attempts)
        self.pad_samples = pad_samples
        self.drop_first_seq = drop_first_seq
        self.dropped = 0
        self.pending = np.array([], dtype=np.complex64)
        self.packet = None
        self.lock = threading.Lock()
        self.message_port_register_in(pmt.intern('ack'))
        self.set_msg_handler(pmt.intern('ack'), self._ack)
        self.set_max_noutput_items(1024)

    def _ack(self, value):
        try:
            packet = unpack_message(value, self.c.payload_bytes)
        except ValueError:
            return
        with self.lock:
            self.sender.acknowledge(packet)

    def work(self, inputs, outputs):
        with self.lock:
            if not len(self.pending):
                self.packet = self.sender.poll(time.monotonic())
                if self.packet is not None:
                    self.pending = np.r_[pulse_shape(encode_frame(self.packet, self.c), self.c),
                                         np.zeros(self.pad_samples, dtype=np.complex64)]
                    if self.packet.seq == self.drop_first_seq and not self.dropped:
                        self.pending[:] = 0
                        self.dropped += 1
            if len(self.pending):
                n = min(len(outputs[0]), len(self.pending))
                outputs[0][:n] = self.pending[:n]
                self.pending = self.pending[n:]
                if not len(self.pending):
                    self.sender.sent(self.packet, time.monotonic())
                return n
        outputs[0][:] = 0
        return len(outputs[0])


class AckTransmitter(gr.sync_block):
    def __init__(self, config_path='config/default.json', pad_samples=0, drop_first_seq=-1):
        self.c = Config.load(config_path)
        gr.sync_block.__init__(self, 'ACK / BPSK + RRC / idle zeros',
                               in_sig=None, out_sig=[np.complex64])
        self.pad_samples = pad_samples
        self.drop_first_seq = drop_first_seq
        self.dropped = 0
        self.transmissions = 0
        self.queue = deque(maxlen=1)
        self.lock = threading.Lock()
        self.pending = np.array([], dtype=np.complex64)
        self.message_port_register_in(pmt.intern('ack'))
        self.set_msg_handler(pmt.intern('ack'), self._enqueue)
        self.set_max_noutput_items(1024)

    def _enqueue(self, value):
        try:
            packet = unpack_message(value, self.c.payload_bytes)
        except ValueError:
            return
        if packet.is_ack:
            with self.lock:
                self.queue.append(packet)

    def work(self, inputs, outputs):
        with self.lock:
            if not len(self.pending) and self.queue:
                packet = self.queue.popleft()
                self.pending = np.r_[pulse_shape(encode_frame(packet, self.c), self.c),
                                     np.zeros(self.pad_samples, dtype=np.complex64)]
                self.transmissions += 1
                if packet.seq == self.drop_first_seq and not self.dropped:
                    self.pending[:] = 0
                    self.dropped += 1
        if len(self.pending):
            n = min(len(outputs[0]), len(self.pending))
            outputs[0][:n] = self.pending[:n]
            self.pending = self.pending[n:]
            return n
        outputs[0][:] = 0
        return len(outputs[0])


class PacketReceiver(gr.sync_block):
    def __init__(self, filename='results/arq_received.bin', config_path='config/default.json',
                 acknowledgements_only=False):
        self.c = Config.load(config_path)
        gr.sync_block.__init__(self, 'ARQ / CRC32 / file / ACK',
                               in_sig=[(np.uint8, sizes(self.c)[0])], out_sig=None)
        self.receiver = Receiver()
        self.filename = Path(filename)
        self.acknowledgements_only = acknowledgements_only
        self.last_data = None
        self.valid = 0
        self.rejected = 0
        self.completed = 0
        self.message_port_register_out(pmt.intern('ack'))

    def work(self, inputs, outputs):
        for raw in inputs[0]:
            try:
                packet = Packet.unpack(raw.tobytes(), self.c.payload_bytes)
                if self.acknowledgements_only:
                    if packet.is_ack:
                        self.valid += 1
                        self.message_port_pub(pmt.intern('ack'), message(packet.pack(self.c.payload_bytes)))
                    continue
                ack = self.receiver.accept(packet)
                if ack is None:
                    continue
                data = self.receiver.last_data
                # Publish the final ACK only after the recovered file is written.
                if data is not None and self.last_data is None:
                    self.filename.parent.mkdir(parents=True, exist_ok=True)
                    temp = self.filename.with_suffix(self.filename.suffix + '.part')
                    temp.write_bytes(data)
                    temp.replace(self.filename)
                    self.last_data = data
                    self.completed += 1
                self.valid += 1
                self.message_port_pub(pmt.intern('ack'), message(ack.pack(self.c.payload_bytes)))
            except ValueError:
                self.rejected += 1
        return len(inputs[0])
