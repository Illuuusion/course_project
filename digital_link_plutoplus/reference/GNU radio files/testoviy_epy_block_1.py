"""
Embedded Python Blocks:

Each time this file is saved, GRC will instantiate the first class it finds
to get ports and parameters of your block. The arguments to __init__  will
be the parameters. All of them are required to have default values!
"""

import numpy as np
import struct
from gnuradio import gr


SYNC = 0xDEADBEEF
HEADER_SIZE = 12
MAX_PAYLOAD = 1024


class blk(gr.basic_block):

    def __init__(
        self,
        output_filepath=r"C:\Users\Kirill\Desktop\new papka\7 sem\kursach\ress\rec.bin"
    ):

        gr.basic_block.__init__(
            self,
            name="File Packet Sink",
            in_sig=[np.int8],
            out_sig=None
        )

        self.output_filepath = output_filepath

        self.buffer = bytearray()

        self.file = open(
            output_filepath,
            "wb"
        )

        self.expected_seq = 0
        self.packet_count = 0
        self.total_payload = 0

        self.finished = False

        print("[RX] Output:", output_filepath)

    def process_buffer(self):

        while True:

            # Ждём полный header
            if len(self.buffer) < HEADER_SIZE:
                return

            # Читаем header
            sync, seq, length, flags = struct.unpack(
                "<I I H H",
                self.buffer[:HEADER_SIZE]
            )

            # Диагностика первых пакетов
            if self.packet_count < 5:

                print(
                    "[RX] HEADER:",
                    "sync=0x%08X" % sync,
                    "seq=", seq,
                    "length=", length,
                    "flags=", flags,
                    "buffer=", len(self.buffer)
                )

            # Проверяем SYNC
            if sync != SYNC:

                print(
                    "[RX] ERROR: SYNC lost"
                )

                print(
                    "[RX] First 32 bytes:"
                )

                print(
                    bytes(self.buffer[:32]).hex(" ")
                )

                self.finished = True
                return

            # Проверяем длину
            if length > MAX_PAYLOAD:

                print(
                    "[RX] ERROR: invalid length:",
                    length
                )

                self.finished = True
                return

            packet_size = HEADER_SIZE + length

            # Ждём полный packet
            if len(self.buffer) < packet_size:
                return

            # Проверяем sequence
            if seq != self.expected_seq:

                print(
                    "[RX] ERROR: expected seq",
                    self.expected_seq,
                    "got",
                    seq
                )

                self.finished = True
                return

            # Payload
            payload = self.buffer[
                HEADER_SIZE:
                HEADER_SIZE + length
            ]

            self.file.write(payload)

            # Удаляем packet
            del self.buffer[:packet_size]

            self.packet_count += 1
            self.total_payload += length
            self.expected_seq += 1

            if self.packet_count % 100 == 0:

                print(
                    "[RX] packets=",
                    self.packet_count,
                    "payload=",
                    self.total_payload
                )

            # LAST
            if flags & 1:

                print(
                    "[RX] LAST packet:",
                    seq
                )

                print(
                    "[RX] Packets:",
                    self.packet_count
                )

                print(
                    "[RX] Payload:",
                    self.total_payload,
                    "bytes"
                )

                self.file.flush()
                self.file.close()
                self.file = None

                self.finished = True

                return

    def general_work(self, input_items, output_items):

    	data = input_items[0]
    	n = len(data)

    	if n > 0:
    	    self.buffer.extend(data.tobytes())
    	    self.process_buffer()

    	# ВАЖНО:
    	# мы уже скопировали все входные данные в self.buffer,
    	# поэтому сообщаем GNU Radio, что все они потреблены.
    	self.consume(0, n)

    	return 0

    def stop(self):

        if self.file is not None:

            self.file.flush()
            self.file.close()
            self.file = None

        print(
            "[RX] stopped, packets=",
            self.packet_count,
            "payload=",
            self.total_payload
        )

        return True