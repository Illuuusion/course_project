import numpy as np
from gnuradio import gr
import pmt

class blk(gr.basic_block):
    """
    Tag-Based Deframer
    Ждет тег от C++ коррелятора, отсчитывает 1000 байт, 
    маркирует для LDPC и игнорирует любой сдвиг ритма.
    """
    def __init__(self, sync_tag="sync_found", payload_len=1000):
        gr.basic_block.__init__(
            self, name="Tag Deframer",
            in_sig=[np.int8], out_sig=[np.int8]
        )
        self.sync_tag = pmt.intern(sync_tag)
        self.payload_len = payload_len
        self.state = 0
        self.bytes_copied = 0

    def general_work(self, input_items, output_items):
        in_data = input_items[0]
        out = output_items[0]
        consumed = 0
        produced = 0

        while consumed < len(in_data) and produced < len(out):
            if self.state == 0: # Ищем тег
                tags = self.get_tags_in_window(0, consumed, len(in_data), self.sync_tag)
                if tags:
                    # Тег найден! Перематываем к нему
                    tag_offset_in_buffer = tags[0].offset - self.nitems_read(0)
                    consumed = int(tag_offset_in_buffer)
                    self.state = 1
                    self.bytes_copied = 0
                else:
                    # Тегов нет, сбрасываем мусор
                    consumed = len(in_data)
                    
            elif self.state == 1: # Читаем полезные данные
                to_copy = min(self.payload_len - self.bytes_copied, 
                              len(in_data) - consumed, 
                              len(out) - produced)
                if to_copy > 0:
                    # Вешаем тег для LDPC на первый байт кадра
                    if self.bytes_copied == 0:
                        self.add_item_tag(0, self.nitems_written(0) + produced, 
                                          pmt.intern("packet_len"), 
                                          pmt.from_long(self.payload_len))
                        
                    out[produced : produced + to_copy] = in_data[consumed : consumed + to_copy]
                    consumed += to_copy
                    produced += to_copy
                    self.bytes_copied += to_copy
                    
                if self.bytes_copied == self.payload_len:
                    self.state = 0 # Кадр собран, ждем следующий тег
                    
                if to_copy == 0:
                    break # Кончилось место
                    
        self.consume(0, consumed)
        return produced