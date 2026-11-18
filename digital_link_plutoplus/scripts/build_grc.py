"""Generate editable GRC 3.10 YAML and local block definitions from protocol sizes.
Run after changing config/default.json. No RF constructors run during generation.
"""
from pathlib import Path
import yaml
from digital_link.config import Config
from digital_link.gr_blocks import sizes

ROOT=Path(__file__).resolve().parents[1]
C=Config.load(ROOT/'config/default.json')
RAW,INFO,BODY,FRAME=sizes(C)
LIB=ROOT/'grc/blocks';LIB.mkdir(exist_ok=True)


def port(dtype='byte',vlen=1,label=None):
    p={'domain':'stream','dtype':dtype}
    if vlen!=1:p['vlen']=vlen
    if label:p['label']=label
    return p


def definition(name,label,cls,ins,outs,params=None,make=None,imports=None):
    p=[{'id':'config_path','label':'Config JSON','dtype':'file_open','default':'config/default.json'}]
    p+=params or []
    d={'id':'dl_'+name,'label':label,'category':'[Digital Link Pluto+]','flags':['python'],
       'parameters':p,'inputs':ins,'outputs':outs,'templates':{
           'imports':imports or 'from digital_link import gr_blocks as dl',
           'make':make or f'dl.{cls}(config_path=${{config_path}})'},'file_format':1}
    LIB.joinpath('dl_'+name+'.block.yml').write_text(yaml.safe_dump(d,sort_keys=False))


def main():
    definition('packet_source','Packetize / CRC-32 / pad','PacketSource',[],[port(vlen=RAW)],
        [{'id':'filename','label':'Input file','dtype':'file_open','default':'examples/message.txt'},
         {'id':'repeat','label':'Repeat transfer','dtype':'bool','default':'False'}],
        'dl.PacketSource(filename=${filename},config_path=${config_path},repeat=${repeat})')
    stages=[('4b5b','4B/5B','BlockEncode',RAW,INFO),
        ('scramble','Additive PN scrambler / reset each frame','Scramble',INFO,INFO),
        ('conv','Convolutional K=3 R=1/2 (7,5) + tail 00','ConvolutionalEncode',INFO,BODY),
        ('frame','Uncoded preamble + sync + protected body','AddTraining',BODY,FRAME),
        ('deframe','Sync word / polarity / extract frame','RemoveTraining',FRAME,BODY),
        ('viterbi','Viterbi K=3 / zero end state','ViterbiDecode',BODY,INFO),
        ('descramble','Additive PN descrambler / frame reset','Scramble',INFO,INFO),
        ('5b4b','5B/4B / reject invalid code groups','BlockDecode',INFO,RAW)]
    for name,label,cls,nin,nout in stages:
        definition(name,label,cls,[port(vlen=nin)],[port(vlen=nout)],
                   make='dl.Scramble(config_path=${config_path},inverse=True)' if name=='descramble' else None)
    definition('modulate','BPSK 0=+1 / 1=-1 + TX RRC','Modulate',[port(vlen=FRAME)],[port('complex')],
        [{'id':'pad_samples','label':'Extra zero IQ samples per burst (IIO flushing)','dtype':'int','default':'0'}],
        'dl.Modulate(config_path=${config_path},pad_samples=${pad_samples})')
    definition('synchronize','Matched RRC / timing / CFO / phase / decisions','Synchronize',
               [port('complex')],[port(vlen=FRAME,label='bits'),port('complex',FRAME,'symbols'),port('float',label='sample')])
    definition('packet_sink','CRC-32 / reorder / recover file','PacketSink',[port(vlen=RAW)],[],
        [{'id':'filename','label':'Recovered file','dtype':'file_save','default':'results/grc_received.bin'}],
        'dl.PacketSink(filename=${filename},config_path=${config_path})')
    definition('metrics','Simulation BER pre/post FEC / PER','SimulationMetrics',
        [port(vlen=FRAME),port('float')],[port('float'),port('float'),port('float')],
        [{'id':'filename','label':'Reference input (simulation only)','dtype':'file_open','default':'examples/message.txt'}],
        'dl.SimulationMetrics(filename=${filename},config_path=${config_path})')
    # A read-only widget inside the generated Qt window; no DSP or RF access.
    monitor={'id':'dl_text_monitor','label':'TX / recovered UTF-8 text (CRC checked)',
        'category':'[Digital Link Pluto+]','flags':['python'],
        'parameters':[{'id':'filename','label':'Source file','dtype':'file_open','default':'examples/message.txt'},
                      {'id':'gui_hint','label':'GUI Hint','dtype':'gui_hint','hide':'part'}],
        'templates':{'imports':'from digital_link.demo_view import TextMonitor',
                     'make':'TextMonitor(${filename}, lambda: self.recovered_file, parent=self)\n'
                            '${gui_hint() % ("self." + str(id))}'},'file_format':1}
    LIB.joinpath('dl_text_monitor.block.yml').write_text(yaml.safe_dump(monitor,sort_keys=False))
    definition('pluto_sink','Pluto+ IIO Sink / RF TX OFF by default',None,[port('complex')],[],
        [{'id':'uri','label':'IIO URI (empty=discover)','dtype':'string','default':"''"},
         {'id':'sample_rate','label':'Sample rate','dtype':'int','default':str(C.sample_rate)}],
        'pluto.make_sink(uri=${uri},sample_rate=${sample_rate})','from digital_link import pluto')
    definition('pluto_source','Pluto+ IIO Source / automatic discovery',None,[],[port('complex')],
        [{'id':'uri','label':'IIO URI (empty=discover)','dtype':'string','default':"''"},
         {'id':'sample_rate','label':'Sample rate','dtype':'int','default':str(C.sample_rate)},
         {'id':'frequency','label':'RX frequency','dtype':'int','default':'915000000'},
         {'id':'bandwidth','label':'RX bandwidth','dtype':'int','default':'1000000'}],
        'pluto.make_source(uri=${uri},sample_rate=${sample_rate},frequency=${frequency},bandwidth=${bandwidth})',
        'from digital_link import pluto')
    for mode in ['simulation','tx','rx']:
        graph(mode)
    arq_definitions()


