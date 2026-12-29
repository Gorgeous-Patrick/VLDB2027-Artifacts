import csv
import subprocess
import sys
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

ROUND = Path(__file__).resolve().parent
ROOT = ROUND.parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import generate_e2e_table as table
import plot_current_results as prediction
import plot_prefetch_utilization as utilization
import plot_read_grouping as grouping
import plot_protocol_comparison as protocol

RESULTS = ROUND / "results"
if len(sys.argv)!=2: sys.exit('Usage: python3 rebuild.py NEW_OUTPUT_DIR')
FIGURES=Path(sys.argv[1]).resolve()
FIGURES.mkdir(parents=True,exist_ok=False)


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    subprocess.run([sys.executable, "-B", str(ROUND / "verify.py")], check=True)
    grouping.plot(ROUND, FIGURES, graph_rows=rows(ROUND / "graph-counts/graph-counts.csv"))
    with TemporaryDirectory() as scratch:
        output = Path(scratch) / "figures"
        subprocess.run([sys.executable, "-B", str(ROUND / "plot.py"), str(output)], check=True)
        for figure in output.iterdir():
            copyfile(figure, FIGURES / figure.name)
    protocol.draw_combined(FIGURES, data=ROUND / "dbridge", parent=RESULTS)
    prediction.plot_count_error(FIGURES, RESULTS / "prediction.csv")
    utilization.draw(utilization.workflow_means(RESULTS / "usage-eval-workflows.csv"), FIGURES)
    cells = {(r["app"], r["mode"]): float(r["e2e_ms"]) for r in rows(RESULTS / "e2e.csv")}
    (FIGURES / "e2e-workflows-table.tex").write_text(table.render_cells(cells))


if __name__ == "__main__":
    main()
