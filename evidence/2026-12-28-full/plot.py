"""Use the paper's plotters with this round's inputs and a new output directory."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / 'scripts'))
import plot_protocol_comparison as protocol
import plot_large_db_sensitivity as sensitivity

if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 plot.py NEW_OUTPUT_DIRECTORY')
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)
    protocol.DATA = ROOT / 'dbridge'
    protocol.PARENT = ROOT / 'results'
    for exchanges in (False, True):
        protocol.draw(out, exchanges=exchanges)
    sensitivity.plt.rcParams.update({'font.size': 7, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
                                     'axes.linewidth': .55, 'xtick.major.size': 2.5, 'ytick.major.size': 2.5})
    sensitivity.draw(protocol.read_csv(protocol.DATA / 'supplemental-6.csv'),
                     out / 'sensitivity-combined')
