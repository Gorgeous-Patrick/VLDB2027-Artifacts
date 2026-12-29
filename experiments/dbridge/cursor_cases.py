"""Adversarial data for the local SQL checker only. Never stage in the baseline."""
from copy import deepcopy


def boundary_cases(app, fixture, operations):
    data = {n['id']: n['fields'] for n in fixture['nodes']}
    cases = []
    def add(i, name, target=None, **changes):
        request = deepcopy(operations[i])
        request['op_id'] = name
        request['body'].update(changes)
        if target is not None:
            request['target_key'] = target
        cases.append(request)

    if app == 'contao_navigation':
        from datasets.contao_navigation.fixture import reference, validate_fixture
        # Probe includes all candidates, even when no output is permitted.
        # A denied branch is only witnessed by a nullable hidden flag.
        # No nullable flags are used on a traversed page in these cases.
        for page in data.values():
            if page['parent_id']=='root/1':
                page.update(published=False, hidden=False)
            if page['parent_id']=='root/2':
                page.update(published=False, hidden=False)
        data['root/1/0'].update(published=True, hidden=None)
        data['root/2/0'].update(published=None, hidden=False)
        data['root/2/1'].update(published=True, hidden=True)
        data['root/0'].update(restricted=True, groups=['-1'])
        for e in fixture['edges']:
            if e['type']=='NavChild':
                for k in ('hidden','published'):
                    e['fields'][k]=data[e['target']][k]
        validate_fixture(fixture)
        add(0,'nullable_probe')
        add(0,'nested_guest','root/0/0')
        add(1,'nested_member','root/0/0')
        add(0,'leaf','root/0/0/0/0')
    elif app == 'typo3_menu':
        from datasets.typo3_menu.fixture import reference, validate_fixture
        for page in data.values():
            if page['parent_id']=='root/0':
                page['enabled']=False
        data['root/0']['enabled']=True
        validate_fixture(fixture)
        add(1,'all_disabled',always_open=['root/0'])
        add(1,'depth_one',max_level=1)
        add(0,'no_state',expand_all=True)
    else:
        assert app == 'keycloak_attribute_inheritance'
        from datasets.keycloak_attribute_inheritance.oracle import reference, validate_fixture
        # Make attribute key order different from position order.
        data['attribute:0']['position'], data['attribute:2']['position'] = (
            data['attribute:2']['position'], data['attribute:0']['position'])
        validate_fixture(fixture)
        add(0,'ordered_duplicates')
        add(0,'aggregate_duplicates',aggregate=True)
        add(0,'no_attribute',attribute_name='missing')
    answers = {o['op_id']: reference(fixture,o) for o in cases}
    if app=='contao_navigation':
        assert answers['leaf']=={'rows':[]}
        assert answers['nested_guest']!=answers['nested_member']
    if app=='keycloak_attribute_inheritance':
        assert answers['ordered_duplicates']['values']==['fr','en','en']
    return cases,answers
