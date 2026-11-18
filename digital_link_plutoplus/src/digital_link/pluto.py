"""Read-only discovery using the libiio v0 ABI used by the installed gr-iio.
TX constructors are guarded BEFORE any IIO context/sink is created.
"""
import argparse
import ctypes as ct
from ctypes.util import find_library
import json
import os
from pathlib import Path
import subprocess
import sys
import warnings


def library():
    candidates=[Path(sys.prefix)/'lib/libiio.0.dylib',Path(sys.prefix)/'lib/libiio.so.0']
    path=next((str(p) for p in candidates if p.exists()),None)
    if path is None:
        path=find_library('iio')
    if not path:
        raise RuntimeError('libiio v0.x is required for the GNU Radio 3.10 gr-iio adapter')
    lib=ct.CDLL(path)
    signatures={
        'iio_create_scan_context':(ct.c_void_p,[ct.c_char_p,ct.c_uint]),
        'iio_scan_context_get_info_list':(ct.c_ssize_t,[ct.c_void_p,ct.POINTER(ct.POINTER(ct.c_void_p))]),
        'iio_context_info_get_uri':(ct.c_char_p,[ct.c_void_p]),
        'iio_context_info_get_description':(ct.c_char_p,[ct.c_void_p]),
        'iio_context_info_list_free':(None,[ct.POINTER(ct.c_void_p)]),
        'iio_scan_context_destroy':(None,[ct.c_void_p]),
        'iio_create_context_from_uri':(ct.c_void_p,[ct.c_char_p]),
        'iio_context_set_timeout':(ct.c_int,[ct.c_void_p,ct.c_uint]),
        'iio_context_destroy':(None,[ct.c_void_p]),
        'iio_context_get_devices_count':(ct.c_uint,[ct.c_void_p]),
        'iio_context_get_device':(ct.c_void_p,[ct.c_void_p,ct.c_uint]),
        'iio_context_find_device':(ct.c_void_p,[ct.c_void_p,ct.c_char_p]),
        'iio_device_find_channel':(ct.c_void_p,[ct.c_void_p,ct.c_char_p,ct.c_bool]),
        'iio_device_get_id':(ct.c_char_p,[ct.c_void_p]),
        'iio_device_get_name':(ct.c_char_p,[ct.c_void_p]),
        'iio_device_get_channels_count':(ct.c_uint,[ct.c_void_p]),
        'iio_device_get_channel':(ct.c_void_p,[ct.c_void_p,ct.c_uint]),
        'iio_channel_get_id':(ct.c_char_p,[ct.c_void_p]),
        'iio_channel_is_output':(ct.c_bool,[ct.c_void_p]),
        'iio_channel_get_attrs_count':(ct.c_uint,[ct.c_void_p]),
        'iio_channel_get_attr':(ct.c_char_p,[ct.c_void_p,ct.c_uint]),
        'iio_channel_attr_read':(ct.c_ssize_t,[ct.c_void_p,ct.c_char_p,ct.c_void_p,ct.c_size_t]),
        'iio_channel_attr_write_longlong':(ct.c_int,[ct.c_void_p,ct.c_char_p,ct.c_longlong]),
    }
    for name,(restype,argtypes) in signatures.items():
        fn=getattr(lib,name);fn.restype=restype;fn.argtypes=argtypes
    return lib,path


def text(value):
    return value.decode(errors='replace') if value else ''


def _scan(backend):
    lib,_=library()
    scan=lib.iio_create_scan_context(backend.encode(),0)
    if not scan:
        raise RuntimeError('Cannot create libiio scan context')
    infos=ct.POINTER(ct.c_void_p)()
    result=[]
    try:
        count=lib.iio_scan_context_get_info_list(scan,ct.byref(infos))
        if count<0:
            raise RuntimeError(f'libiio scan failed: {count}')
        for i in range(count):
            result.append({'uri':text(lib.iio_context_info_get_uri(infos[i])),
                           'description':text(lib.iio_context_info_get_description(infos[i]))})
    finally:
        if infos:
            lib.iio_context_info_list_free(infos)
        lib.iio_scan_context_destroy(scan)
    return result


def discover(diagnostics=None):
    # libiio 0.26 may abort in CFNetServiceBrowser when macOS denies mDNS.
    # Isolate native backends in finite child processes, preserving USB results.
    result=[]
    for backend in ['usb','ip']:
        try:
            child=subprocess.run([sys.executable,'-m','digital_link.pluto','--scan-backend',backend],
                                 capture_output=True,text=True,timeout=8)
            if child.returncode:
                raise RuntimeError(f'exit={child.returncode}, {child.stderr.strip()}')
            result.extend(json.loads(child.stdout))
        except (subprocess.TimeoutExpired,RuntimeError,json.JSONDecodeError) as exc:
            detail=f'{backend} discovery unavailable: {exc}'
            if diagnostics is not None:
                diagnostics.append(detail)
            else:
                warnings.warn(detail,RuntimeWarning)
    return result


def resolve_uri(uri=''):
    requested=uri or os.environ.get('DL_PLUTO_URI','')
    if requested:
        return requested
    devices=discover()
    candidates=[d for d in devices if any(s in d['description'].lower() for s in ['pluto','ad936','analog devices'])]
    if len(candidates)!=1:
        raise RuntimeError(f'Expected one Pluto context, found {len(candidates)}; supply --uri. Discovered: {devices}')
    return candidates[0]['uri']


