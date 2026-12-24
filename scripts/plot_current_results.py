import argparse,csv,hashlib,importlib.util,json,math,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def plot_count_error(output):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FormatStrFormatter

    from plot_read_grouping import ABBREVIATIONS

    workloads = {'openmrs_concept_set', 'keycloak_attribute_inheritance', 'openfga_check',
                 'typo3_menu', 'contao_navigation'}
    with (ROOT / 'results/current-count-prediction-summary.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != len(workloads) or {r['app'] for r in rows} != workloads:
        raise ValueError('Expected one prediction summary per workload')
    series = [('count_mse', 'Adaptive', '#275a82'),
              ('constant1_mse', 'Assume One Execution per Call', '#9ba7af')]
    values = [float(r[key]) for r in rows for key, _, _ in series]
    if not all(math.isfinite(v) and v > 0 for v in values):
        raise ValueError('A logarithmic MSE axis requires positive, finite scores')
    low = 10 ** math.floor(math.log10(min(values)))
    high = 10 ** math.ceil(math.log10(max(values)))
    with plt.rc_context({'font.size': 7, 'pdf.fonttype': 42, 'svg.fonttype': 'none'}):
        fig, ax = plt.subplots(figsize=(3.35, 1.65), layout='constrained')
        for offset, (key, label, color) in zip((-.18, .18), series):
            ax.bar([i + offset for i in range(len(rows))], [float(r[key]) - low for r in rows],
                   width=.34, bottom=low, color=color, label=label)
        ax.set_yscale('log')
        ax.set_ylim(low, high)
        ax.yaxis.set_major_formatter(FormatStrFormatter('%g'))
        ax.set_ylabel('Count MSE (log scale)')
        ax.set_xticks(range(len(rows)), [ABBREVIATIONS[r['app']] for r in rows])
        ax.tick_params(axis='x', length=0)
        ax.set_axisbelow(True)
        ax.grid(axis='y', linewidth=.5, color='#d9dfe2')
        ax.spines[['top', 'right']].set_visible(False)
        ax.legend(loc='lower left', bbox_to_anchor=(0, 1), ncol=2, frameon=False,
                  fontsize=7, columnspacing=1, borderaxespad=0)
        for ext in ('pdf', 'svg', 'png'):
            fig.savefig(output / f'recursive-call-prediction.{ext}', dpi=200)
        plt.close(fig)