def graph(mode):
    ids={'simulation':('link_simulation','01_link_simulation.grc'),
         'tx':('pluto_tx','02_pluto_tx.grc'),'rx':('pluto_rx','03_pluto_rx.grc')}
    ident,filename=ids[mode]
    d={'options':{'parameters':{'id':ident,'title':{'simulation':'Digital Link / BPSK Simulation','tx':'Pluto+ TX / RF OFF','rx':'Pluto+ RX'}[mode],
        'output_language':'python','generate_options':'qt_gui','run':'True','run_options':'run','catch_exceptions':'True',
        'description':'4B/5B -> PN -> K3 (7,5) -> BPSK/RRC; packet CRC32; project local blocks',
        'author':'Course project'},'states':{'coordinate':[8,8]}},'blocks':[],'connections':[],
        'metadata':{'file_format':1,'grc_version':'3.10.12.0'}}
    def add(name,bid,params=None,x=0,y=0):
        d['blocks'].append({'name':name,'id':bid,'parameters':{k:str(v) for k,v in (params or {}).items()},
             'states':{'coordinate':[x,y],'rotation':0,'state':'enabled'}})
    def wire(a,b,ap=0,bp=0):d['connections'].append([a,str(ap),b,str(bp)])
    add('samp_rate','variable',{'value':str(C.sample_rate)},240,8)
    add('frame_symbols','variable',{'value':str(FRAME)},420,8)
    add('project_paths','import',{'imports':'from digital_link.paths import project_path'},240,92)
    add('input_file','parameter',{'value':"project_path('examples/message.txt')",'type':'str'},600,8)
    add('config_path','parameter',{'value':"project_path('config/default.json')",'type':'str'},820,8)
    add('output_file','parameter',{'value':"project_path('results/grc_received.bin')",'type':'str'},1060,8)
    if mode=='simulation':
        add('noise_voltage','variable_qtgui_range',{'value':'0.18','start':'0.0','stop':'1.0','step':'0.01','label':'Channel noise voltage','gui_hint':'0,0,1,2'},1260,8)
        add('cfo','variable',{'value':'0.0007'},1480,8)
    if mode!='rx':
        chain=[('packets','dl_packet_source',{'filename':'input_file','repeat':'True' if mode=='simulation' else 'False','config_path':'config_path'}),
               ('block_code','dl_4b5b',{'config_path':'config_path'}),('pn','dl_scramble',{'config_path':'config_path'}),
               ('fec','dl_conv',{'config_path':'config_path'}),('framer','dl_frame',{'config_path':'config_path'}),
               ('bpsk_rrc','dl_modulate',{'config_path':'config_path','pad_samples':C.iio_buffer_size if mode=='tx' else 0})]
        for i,(name,bid,p) in enumerate(chain):
            add(name,bid,p,16+i*280,180)
            if i:wire(chain[i-1][0],name)
        if mode=='tx':
            add('rf_scale','blocks_multiply_const_vxx',{'type':'complex','const':'0.5'},1700,180)
            add('pluto_iio_sink','dl_pluto_sink',{'uri':"''",'sample_rate':'samp_rate','config_path':'config_path'},1900,180)
            wire('bpsk_rrc','rf_scale');wire('rf_scale','pluto_iio_sink')
    if mode=='simulation':
        add('channel','channels_channel_model',{'noise_voltage':'noise_voltage','freq_offset':'cfo','epsilon':'1.0','taps':'[1+0j]','seed':C.seed,'block_tags':'False'},1660,180)
        # Slow wall-clock playback only; sample_rate and all PHY parameters stay fixed.
        add('demo_throttle','blocks_throttle2',{'type':'complex','samples_per_second':'24000','vlen':'1','limit':'time','maximum':'0.05'},1660,360)
        wire('bpsk_rrc','demo_throttle');wire('demo_throttle','channel')
        add('receiver_sync','dl_synchronize',{'config_path':'config_path'},1660,420)
        wire('channel','receiver_sync')
    if mode=='rx':
        add('rx_frequency','variable',{'value':'915000000'},1260,8)
        add('rx_bandwidth','variable',{'value':'1000000'},1440,8)
        add('pluto_iio_source','dl_pluto_source',{'uri':"''",'sample_rate':'samp_rate','frequency':'rx_frequency','bandwidth':'rx_bandwidth','config_path':'config_path'},16,180)
        add('receiver_sync','dl_synchronize',{'config_path':'config_path'},280,180)
        wire('pluto_iio_source','receiver_sync')
    if mode!='tx':
        chain=[('deframer','dl_deframe'),('viterbi','dl_viterbi'),('inverse_pn','dl_descramble'),('inverse_block_code','dl_5b4b'),('recovered_file','dl_packet_sink')]
        for i,(name,bid) in enumerate(chain):
            p={'config_path':'config_path'}
            if name=='recovered_file':p['filename']='output_file'
            add(name,bid,p,1380-i*280,600 if mode=='simulation' else 420)
            wire(chain[i-1][0] if i else 'receiver_sync',name)
        add('symbol_stream','blocks_vector_to_stream',{'type':'complex','num_items':'frame_symbols','vlen':'1'},1000,840)
        wire('receiver_sync','symbol_stream',1)
        add('constellation','qtgui_const_sink_x',{'name':'Synchronized BPSK','type':'complex','nconnections':'1','grid':'True','gui_hint':'1,0,1,1'},1280,840)
        wire('symbol_stream','constellation')
        if mode=='simulation':
            add('metrics','dl_metrics',{'filename':'input_file','config_path':'config_path'},1600,840)
            wire('receiver_sync','metrics',0,0);wire('receiver_sync','metrics',2,1)
            add('ber_display','qtgui_number_sink',{'name':'Measured BER / PER','type':'float','nconnections':'3',
                'min':'0','max':'1','label1':'BER before FEC','label2':'BER after FEC','label3':'PER through latest detected frame','gui_hint':'2,0,1,2'},1880,840)
            for i in range(3):wire('metrics','ber_display',i,i)
            add('ber_history','qtgui_time_sink_x',{'type':'float','name':'BER history by acquired frame','srate':'1','nconnections':'2','size':'2','ymin':'0','ymax':'0.3','gui_hint':'3,0,1,2'},1880,1040)
            wire('metrics','ber_history',0,0);wire('metrics','ber_history',1,1)
            add('rx_time','qtgui_time_sink_x',{'name':'RX IQ (4 sps)','type':'complex','srate':'samp_rate','nconnections':'1','gui_hint':'1,1,1,1'},2000,180)
            wire('channel','rx_time')
        else:
            add('discard_positions','blocks_null_sink',{'type':'float'},1400,180)
            wire('receiver_sync','discard_positions',2)
    add('spectrum','qtgui_freq_sink_x',{'name':'TX baseband' if mode=='tx' else 'RX baseband','type':'complex','srate':'samp_rate','nconnections':'1','gui_hint':'0,0,1,2' if mode!='simulation' else '4,0,1,2'},2000,420)
    wire('bpsk_rrc' if mode=='tx' else ('channel' if mode=='simulation' else 'pluto_iio_source'),'spectrum')
    if mode=='simulation':
        add('text_monitor','dl_text_monitor',{'filename':'input_file','gui_hint':'1,0,1,2'},16,1000)
        positions={'demo_throttle':(1740,180),'channel':(1740,360),'receiver_sync':(1740,560),
                   'deframer':(1420,560),'viterbi':(1140,560),'inverse_pn':(860,560),
                   'inverse_block_code':(580,560),'recovered_file':(300,560),
                   'text_monitor':(16,780),'symbol_stream':(1000,780),'constellation':(1280,780),
                   'metrics':(1660,780),'ber_display':(2000,780),'ber_history':(2000,1000),
                   'rx_time':(2120,360),'spectrum':(2120,560)}
        for b in d['blocks']:
            if b['name'] in positions:b['states']['coordinate']=list(positions[b['name']])
            if b['name'] in ['deframer','viterbi','inverse_pn','inverse_block_code','recovered_file']:
                b['states']['rotation']=180
            if b['name']=='noise_voltage':b['parameters']['label']='Noise voltage (not Eb/N0): 0.10 low / 0.65 high'
            if b['name']=='constellation':
                b['parameters'].update({'size':'512','xmin':'-3','xmax':'3','ymin':'-3','ymax':'3',
                    'name':'Synchronized BPSK (detected frames)','gui_hint':'2,0,1,1'})
            if b['name']=='rx_time':b['parameters']['gui_hint']='2,1,1,1'
            if b['name']=='ber_display':b['parameters']['gui_hint']='3,0,1,2'
            if b['name']=='ber_history':
                b['parameters'].update({'gui_hint':'4,0,1,2','size':'32','label1':'BER before FEC','label2':'BER after FEC'})
            if b['name']=='spectrum':b['parameters']['gui_hint']='5,0,1,2'
        # Short Note values remain readable even when GRC truncates parameters;
        # the full explanations are ordinary, untruncated block comments.
        notes=[('tx_note','1. TX →','ПЕРЕДАТЧИК: файл + CRC → 4B/5B → PN → FEC → BPSK/RRC',16,108),
               ('channel_note','2. CHANNEL','КАНАЛ: AWGN + CFO; ползунок шума 0.10 → 0.65 → 0.10.\n'
                'Throttle задаёт только темп показа: 24 тыс. сэмплов/с; PHY: 2 Мсэмпла/с. SDR не используется.',16,320),
               ('rx_note','3. RX ←','ПРИЁМНИК: синхронизация → Витерби → PN → 5B/4B → CRC → файл',16,464),
               ('view_note','4. OBSERVE','НАБЛЮДЕНИЕ: текст — последний полный файл с CRC; созвездие — обнаруженные кадры.',16,696),
               ('ber_note','5. BER','FEC ON/OFF при равном Eb/N0: scripts/prepare_demo.sh\n'
                'BER до/после FEC в Qt-окне относится к одному кодированному тракту.',16,1120)]
        for name,label,text,x,y in notes:add(name,'note',{'note':label,'comment':text},x,y)
    ROOT.joinpath('grc',filename).write_text(yaml.safe_dump(d,sort_keys=False,allow_unicode=True))
    print(filename, len(d['blocks']), 'blocks,',len(d['connections']),'connections')