def inspect(uri):
    lib,path=library()
    context=lib.iio_create_context_from_uri(uri.encode())
    if not context:
        raise RuntimeError(f'Cannot open IIO URI {uri}')
    result={'uri':uri,'library':path,'devices':[]}
    try:
        lib.iio_context_set_timeout(context,3000)
        for i in range(lib.iio_context_get_devices_count(context)):
            device=lib.iio_context_get_device(context,i)
            entry={'id':text(lib.iio_device_get_id(device)), 'name':text(lib.iio_device_get_name(device)), 'channels':[]}
            for j in range(lib.iio_device_get_channels_count(device)):
                ch=lib.iio_device_get_channel(device,j)
                c={'id':text(lib.iio_channel_get_id(ch)),'output':bool(lib.iio_channel_is_output(ch)),'attrs':{}}
                for k in range(lib.iio_channel_get_attrs_count(ch)):
                    attr=lib.iio_channel_get_attr(ch,k)
                    buf=ct.create_string_buffer(16384)
                    n=lib.iio_channel_attr_read(ch,attr,buf,len(buf))
                    c['attrs'][text(attr)]=text(buf.value).strip() if n>=0 else {'read_error':n}
                entry['channels'].append(c)
            result['devices'].append(entry)
    finally:
        lib.iio_context_destroy(context)
    return result


def tx_settings():
    """Only an explicit per-process request permits constructing the sink."""
    if os.environ.get('DL_RF_TX_AUTHORIZED')!='YES':
        raise PermissionError('RF TX OFF: explicit --enable-rf plus frequency, bandwidth and attenuation required')
    required=['DL_RF_FREQUENCY','DL_RF_BANDWIDTH','DL_RF_ATTENUATION']
    if any(not os.environ.get(k) for k in required):
        raise PermissionError('RF TX OFF: missing frequency/bandwidth/attenuation')
    frequency=int(os.environ[required[0]]);bandwidth=int(os.environ[required[1]])
    attenuation=float(os.environ[required[2]])
    if frequency<=0 or bandwidth<=0 or not 0<=attenuation<=89.75:
        raise ValueError('Invalid RF settings; device support must be checked separately')
    return frequency,bandwidth,attenuation


# Import GNU Radio only for adapters, keeping discovery usable without GNU Radio.
def make_sink(uri='',sample_rate=2_000_000,buffer_size=32768,frequency=None):
    requested_frequency,bandwidth,attenuation=tx_settings()  # must precede discovery/IIO
    frequency=requested_frequency if frequency is None else int(frequency)
    if frequency<=0:
        raise ValueError('Invalid RF frequency')
    resolved=resolve_uri(uri)
    from gnuradio import iio
    sink=iio.fmcomms2_sink_fc32(resolved,[True,True],buffer_size,False)
    sink.set_len_tag_key('')
    sink.set_bandwidth(bandwidth)
    sink.set_frequency(frequency)
    sink.set_samplerate(sample_rate)
    sink.set_attenuation(0,attenuation)
    sink.set_filter_params('Auto','',0,0)
    sink.set_bandwidth(bandwidth)
    return sink


def set_rx_bandwidth(uri,bandwidth):
    """gr-iio 3.10 Source exposes no bandwidth setter; use its libiio v0 ABI.
    This is an ordinary volatile RX configuration, no firmware/EEPROM writes.
    The device driver validates the requested value.
    """
    lib,_=library()
    context=lib.iio_create_context_from_uri(uri.encode())
    if not context:
        raise RuntimeError('Cannot open context to configure RX bandwidth')
    try:
        lib.iio_context_set_timeout(context,3000)
        phy=lib.iio_context_find_device(context,b'ad9361-phy')
        channel=lib.iio_device_find_channel(phy,b'voltage0',False) if phy else None
        if not channel:
            raise RuntimeError('Missing ad9361-phy RX voltage0')
        status=lib.iio_channel_attr_write_longlong(channel,b'rf_bandwidth',bandwidth)
        if status<0:
            raise RuntimeError(f'Device rejected RX rf_bandwidth={bandwidth}: {status}')
    finally:
        lib.iio_context_destroy(context)


def make_source(uri='',sample_rate=2_000_000,frequency=915_000_000,bandwidth=1_000_000,buffer_size=32768):
    from gnuradio import iio
    resolved=resolve_uri(uri)
    source=iio.fmcomms2_source_fc32(resolved,[True,True],buffer_size)
    source.set_len_tag_key('packet_len')
    source.set_frequency(frequency)
    source.set_samplerate(sample_rate)
    source.set_gain_mode(0,'slow_attack')
    source.set_quadrature(True);source.set_rfdc(True);source.set_bbdc(True)
    source.set_filter_params('Auto','',0,0)
    set_rx_bandwidth(resolved,bandwidth)
    return source


def make_arq_source(**kwargs):
    """Both ARQ endpoints transmit; check authorization before opening RX too."""
    tx_settings()
    return make_source(**kwargs)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--uri',default='')
    ap.add_argument('--output',default='results/pluto_discovery.json')
    ap.add_argument('--scan-backend',choices=['usb','ip'],help=argparse.SUPPRESS)
    args=ap.parse_args()
    if args.scan_backend:
        print(json.dumps(_scan(args.scan_backend)))
        return
    diagnostics=[]
    result={'rf_tx':'OFF','contexts':discover(diagnostics),'diagnostics':diagnostics}
    if args.uri:
        result['device']=inspect(args.uri)
    else:
        candidates=[x for x in result['contexts'] if 'pluto' in x['description'].lower()]
        if len(candidates)==1:
            result['device']=inspect(candidates[0]['uri'])
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
