"""Offline P/D/U set and exact-copy accounting; incomplete capture stays null."""
import json
from collections import defaultdict
from statistics import mean


def key(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def ratio(n, d):
    return n / d if d else None


def analyze(ledger):
    workflows = defaultdict(list)
    for event in ledger['events']:
        workflows[(event['process_id'], event['workflow_id'], event['phase'])].append(event)
    bad_ledger = bool(ledger.get('dropped') or ledger.get('hook_conflicts'))
    rows = []
    for (process, workflow, phase), events in workflows.items():
        closed = sum(e['kind'] == 'begin' for e in events) == 1 and sum(
            e['kind'] == 'end' and e['complete'] for e in events) == 1
        for unit in ('relationship', 'payload'):
            unknown = [e['reason'] for e in events if e['kind'] == 'unknown'
                       and e['unit'] in (unit, 'all')]
            fetched, demanded, used = set(), set(), set()
            copies, consumed, demand_events, served_events = {}, set(), 0, 0
            broken = []
            for e in events:
                if e.get('unit') != unit:
                    continue
                if e['kind'] == 'fetched':
                    identity = key(e['identity'])
                    if e['copy_id'] in copies:
                        broken.append('duplicate_copy_id')
                    copies[e['copy_id']] = identity
                    fetched.add(identity)
                elif e['kind'] == 'demand':
                    identity = key(e['identity'])
                    demanded.add(identity)
                    demand_events += 1
                    if e.get('copy_id') is not None:
                        if copies.get(e['copy_id']) != identity:
                            broken.append('consumption_without_matching_prior_fetched_copy')
                        else:
                            used.add(identity)
                            consumed.add(e['copy_id'])
                            served_events += 1
            counts = dict(P=len(fetched), D=len(demanded), intersection=len(fetched & demanded),
                          U=len(used), P_minus_U=len(fetched-used), P_minus_D=len(fetched-demanded),
                          D_minus_P=len(demanded-fetched), covered_but_not_used=len((fetched & demanded)-used),
                          fetched_copies=len(copies), used_copies=len(consumed),
                          unused_copies=len(copies)-len(consumed),
                          demand_events=demand_events, served_demand_events=served_events)
            unit_errors = [e for e in ledger.get('errors', [])
                           if not isinstance(e, dict) or e.get('unit', 'all') in (unit, 'all')]
            complete = closed and not bad_ledger and not unit_errors and not unknown and not broken
            rows.append(dict(process_id=process, workflow_id=workflow, phase=phase, unit=unit,
                complete=complete, unknown_reasons=unknown+broken,
                observed_counts=counts, counts=counts if complete else None,
                empty_services=sum(e['kind']=='empty_service' and e.get('unit')==unit for e in events),
                metrics=metrics(counts) if complete else None))
    return summary_from_rows(rows)


def summary_from_rows(rows):
    processes = []
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row['process_id'], row['phase'], row['unit'])].append(row)
    for (process, phase, unit), values in grouped.items():
        complete = all(v['complete'] for v in values)
        counts = {k: sum(v['observed_counts'][k] for v in values) for k in values[0]['observed_counts']}
        processes.append(dict(process_id=process, phase=phase, unit=unit,
            workflows=len(values), complete=complete,
            counts=counts if complete else None, observed_counts=counts,
            metrics=metrics(counts) if complete else None))
    macro = []
    for phase, unit in sorted({(p['phase'], p['unit']) for p in processes}):
        values = [p for p in processes if (p['phase'], p['unit']) == (phase, unit)]
        # No silent complete-case mean: any incomplete process blocks the stratum.
        complete = all(v['complete'] for v in values)
        pooled = {k:sum(v['observed_counts'][k] for v in values) for k in values[0]['observed_counts']}
        summaries = {}
        if complete:
            for name in values[0]['metrics']:
                points = [v['metrics'][name] for v in values]
                valid = [v for v in points if v is not None]
                summaries[name] = dict(process_values=points, defined_processes=len(valid),
                    mean=mean(valid) if valid else None,
                    minimum=min(valid) if valid else None, maximum=max(valid) if valid else None)
        macro.append(dict(phase=phase, unit=unit, complete=complete, processes=len(values),
            equal_process_metrics=summaries if complete else None,
            pooled_metrics=metrics(pooled) if complete else None,
            pooled_counts=pooled if complete else None))
    return dict(schema='visitweave-utilization-summary-v1', workflows=rows,
                processes=processes, macro=macro)


def metrics(c):
    return dict(prefetch_accuracy=ratio(c['intersection'], c['P']),
                prefetch_coverage=ratio(c['intersection'], c['D']),
                effective_utilization=ratio(c['U'], c['D']),
                overfetch=c['P_minus_U'], overfetch_fraction=ratio(c['P_minus_U'], c['P']),
                prefetched_unit_consumption_fraction=ratio(c['U'], c['P']),
                served_demand_event_fraction=ratio(c['served_demand_events'], c['demand_events']))


def merge_ledgers(ledgers):
    """Merge bounded workflow chunks before process/macro aggregation."""
    result = dict(schema='visitweave-utilization-v1', events=[], dropped=0,
                  errors=[], hook_conflicts=[])
    seen = set()
    for ledger in ledgers:
        keys = {(e['process_id'], e['workflow_id'], e['phase']) for e in ledger['events']}
        if seen & keys:
            raise ValueError('Workflow spans chunks or duplicate chunk')
        seen.update(keys)
        result['events'].extend(ledger['events'])
        result['dropped'] += ledger.get('dropped', 0)
        result['errors'].extend(ledger.get('errors', []))
        result['hook_conflicts'].extend(ledger.get('hook_conflicts', []))
    return result


def business_workflows(summary, segment_to_business):
    """Aggregate all actual request segments of each unchanged full workflow."""
    groups=defaultdict(list)
    for row in summary['workflows']:
        business=segment_to_business[row['workflow_id']]
        groups[(row['process_id'],business,row['phase'],row['unit'])].append(row)
    result=[]
    for (process,workflow,phase,unit),rows in groups.items():
        complete=all(r['complete'] for r in rows)
        counts={k:sum(r['observed_counts'][k] for r in rows) for k in rows[0]['observed_counts']}
        result.append(dict(process_id=process,workflow_id=workflow,phase=phase,unit=unit,
            request_segments=len(rows),complete=complete,observed_counts=counts,
            counts=counts if complete else None,metrics=metrics(counts) if complete else None,
            unknown_reasons=[reason for r in rows for reason in r['unknown_reasons']]))
    return result