def arq_definitions():
    ack={'domain':'message','id':'ack','optional':False}
    imports='from digital_link import gr_arq as arq'
    definition('arq_sender','Stop-and-wait DATA / BPSK + RRC',None,[ack],[port('complex')],
        [{'id':'filename','label':'Input file','dtype':'file_open','default':'examples/message.txt'},
         {'id':'timeout','label':'ACK timeout (seconds)','dtype':'real','default':'2.0'},
         {'id':'max_attempts','label':'Maximum attempts (including first)','dtype':'int','default':'5'},
         {'id':'pad_samples','label':'IIO flush zeros','dtype':'int','default':'0'},
         {'id':'drop_first_seq','label':'Drop first DATA attempt (-1=off)','dtype':'int','default':'-1'}],
        'arq.Transmitter(filename=${filename},config_path=${config_path},timeout=${timeout},'
        'max_attempts=${max_attempts},pad_samples=${pad_samples},drop_first_seq=${drop_first_seq})',imports)
    definition('arq_ack_tx','ACK / BPSK + RRC',None,[ack],[port('complex')],
        [{'id':'pad_samples','label':'IIO flush zeros','dtype':'int','default':'0'},
         {'id':'drop_first_seq','label':'Drop first ACK (-1=off)','dtype':'int','default':'-1'}],
        'arq.AckTransmitter(config_path=${config_path},pad_samples=${pad_samples},'
        'drop_first_seq=${drop_first_seq})',imports)
    definition('arq_receiver','ARQ / CRC32 / file / ACK',None,[port(vlen=RAW)],[ack],
        [{'id':'filename','label':'Recovered file','dtype':'file_save','default':'results/arq_received.bin'},
         {'id':'ack_only','label':'Receive acknowledgements only','dtype':'bool','default':'False'}],
        'arq.PacketReceiver(filename=${filename},config_path=${config_path},'
        'acknowledgements_only=${ack_only})',imports)
    definition('arq_pluto_sink','Pluto+ DATA/ACK TX / RF OFF by default',None,[port('complex')],[],
        [{'id':'uri','label':'IIO URI','dtype':'string','default':"''"},
         {'id':'frequency','label':'TX frequency','dtype':'int','default':'915000000'},
         {'id':'sample_rate','label':'Sample rate','dtype':'int','default':str(C.sample_rate)}],
        'pluto.make_sink(uri=${uri},frequency=${frequency},sample_rate=${sample_rate})',
        'from digital_link import pluto')
    definition('arq_pluto_source','Pluto+ ARQ RX / check TX authorization',None,[],[port('complex')],
        [{'id':'uri','label':'IIO URI','dtype':'string','default':"''"},
         {'id':'frequency','label':'RX frequency','dtype':'int','default':'915000000'},
         {'id':'bandwidth','label':'RX bandwidth','dtype':'int','default':'1000000'},
         {'id':'sample_rate','label':'Sample rate','dtype':'int','default':str(C.sample_rate)}],
        'pluto.make_arq_source(uri=${uri},frequency=${frequency},bandwidth=${bandwidth},'
        'sample_rate=${sample_rate})','from digital_link import pluto')
    monitor={'id':'dl_arq_monitor','label':'ARQ status / recovered file',
        'category':'[Digital Link Pluto+]','flags':['python'],
        'parameters':[{'id':'sender','label':'Sender block name','dtype':'string','default':"''"},
                      {'id':'receiver','label':'Receiver block name','dtype':'string','default':"''"},
                      {'id':'gui_hint','label':'GUI Hint','dtype':'gui_hint','hide':'part'}],
        'templates':{'imports':'from digital_link.demo_view import ArqMonitor',
                     'make':'ArqMonitor(sender=lambda: getattr(self, ${sender}, None),'
                            'receiver=lambda: getattr(self, ${receiver}, None),parent=self)\n'
                            '${gui_hint() % ("self." + str(id))}'},'file_format':1}
    LIB.joinpath('dl_arq_monitor.block.yml').write_text(yaml.safe_dump(monitor,sort_keys=False))
    for mode in ['simulation','tx','rx']:
        arq_graph(mode)


