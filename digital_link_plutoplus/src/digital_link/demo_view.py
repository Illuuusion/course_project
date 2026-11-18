"""Read-only text/image display embedded in the GNU Radio Qt flowgraph."""
from pathlib import Path
import time
from PyQt5 import Qt


class ArqMonitor(Qt.QGroupBox):
    def __init__(self, sender=lambda: None, receiver=lambda: None, parent=None):
        super().__init__('Stop-and-wait ARQ', parent)
        self.sender=sender;self.receiver=receiver
        layout=Qt.QVBoxLayout(self)
        self.status=Qt.QLabel();self.status.setWordWrap(True)
        self.text=Qt.QPlainTextEdit();self.text.setReadOnly(True)
        layout.addWidget(self.status);layout.addWidget(self.text)
        self.last_data=None
        self.timer=Qt.QTimer(self)
        self.timer.timeout.connect(self.refresh);self.timer.start(200)

    def refresh(self):
        source=self.sender();sink=self.receiver()
        status=[]
        if source is not None:
            s=source.sender
            state='Доставлено: все ACK получены' if s.complete else (
                'Ошибка: исчерпан лимит попыток' if s.failed else 'Ожидание ACK')
            status.append(f'{state} | подтверждено {s.index}/{len(s.packets)} | '
                          f'передач {s.transmissions}, повторов {s.retransmissions}')
        if sink is not None:
            status.append(f'RX: уникальных пакетов {sink.receiver.next_seq}, '
                          f'дубликатов {sink.receiver.duplicates}, полных файлов {sink.completed}')
            if sink.last_data is not None and sink.last_data!=self.last_data:
                self.last_data=sink.last_data
                self.text.setPlainText(display_bytes(sink.last_data))
        self.status.setText('\n'.join(status))


def display_bytes(data):
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return '[binary data, hex]\n'+data.hex(' ')


class TextMonitor(Qt.QGroupBox):
    def __init__(self, filename, sink, parent=None):
        super().__init__('Text transfer / передача текста', parent)
        self.source=Path(filename).read_bytes()
        self.sink=sink
        self.last_valid=0;self.last_update=None
        self.last_data=None
        pixmap=Qt.QPixmap()
        self.is_image=pixmap.loadFromData(self.source)
        layout=Qt.QGridLayout(self)
        if self.is_image:
            self.setTitle('Image transfer / передача изображения')
        layout.addWidget(Qt.QLabel('TX — исходное изображение' if self.is_image else 'TX — исходный текст'),0,0)
        layout.addWidget(Qt.QLabel('RX — последний полный файл, проверенный CRC'),0,1)
        if self.is_image:
            self.tx=Qt.QLabel();self.rx=Qt.QLabel('Ожидание полного изображения…')
            self.tx.setPixmap(pixmap.scaled(330,250,Qt.Qt.KeepAspectRatio,Qt.Qt.SmoothTransformation))
        else:
            self.tx=Qt.QPlainTextEdit(display_bytes(self.source))
            self.rx=Qt.QPlainTextEdit('Ожидание полного сообщения…')
        for column,widget in enumerate([self.tx,self.rx]):
            if self.is_image:
                widget.setAlignment(Qt.Qt.AlignCenter);widget.setMinimumHeight(100)
            else:
                widget.setReadOnly(True);widget.setMaximumHeight(85)
            layout.addWidget(widget,1,column)
        self.status=Qt.QLabel('Ожидание CRC-валидных пакетов')
        self.status.setWordWrap(True)
        layout.addWidget(self.status,2,0,1,2)
        self.timer=Qt.QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(200)

    def refresh(self):
        sink=self.sink()
        if sink.valid!=self.last_valid:
            self.last_valid=sink.valid;self.last_update=time.monotonic()
        data=sink.last_data
        if data is not None and data!=self.last_data:
            if self.is_image:
                pixmap=Qt.QPixmap()
                if pixmap.loadFromData(data):
                    self.rx.setPixmap(pixmap.scaled(330,250,Qt.Qt.KeepAspectRatio,Qt.Qt.SmoothTransformation))
                else:
                    self.rx.setText('Принятый файл не декодируется как изображение')
            else:
                self.rx.setPlainText(display_bytes(data))
            self.last_data=data
        result='PASS: TX = RX (байт-в-байт)' if data==self.source else 'Ожидание полного файла'
        age='ещё нет' if self.last_update is None else f'{time.monotonic()-self.last_update:.1f} с назад'
        self.status.setText(f'{result} | CRC-валидных пакетов: {sink.valid} | '
                            f'последний: {age}. RX сохраняет последний успех при росте шума.')
