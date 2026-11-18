import pytest
from digital_link import pluto


def test_tx_off_before_any_discovery(monkeypatch):
    monkeypatch.delenv('DL_RF_TX_AUTHORIZED',raising=False)
    def forbidden(*args):
        pytest.fail('Discovery must not run before TX authorization')
    monkeypatch.setattr(pluto,'resolve_uri',forbidden)
    with pytest.raises(PermissionError,match='RF TX OFF'):
        pluto.make_sink()


def test_arq_rx_checks_tx_authorization_before_device_access(monkeypatch):
    monkeypatch.delenv('DL_RF_TX_AUTHORIZED',raising=False)
    def forbidden(**kwargs):
        pytest.fail('ARQ RX must check TX authorization before opening a device')
    monkeypatch.setattr(pluto,'make_source',forbidden)
    with pytest.raises(PermissionError,match='RF TX OFF'):
        pluto.make_arq_source()

@pytest.mark.parametrize('missing',['DL_RF_FREQUENCY','DL_RF_BANDWIDTH','DL_RF_ATTENUATION'])
def test_tx_requires_complete_request(monkeypatch,missing):
    values={'DL_RF_TX_AUTHORIZED':'YES','DL_RF_FREQUENCY':'915000000',
            'DL_RF_BANDWIDTH':'1000000','DL_RF_ATTENUATION':'60'}
    for k,v in values.items():monkeypatch.setenv(k,v)
    monkeypatch.delenv(missing)
    with pytest.raises(PermissionError):pluto.tx_settings()


def test_uri_ambiguity_and_explicit(monkeypatch):
    monkeypatch.delenv('DL_PLUTO_URI',raising=False)
    monkeypatch.setattr(pluto,'discover',lambda:[])
    with pytest.raises(RuntimeError):pluto.resolve_uri()
    assert pluto.resolve_uri('usb:4.5.6')=='usb:4.5.6'
    devices=[{'uri':'usb:1.2.3','description':'PlutoSDR serial=A'}]
    monkeypatch.setattr(pluto,'discover',lambda:devices)
    assert pluto.resolve_uri()=='usb:1.2.3'
    devices.append({'uri':'ip:test','description':'PlutoSDR serial=B'})
    with pytest.raises(RuntimeError):pluto.resolve_uri()


def test_installed_iio_api():
    iio=pytest.importorskip('gnuradio.iio')
    for clsname in ['fmcomms2_sink_fc32','fmcomms2_source_fc32']:
        cls=getattr(iio,clsname)
        for method in ['set_samplerate','set_frequency','set_filter_params','set_len_tag_key']:
            assert hasattr(cls,method),(clsname,method)
    assert hasattr(iio.fmcomms2_sink_fc32,'set_bandwidth')
    assert not hasattr(iio.fmcomms2_source_fc32,'set_bandwidth')
    lib,path=pluto.library()
    assert 'iio' in path
    assert lib.iio_create_scan_context
