"""Render the two scaling controls and the RTT sweep from evaluated process means."""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator

from plot_large_db_time import ARMS, DBRIDGE, DBRIDGE_STYLE

APPS = {'jdrive': 'JDrive', 'openmrs_concept_set': 'OpenMRS', 'openfga_check': 'OpenFGA'}
POINTS = {
    'database_total': (5250000000, 6500000000, 9500000000),
    'request_scale': {'jdrive': (256, 1024, 4096), 'openmrs_concept_set': (63, 255, 1023),
                      'openfga_check': (63, 255, 1023)},
    'rtt': (0, 1, 3),
}
PANELS = [
    ('database_total', '(a) Database size (GB)'),
    ('request_scale', '(b) Selected component size'),
    ('rtt', '(c) Added RTT (ms)'),
]
STYLES = [('jac-off', 'o', '-'), ('jac-adaptive-wait', '^', '-'), ('jac-adaptive-one-wait', 'D', '--'), ('sequelize_original', 's', ':'), ('reformulator', 'v', '-.'), (DBRIDGE, 'x', '--')]


def draw(rows, output):
    fig, axes = plt.subplots(3, 3, figsize=(3.33, 2.95))
    fig.subplots_adjust(left=.115, right=.96, bottom=.103, top=.802, wspace=.48, hspace=.82)
    for i, (dimension, xlabel) in enumerate(PANELS):
        for j, (app, title) in enumerate(APPS.items()):
            ax = axes[i, j]
            for arm, marker, style in STYLES:
                selected = [r for r in rows if (r['app'], r['arm'], r['dimension'])
                            == (app, arm, dimension)]
                selected.sort(key=lambda r: int(r['point']))
                expected = POINTS[dimension][app] if dimension == 'request_scale' else POINTS[dimension]
                if tuple(int(r['point']) for r in selected) != expected:
                    raise ValueError(f'Incomplete sweep for {app}, {dimension}, {arm}')
                # In these two panels Sequelize supplies both baseline series.
                if all(r['source'] == 'alias_unchanged_sequelize' for r in selected):
                    continue
                x = [int(r['actual_bytes']) / 1e9 if dimension == 'database_total'
                     else int(r['point']) for r in selected]
                y, low, high = [], [], []
                for r in selected:
                    avg, lo, hi = (float(r[key]) for key in ('protocol_union_ms', 'min_ms', 'max_ms'))
                    if int(r['processes']) != 3 or not 0 <= lo <= avg <= hi:
                        raise ValueError(f'Invalid process range for {app}, {dimension}, {arm}')
                    y.append(avg)
                    low.append(avg - lo)
                    high.append(hi - avg)
                label, color = DBRIDGE_STYLE if arm == DBRIDGE else ARMS[arm]
                ax.errorbar(x, y, yerr=[low, high], marker=marker, ms=2.4, linestyle=style,
                            markerfacecolor='none' if arm in ('jac-adaptive-one-wait', 'reformulator') else color,
                            capsize=1.1, color=color, label=label, lw=.8)
            if i == 0:
                ax.set_title(title, fontsize=8, pad=3)
            if j == 1:
                ax.set_xlabel(xlabel, labelpad=1)
            if dimension == 'request_scale':
                ax.set_xscale('log', base=2)
            ax.set_xticks(x, [f'{v:.2f}'.rstrip('0').rstrip('.') if dimension == 'database_total' else f'{v:g}' for v in x])
            ax.minorticks_off()
            ax.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
            ax.yaxis.set_major_formatter(FuncFormatter(
                lambda value, _: f'{value / 1000:g}k' if value >= 1000 else f'{value:g}'))
            ax.set_ylim(bottom=0)
            ax.spines[['right', 'top']].set_visible(False)
            ax.grid(axis='y', color='#d6dce0', lw=.4)
            ax.set_axisbelow(True)
            ax.tick_params(pad=1, labelsize=6)
    fig.supylabel('Client protocol time (ms)', x=.004, y=.45, fontsize=7)
    handles, labels = axes[0, 1].get_legend_handles_labels()
    short_labels = {DBRIDGE_STYLE[0]: 'DBridge (reproduction)'}
    fig.legend(handles, [short_labels.get(label, label) for label in labels],
               loc='upper center', ncol=3, frameon=False, fontsize=6.5,
               handlelength=1.5, handletextpad=.35, columnspacing=1, labelspacing=.3)
    for ext in ('pdf', 'png', 'svg'):
        fig.savefig(output.with_suffix('.' + ext), dpi=180)
    plt.close(fig)
