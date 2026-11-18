import numpy as np
import struct
import os
import time
import builtins
from gnuradio import gr

SYNC = 0xDEADBEEF
SYNC_BYTES = struct.pack("<I", SYNC) # 4 байта DEADBEEF для быстрого поиска
HEADER_FORMAT = "<I I H H"
HEADER_SIZE = 12
FLAG_LAST = 0x0001
FLAG_FILE_INFO = 0x0002

class blk(gr.basic_block):
    def __init__(self, output_dir=r"C:\Users\Kirill\Desktop\new papka\7 sem\kursach\ress"):
        gr.basic_block.__init__(self, name="File Packet Sink", in_sig=[np.int8], out_sig=None)
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        
        self.buf = bytearray()
        self.file = None
        self.packet_count = 0
        self.total_payload = 0

    def general_work(self, input_items, output_items):
        if getattr(builtins, 'KURS_DONE', False):
            return -1

        in_data = input_items[0]
        if len(in_data) == 0:
            return 0

        self.buf.extend(in_data.tobytes())
        consumed = len(in_data)

        while True:
            # 1. СКОЛЬЗЯЩИЙ ПОИСК: Ищем DEADBEEF, игнорируя эфирный шум!
            sync_idx = self.buf.find(SYNC_BYTES)
            if sync_idx == -1:
                if len(self.buf) > 3:
                    del self.buf[:-3] # Оставляем хвост на случай разрыва слова
                break
                
            if sync_idx > 0:
                del self.buf[:sync_idx] # Удаляем весь мусор до заголовка
                
            # 2. Теперь буфер начинается ровно с DEADBEEF
            if len(self.buf) < HEADER_SIZE:
                break

            sync, seq, payload_len, flags = struct.unpack_from(HEADER_FORMAT, self.buf, 0)
            total_packet_len = HEADER_SIZE + payload_len
            
            if len(self.buf) < total_packet_len:
                break

            payload = bytes(self.buf[HEADER_SIZE:total_packet_len])
            del self.buf[:total_packet_len]
            self.packet_count += 1

            # 3. Обработка пакета
            if flags & FLAG_FILE_INFO:
                filename = payload.decode("utf-8", errors="ignore")
                out_path = os.path.join(self.output_dir, filename)
                self.file = open(out_path, "wb")
                continue

            if self.file is not None:
                self.file.write(payload)
                self.total_payload += len(payload)

            # 4. Финиш и замер скорости
            if flags & FLAG_LAST:
                if self.file:
                    self.file.close()
                
                # Считаем скорость
                tx_start = getattr(builtins, 'KURS_START', time.time())
                elapsed = time.time() - tx_start
                speed_kbps = (self.total_payload / 1024) / elapsed if elapsed > 0 else 0
                
                print(f"[RX] Transfer DONE in {elapsed:.2f} seconds!")
                print(f"[RX] Received: {self.packet_count} pkts, {self.total_payload} bytes.")
                print(f"[RX] Average Speed: {speed_kbps:.2f} KB/s")
                
                # Даем команду передатчику остановиться
                builtins.KURS_DONE = True
                self.consume(0, consumed)
                return -1

        self.consume(0, consumed)
        return 0