def arq_graph(mode):
    ident,filename={'simulation':('arq_simulation','04_arq_simulation.grc'),
                    'tx':('arq_pluto_tx','05_arq_pluto_tx.grc'),
                    'rx':('arq_pluto_rx','06_arq_pluto_rx.grc')}[mode]
    d={'options':{'parameters':{'id':ident,'title':'Stop-and-wait ARQ / '+mode,
        'output_language':'python','generate_options':'qt_gui','run':'True','run_options':'run',
        'catch_exceptions':'True','description':'DATA and ACK over BPSK; timeout retransmission',
        'author':'Course project'},'states':{'coordinate':[8,8]}},
        'blocks':[],'connections':[],'metadata':{'file_format':1,'grc_version':'3.10.12.0'}}

    def add(name,bid,params=None,x=0,y=0):
        d['blocks'].append({'name':name,'id':bid,'parameters':{k:str(v) for k,v in (params or {}).items()},
                            'states':{'coordinate':[x,y],'rotation':0,'state':'enabled'}})

    def wire(a,b,ap=0,bp=0):
        d['connections'].append([a,str(ap),b,str(bp)])

    def decode(source,prefix,sink,ack_only,y):
        add(prefix+'_sync','dl_synchronize',{'config_path':'config_path'},300,y)
        wire(source,prefix+'_sync')
        chain=[(prefix+'_deframe','dl_deframe'),(prefix+'_viterbi','dl_viterbi'),
               (prefix+'_pn','dl_descramble'),(prefix+'_4b','dl_5b4b'),(sink,'dl_arq_receiver')]
        previous=prefix+'_sync'
        for i,(name,bid) in enumerate(chain):
            params={'config_path':'config_path'}
            if name==sink:params.update({'filename':'output_file','ack_only':str(ack_only)})
            add(name,bid,params,580+i*250,y)
            wire(previous,name);previous=name
        for i,(dtype,vlen) in enumerate([('complex',FRAME),('float',1)],1):
            name=prefix+'_discard_'+str(i)
            add(name,'blocks_null_sink',{'type':dtype,'vlen':vlen},300,y+120+i*70)
            wire(prefix+'_sync',name,i)

    add('project_paths','import',{'imports':'from digital_link.paths import project_path'},16,8)
    for i,(name,value,kind) in enumerate([
        ('input_file',"project_path('examples/message.txt')",'str'),
        ('output_file',"project_path('results/arq_received.bin')",'str'),
        ('config_path',"project_path('config/default.json')",'str'),
        ('ack_timeout','5.0' if mode=='simulation' else '2.0','eng_float'),
        ('max_attempts','5','int')]):
        add(name,'parameter',{'value':value,'type':kind},240+i*250,8)
    if mode=='simulation':
        for i,(name,value) in enumerate([('noise_voltage','0.10'),('ack_noise_voltage','0.10'),
                                       ('drop_data_seq','1'),('drop_ack_seq','0')]):
            add(name,'parameter',{'value':value,'type':'int' if name.startswith('drop') else 'eng_float'},240+i*250,105)
    else:
        for i,(name,value,kind) in enumerate([('data_frequency','915000000','int'),
                ('ack_frequency','916000000','int'),('rx_bandwidth','1000000','int'),('uri',"''",'str')]):
            add(name,'parameter',{'value':value,'type':kind},240+i*250,105)
    if mode!='rx':
        add('arq_sender','dl_arq_sender',{'config_path':'config_path','filename':'input_file',
            'timeout':'ack_timeout','max_attempts':'max_attempts',
            'pad_samples':C.iio_buffer_size if mode=='tx' else 0,
            'drop_first_seq':'drop_data_seq' if mode=='simulation' else '-1'},16,240)
    if mode!='tx':
        add('ack_transmitter','dl_arq_ack_tx',{'config_path':'config_path',
            'pad_samples':C.iio_buffer_size if mode=='rx' else 0,
            'drop_first_seq':'drop_ack_seq' if mode=='simulation' else '-1'},16,800)
    if mode=='simulation':
        for source,prefix,noise,y in [('arq_sender','data','noise_voltage',400),
                                     ('ack_transmitter','ack','ack_noise_voltage',980)]:
            add(prefix+'_throttle','blocks_throttle2',{'type':'complex','samples_per_second':'24000',
                'vlen':'1','limit':'time','maximum':'0.05'},16,y)
            add(prefix+'_channel','channels_channel_model',{'noise_voltage':noise,'freq_offset':'0.0007',
                'epsilon':'1.0','taps':'[1+0j]','seed':C.seed+(prefix=='ack'),'block_tags':'False'},16,y+150)
            wire(source,prefix+'_throttle');wire(prefix+'_throttle',prefix+'_channel')
        decode('data_channel','data','recovered_file',False,400)
        decode('ack_channel','ack','ack_receiver',True,980)
    else:
        source='arq_sender' if mode=='tx' else 'ack_transmitter'
        add('rf_scale','blocks_multiply_const_vxx',{'type':'complex','const':'0.5'},300,240)
        add('pluto_iio_sink','dl_arq_pluto_sink',{'config_path':'config_path','uri':'uri',
            'sample_rate':C.sample_rate,'frequency':'data_frequency' if mode=='tx' else 'ack_frequency'},580,240)
        # Both RF factories check authorization before opening devices.
        wire(source,'rf_scale');wire('rf_scale','pluto_iio_sink')
        add('pluto_iio_source','dl_arq_pluto_source',{'config_path':'config_path','uri':'uri',
            'sample_rate':C.sample_rate,'frequency':'ack_frequency' if mode=='tx' else 'data_frequency',
            'bandwidth':'rx_bandwidth'},16,500)
        decode('pluto_iio_source','ack' if mode=='tx' else 'data',
               'ack_receiver' if mode=='tx' else 'recovered_file',mode=='tx',620)
    if mode!='rx':wire('ack_receiver','arq_sender','ack','ack')
    if mode!='tx':wire('recovered_file','ack_transmitter','ack','ack')
    add('arq_monitor','dl_arq_monitor',{'sender':"'arq_sender'" if mode!='rx' else "''",
        'receiver':"'recovered_file'" if mode!='tx' else "''",'gui_hint':'0,0,1,1'},16,1200)
    add('protocol_note','note',{'note':'ARQ / DATA → ACK → next DATA',
        'comment':'Один пакет в полёте; CRC → ACK; тайм-аут → повтор; лимит попыток → ошибка.\n'
        'DATA и ACK используют одинаковые 4B/5B → PN → FEC → BPSK/RRC.\n'
        'Симуляция: первая передача DATA seq=1 и ACK seq=0 потеряны специально.\n'
        'Pluto: оба узла передают; DATA 915 MHz, ACK 916 MHz; RF TX OFF без разрешения.'},16,1350)
    ROOT.joinpath('grc',filename).write_text(yaml.safe_dump(d,sort_keys=False,allow_unicode=True))
    print(filename,len(d['blocks']),'blocks,',len(d['connections']),'connections')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arq-only',action='store_true',help='Generate only the ARQ blocks and graphs')
    if parser.parse_args().arq_only:arq_definitions()
    else:main()
