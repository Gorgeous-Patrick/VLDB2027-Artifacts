from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
ARMS = {
    'sequelize_original': ('Sequelize', '#8a929a'),
    'reformulator': ('Reformulator', '#862538'),
    'jac-off': ('Off', '#48677e'),
    'jac-base-wait': ('Base', '#c26b36'),
    'jac-adaptive-wait': ('Adaptive', '#518879'),
    'jac-adaptive-one-wait': ('Assume One Execution per Call', '#8872a8'),
}
APPS = {
    'daytrader': 'DT', 'jdrive': 'JD', 'erpnext_cost_rollup': 'ERP',
    'openmrs_concept_set': 'MRS', 'keycloak_attribute_inheritance': 'KC',
    'openfga_check': 'FGA', 'atlas_lineage': 'ATL',
    'jdrive_rw': 'JD-RW', 'openfga_rw': 'FGA-RW',
    'typo3_menu': 'T3', 'contao_navigation': 'CT',
}
METRIC = 'all_protocol_union_ms'
