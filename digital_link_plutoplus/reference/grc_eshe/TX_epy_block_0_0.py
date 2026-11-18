import numpy as np
import struct
import os
import time
import builtins
from gnuradio import gr

SYNC = 0xDEADBEEF
HEADER_FORMAT = "<I I H H"
HEADER_SIZE = 12
FLAG_LAST = 0x0001
FLAG_FILE_INFO = 0x0002

class blk(gr.basic_block):
    def __init__(self, filepath=r"C:\\Users\\Kirill\\Desktop\\programms\\files(py)\\kursach_4_kurs\\snd\\sample-12s.wav", payload_size=1024):
        gr.basic_block.__init__(self, name="File Packet Source", in_sig=None, out_sig=[np.int8])
        self.filepath = filepath
        self.payload_size = payload_size
        self.file = open(filepath, "rb")
        self.filename = os.path.basename(filepath).encode("utf-8")
        
        self.seq = 0
        # ПРЕАМБУЛА: 1000 байт чередующихся битов 10101010 (0xAA)
        # Это даст приемнику около 13 миллисекунд чистого сигнала для настройки петель
        self.pending = b"\xAA" * 1000 #b""  
        self.info_sent = False
        self.finished = False
        self.stats_printed = False
        
        self.packet_count = 0
        self.total_payload = 0
        
        # Глобальные переменные для связи с RX
        builtins.KURS_DONE = False
        builtins.KURS_START = None
        
        print(f"[TX] Start transmitting: {os.path.basename(filepath)}")

    def make_packet(self, is_info):
        if is_info:
            payload = self.filename
            flags = FLAG_FILE_INFO
            self.info_sent = True
        else:
            payload = self.file.read(self.payload_size)
            if not payload:
                self.file.close()
                self.file = None
                self.finished = True
                return None
            
            # Проверка на конец файла
            next_byte = self.file.read(1)
            if next_byte:
                self.file.seek(-1, 1)
                flags = 0
            else:
                flags = FLAG_LAST
                self.file.close()
                self.file = None
                self.finished = True
                
            self.total_payload += len(payload)
            
        header = struct.pack(HEADER_FORMAT, SYNC, self.seq, len(payload), flags)
        self.seq += 1
        self.packet_count += 1
        return header + payload

    def general_work(self, input_items, output_items):
        # Если RX сообщил о получении последнего пакета - завершаем граф!
        if getattr(builtins, 'KURS_DONE', False):
            return -1

        out = output_items[0]
        produced = 0

        # Засекаем время старта
        if builtins.KURS_START is None:
            builtins.KURS_START = time.time()

        while produced < len(out):
            if self.pending:
                n = min(len(self.pending), len(out) - produced)
                out[produced:produced+n] = np.frombuffer(self.pending[:n], dtype=np.int8)
                self.pending = self.pending[n:]
                produced += n
                continue

            if self.finished:
                if not self.stats_printed:
                    elapsed = time.time() - builtins.KURS_START
                    print(f"[TX] File completely read in {elapsed:.2f} s. Packets: {self.packet_count}. Bytes: {self.total_payload}. Waiting for RX...")
                    self.stats_printed = True
                
                # Гоним нули, чтобы протолкнуть данные через фильтры
                n = len(out) - produced
                out[produced:produced+n] = 0
                produced += n
                break

            packet = self.make_packet(not self.info_sent)
            if packet is not None:
                self.pending = packet

        return produced