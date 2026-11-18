"""Export the actual editable flowgraph using Companion's own GTK renderer.
Does not generate, execute or open any RF flowgraph.
"""
import argparse
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
gi.require_version('PangoCairo','1.0')
from gi.repository import Gtk
from gnuradio import gr
from gnuradio.grc.gui.Platform import Platform
from gnuradio.grc.gui.Application import Application
from gnuradio.grc.gui.Utils import make_screenshot


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',default='results/demo/01_flowgraph.png')
    args=ap.parse_args()
    platform=Platform(version=gr.version(),version_parts=(gr.major_version(),gr.api_version(),gr.minor_version()),
                      prefs=gr.prefs(),install_prefix=gr.prefix())
    platform.build_library()
    app=Application(['grc/01_link_simulation.grc'],platform)
    app.register(None)
    app.activate()
    while Gtk.events_pending():Gtk.main_iteration_do(False)
    graph=app.main_window.current_page.flow_graph
    graph.update()
    if not graph.is_valid():raise RuntimeError('Companion reports an invalid flowgraph')
    Path(args.out).parent.mkdir(parents=True,exist_ok=True)
    make_screenshot(graph,args.out)
    app.main_window.destroy()
    app.quit()
    print('Companion renderer:',args.out)


if __name__=='__main__':main()
