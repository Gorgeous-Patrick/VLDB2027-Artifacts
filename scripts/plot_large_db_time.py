"""Plot three-process client protocol timings from the large-database delivery."""
from pathlib import Path

import matplotlib
matplotlib.use('Agg')

ROOT = Path(__file__).resolve().parents[1]
DBRIDGE = 'dbridge_manual_reproduction'
DBRIDGE_STYLE = ('DBridge (manual reproduction)', '#ac861c')
ARMS = {
    'sequelize_original': ('Sequelize', '#8a929a'),
    'reformulator': ('Reformulator', '#862538'),
    'jac-off': ('VW Off', '#48677e'),
    'jac-base-wait': ('VW Block', '#c26b36'),
    'jac-adaptive-wait': ('VW Adaptive', '#518879'),
    'jac-adaptive-one-wait': ('VW Assume One', '#8872a8'),
}
APPS = {
    'daytrader': 'DT', 'jdrive': 'JD', 'erpnext_cost_rollup': 'ERP',
    'openmrs_concept_set': 'MRS', 'keycloak_attribute_inheritance': 'KC',
    'openfga_check': 'FGA', 'atlas_lineage': 'ATL',
    'jdrive_rw': 'JD-RW', 'openfga_rw': 'FGA-RW',
    'typo3_menu': 'T3', 'contao_navigation': 'CT',
}
