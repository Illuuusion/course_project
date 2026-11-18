"""The presentation must never mistake an old file for a current reception."""
import os
from types import SimpleNamespace
import pytest


def test_text_monitor_uses_current_sink_and_labels_last_success(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    Qt=pytest.importorskip('PyQt5.Qt')
    from digital_link.demo_view import TextMonitor
    app=Qt.QApplication.instance() or Qt.QApplication([])
    source=tmp_path/'message.txt';source.write_text('Привет, GNU Radio!',encoding='utf8')
    (tmp_path/'received.txt').write_bytes(source.read_bytes())  # stale disk success
    sink=SimpleNamespace(valid=0,last_data=None)
    widget=TextMonitor(source,lambda:sink)
    try:
        widget.refresh()
        assert 'PASS' not in widget.status.text()
        sink.last_data=source.read_bytes();sink.valid=2
        widget.refresh()
        assert widget.tx.toPlainText()==widget.rx.toPlainText()
        assert 'PASS' in widget.status.text()
        widget.refresh()  # no new packet: keep explicitly labelled last success
        assert 'последний успех' in widget.status.text()
        app.processEvents()
    finally:
        widget.timer.stop();widget.close()


def test_image_monitor_waits_for_current_complete_reception(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    Qt=pytest.importorskip('PyQt5.Qt')
    from pathlib import Path
    from digital_link.demo_view import TextMonitor
    app=Qt.QApplication.instance() or Qt.QApplication([])
    source=Path(__file__).resolve().parents[1]/'examples/cat.jpg'
    (tmp_path/'cat_received.jpg').write_bytes(source.read_bytes())  # stale disk success
    sink=SimpleNamespace(valid=0,last_data=None)
    widget=TextMonitor(source,lambda:sink)
    try:
        widget.refresh()
        assert widget.is_image
        assert not widget.tx.pixmap().isNull()
        assert widget.rx.pixmap() is None
        assert 'PASS' not in widget.status.text()
        sink.valid=1  # partial reception is not a full image
        widget.refresh()
        assert widget.rx.pixmap() is None
        sink.last_data=source.read_bytes();sink.valid=82
        widget.refresh()
        assert not widget.rx.pixmap().isNull()
        assert widget.tx.pixmap().toImage()==widget.rx.pixmap().toImage()
        assert 'PASS' in widget.status.text()
        widget.refresh()
        assert 'последний успех' in widget.status.text()
        app.processEvents()
    finally:
        widget.timer.stop();widget.close()
