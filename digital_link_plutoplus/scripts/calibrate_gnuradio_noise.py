"""Measure Channel Model noise_voltage normalization; no RF."""
import json
from pathlib import Path
import numpy as np
from gnuradio import gr, blocks, channels
from digital_link.config import Config

c=Config.load('config/default.json')
tb=gr.top_block()
source=blocks.vector_source_c(np.zeros(100000),False)
channel=channels.channel_model(noise_voltage=1,frequency_offset=0,epsilon=1,taps=[1],noise_seed=c.seed)
sink=blocks.vector_sink_c()
tb.connect(source,channel,sink)
tb.run()
x=np.asarray(sink.data())
report={'noise_voltage':1,'seed':c.seed,'gnuradio':gr.version(),'samples':len(x),
        'std_real':float(x.real.std()),'std_imag':float(x.imag.std()),
        'mean_power':float(np.mean(abs(x)**2))}
Path('results/gnuradio_noise_calibration.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
