"""Safe current-origin adapter for one frozen empirical reception-yard product.

No acquisition, optimizer, pickle loading, selector, grader or scheduler. The
original Series kernel is unchanged. An admitted source view and a genuinely
opened owner account are external prerequisites, not created by this program.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import time

from . import empirical_benchmark as original
from . import weekly_producer as export

VERSION = 'B-EMPIRICAL-REC-YD-CURRENT-ADAPTER-v1'
CANDIDATE = 'B-SIM01-42da71d8bb5df4f101'
PACKAGE = 'B-REV3-ONE-CONSOLIDATED-UNCOVERED-PACKAGE-v2'
SOURCE_FAMILY = 'NFLVERSE_BASIC_WEEKLY_STATS_AND_GAMES'
KERNEL_SHA256 = '53ea90595bdc83a11289ef4daeec795b0bb320ce23b8c8ee8dddcdb6ca88d085'
ROLES = {'RB', 'WR', 'TE'}
MAX_INPUT_BYTES = 32 * 1024 * 1024


def canonical(value):
    return export.canonical(value)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def epoch(value):
    return export.stamp(value)


def kernel_identity():
    if sha(Path(original.__file__).read_bytes()) != KERNEL_SHA256:
        raise ValueError('FROZEN_EMPIRICAL_KERNEL_CHANGED')


def prepare_design(history, queries, *, season, cutoff_UTC, guard=None):
    """Select qualified earlier observations; never inspect excluded labels.

    This consumes a typed source-owner view, not raw unvalidated observations.
    Typed qualification declarations still require the owner's actual source
    and admission receipt checks outside this pure arithmetic function.
    """
    if season != 2026 or history.get('schema') != 'B_QUALIFIED_EMPIRICAL_HISTORY_v1':
        raise ValueError('UNSUPPORTED_SEASON_OR_HISTORY_SCHEMA')
    if not history.get('source_contract_id'):
        raise ValueError('SOURCE_CONTRACT_REQUIRED')
    if not history.get('identity_namespace') or any(
            q.get('identity_namespace') != history['identity_namespace'] for q in queries):
        raise ValueError('QUALIFIED_SOURCE_QUERY_IDENTITY_NAMESPACE_REQUIRED')
    cutoff = epoch(cutoff_UTC)
    target_games = {q['game_id'] for q in queries}
    counts = collections.Counter()
    seen = set()
    design = []
    for number, row in enumerate(history['observations']):
        if guard and number % 256 == 0:
            guard()
        identity = (row['game_id'], row['player_id'])
        if identity in seen:
            raise ValueError('DUPLICATE_OR_CONFLICTING_HISTORY_IDENTITY')
        seen.add(identity)
        # Filtering identities/period/clocks precedes all target-value access.
        if row['game_id'] in target_games:
            counts['excluded_target_game'] += 1
            continue
        if type(row['season']) is not int or not max(2022, season - 1) <= row['season'] <= season:
            counts['excluded_history_window'] += 1
            continue
        kickoff = epoch(row['kickoff_UTC'])
        if kickoff >= cutoff:
            counts['excluded_future_game'] += 1
            continue
        available = max(kickoff + 7 * 86400,
                        epoch(row['source_available_UTC']),
                        epoch(row['source_observed_UTC']))
        if available >= cutoff:
            counts['excluded_not_available_strictly_before_cutoff'] += 1
            continue
        if (row.get('identity_state') != 'STABLE_EVENT_TIME_IDENTITY'
                or row.get('position_state') != 'EVENT_TIME_POSITION'
                or row.get('participation_state') != 'QUALIFIED_PLAYED'
                or row.get('position') not in ROLES):
            counts['excluded_unqualified_identity_role_or_participation'] += 1
            continue
        value = row.get('value')
        if value is None:
            counts['unknown_not_zero_filled'] += 1
            continue
        if not finite(value):
            raise ValueError('INVALID_KNOWN_RECEIVING_YARDS')
        design.append(dict(season=row['season'], game_id=row['game_id'],
                           player_id=row['player_id'], position=row['position'],
                           available=available, value=value))
    design.sort(key=lambda r: (r['available'], r['game_id'], r['player_id']))
    counts['eligible_known_observations'] = len(design)
    return design, dict(counts)


def predict(history, queries, roster_entry, *, cutoff_UTC, guard=None):
    """Return safe empirical state and values; not an issued forecast packet."""
    kernel_identity()
    if (roster_entry['candidate_id'] != CANDIDATE
            or roster_entry['category'] != 'rec_yd'
            or roster_entry['product'] != 'LOWER_MEDIAN_POINT'
            or roster_entry['history_policy_id'] != 'H-RECENT'):
        raise ValueError('NOT_THE_FROZEN_PRODUCT')
    ids = set()
    for q in queries:
        if q['case_id'] in ids:
            raise ValueError('DUPLICATE_QUERY_IDENTITY')
        ids.add(q['case_id'])
        if any(k in q for k in ('actual', 'outcome', 'target_game_workload')):
            raise ValueError('TARGET_OUTCOME_IN_QUERY')
        if (q['candidate_id'] != CANDIDATE or q['category'] != 'rec_yd'
                or q['product'] != 'LOWER_MEDIAN_POINT'
                or q['position'] not in ROLES or q['season'] != 2026):
            raise ValueError('QUERY_PRODUCT_OR_ROLE_CHANGED')
        if epoch(q['kickoff_UTC']) <= epoch(cutoff_UTC):
            raise ValueError('QUERY_NOT_FUTURE')
    design, coverage = prepare_design(history, queries, season=2026, cutoff_UTC=cutoff_UTC, guard=guard)
    grouped = collections.defaultdict(list)
    for row in design:
        item = (row['available'], (row['game_id'], row['player_id']), row['value'])
        grouped[(row['position'], row['player_id'])].append(item)
        grouped[(row['position'], None)].append(item)
    index = {key: original.Series(values) for key, values in grouped.items()}
    results = []
    for number, q in enumerate(queries):
        if guard and number % 256 == 0:
            guard()
        if q.get('blocked_reason'):
            results.append(dict(case_id=q['case_id'], value=None, own_n=0, used_n=0,
                                fallback=None, latest_consumed_available_epoch=None,
                                status='UNAVAILABLE', reason=q['blocked_reason']))
            continue
        own = index.get((q['position'], q['player_id']))
        own_values = own.at(epoch(cutoff_UTC)) if own else (0, None, None, None)
        values, fallback = own_values, 'none'
        if not own_values[0]:
            pooled = index.get((q['position'], None))
            values = pooled.at(epoch(cutoff_UTC)) if pooled else (0, None, None, None)
            fallback = 'position_empirical' if values[0] else 'constant_zero'
        results.append(dict(case_id=q['case_id'], value=values[2] if values[0] else 0.0,
                            own_n=own_values[0], used_n=values[0], fallback=fallback,
                            latest_consumed_available_epoch=values[3]))
    state = dict(schema=VERSION, candidate_id=CANDIDATE,
                 procedure_id=roster_entry['procedure_id'], history_policy_id='H-RECENT',
                 parent_procedure_id=roster_entry['procedure_id'],
                 exact_execution_recipe_id=roster_entry['procedure_id']+'::'+VERSION,
                 source_interface_version=VERSION,
                 product='LOWER_MEDIAN_POINT', kernel_SHA256=KERNEL_SHA256,
                 adapter_SHA256=sha(Path(__file__).read_bytes()),
                 cutoff_UTC=cutoff_UTC, fit_floor=2025, fit_ceiling=2026,
                 source_contract_id=history['source_contract_id'],
                 identity_namespace=history['identity_namespace'], consumed_design=design,
                 coverage=coverage, optimizer_fit_attempts=0,
                 model_kind='SAFE_EMPIRICAL_SERIES_STATE_NOT_A_ROLLING_LEARNED_FIT')
    canonical(state)
    canonical(results)
    return state, results


def authorization_gate(account, freeze, roster, hashes, *, now_UTC):
    """Bind a supplied declaration; this does not authenticate user approval."""
    if (account.get('schema') != 'B_WEEKLY_PRODUCER_AUTHORIZATION_v1'
            or account.get('state') != 'OPEN'
            or account.get('role') != 'B_producer'
            or account.get('controlling_B_package_id') != PACKAGE
            or not account.get('authority_receipt_reference')
            or not account.get('account_id')
            or account.get('cycle_id') != freeze['cycle_id']
            or account.get('account_id') != freeze['execution_account']):
        raise ValueError('ACTUAL_OPEN_OWNER_ACCOUNT_REQUIRED')
    if (account.get('query_SHA256') != hashes['query']
            or account.get('source_SHA256') != hashes['source']
            or account.get('adapter_SHA256') != hashes['adapter']
            or account.get('kernel_SHA256') != KERNEL_SHA256
            or account.get('roster_SHA256') != sha(canonical(roster))
            or CANDIDATE not in account.get('allowed_candidate_ids', [])):
        raise ValueError('AUTHORIZATION_INPUT_BINDINGS_CHANGED')
    if (account.get('source_family') != SOURCE_FAMILY
            or not account.get('source_contract_id') or not account.get('identity_namespace')):
        raise ValueError('ACTUAL_FROZEN_SOURCE_CONTRACT_BINDING_REQUIRED')
    if epoch(now_UTC) >= epoch(freeze['issue_deadline_UTC']):
        raise ValueError('ISSUANCE_WINDOW_CLOSED')
    if (epoch(now_UTC) < epoch(freeze['common_cutoff_UTC'])
            or not epoch(account['window_opens_UTC']) <= epoch(now_UTC) < epoch(account['window_closes_UTC'])
            or epoch(account['window_closes_UTC']) > epoch(freeze['issue_deadline_UTC'])):
        raise ValueError('ACTUAL_REGISTERED_EXECUTION_WINDOW_NOT_OPEN')
    for key, reserve, maximum in [('CPU_seconds_remaining', 20, 75),
                                  ('controlled_wall_seconds_remaining', 120, 510)]:
        if not finite(account.get(key)) or not reserve < account[key] <= maximum:
            raise ValueError('ACCOUNT_REMAINDER_OR_RESERVE')
    if account.get('threads') != 1:
        raise ValueError('EXACT_SINGLE_THREAD_CONTROLLER_REQUIRED')
    limits = account.get('resource_limits', {})
    ceilings = {'RSS_bytes': 2 * 1024**3, 'maximum_input_body_bytes': MAX_INPUT_BYTES,
                'retained_private_bytes': 64 * 1024**2, 'peak_private_bytes': 256 * 1024**2}
    if any(type(limits.get(k)) is not int or not 0 < limits[k] <= cap for k, cap in ceilings.items()):
        raise ValueError('ACTUAL_MEMORY_STORAGE_INPUT_LIMITS_REQUIRED')
    if limits['retained_private_bytes'] > limits['peak_private_bytes']:
        raise ValueError('RETAINED_STORAGE_IS_PART_OF_PEAK')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('history', 'source-admission', 'freeze', 'roster', 'account'):
        ap.add_argument('--' + name, required=True, type=Path)
        ap.add_argument('--' + name + '-sha256', required=True)
    ap.add_argument('--private-output', required=True, type=Path)
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[1]
    destination = args.private_output.resolve()
    if repo == destination or repo in destination.parents:
        raise ValueError('APPROVED_PRIVATE_OUTPUT_ROUTE_REQUIRED')
    cpu, wall = time.process_time(), time.monotonic()
    data, hashes = {}, {}
    names = ('account', 'freeze', 'roster', 'source_admission', 'history')
    input_bytes = sum(Path(getattr(args, n)).stat().st_size for n in names)
    if input_bytes > MAX_INPUT_BYTES:
        raise ValueError('TOTAL_INPUT_BYTE_LIMIT')
    for name in names[:-1]:
        path = getattr(args, name)
        body = export.body(path, getattr(args, name + '_sha256'))
        hashes[name] = sha(body)
        data[name] = json.loads(body)
    freeze, roster = data['freeze'], data['roster']
    authorization_gate(data['account'], freeze, roster,
                       {'query': hashes['freeze'], 'source': args.history_sha256,
                        'adapter': sha(Path(__file__).read_bytes())},
                       now_UTC=export.clock())
    limits = data['account']['resource_limits']
    if data['account'].get('private_output_path_SHA256') != sha(str(destination).encode()):
        raise ValueError('ACTUAL_APPROVED_PRIVATE_RECIPIENT_BINDING_REQUIRED')
    if input_bytes > limits['maximum_input_body_bytes'] or input_bytes > limits['peak_private_bytes']:
        raise ValueError('ACTUAL_ACCOUNT_INPUT_OR_PEAK_LIMIT')
    body = export.body(args.history, args.history_sha256)
    hashes['history'] = sha(body)
    history = json.loads(body)
    if (freeze.get('roster_SHA256') != sha(canonical(roster))
            or freeze.get('expected_cases_SHA256') != sha(canonical(freeze['expected_cases']))):
        raise ValueError('ACTUAL_EXPECTED_CASE_FREEZE_CHANGED')
    if (epoch(freeze['expected_recorded_UTC']) >= epoch(freeze['issue_deadline_UTC'])
            or epoch(freeze['expected_recorded_UTC']) > epoch(export.clock())):
        raise ValueError('GENUINE_PREDEADLINE_EXPECTED_FREEZE_REQUIRED')
    admission = data['source_admission']
    adapter_hash = sha(Path(__file__).read_bytes())
    account = data['account']
    source_ids = history.get('source_ids', [])
    required_names = {'stats_player_week_2025.csv', 'stats_player_week_2026.csv', 'games.csv'}
    if (not isinstance(source_ids, list) or {r.get('name') for r in source_ids} != required_names
            or len(source_ids) != len(required_names)
            or any(not re.fullmatch(r'[0-9a-f]{64}', r.get('SHA256', ''))
                   or type(r.get('bytes')) is not int or r['bytes'] <= 0 for r in source_ids)):
        raise ValueError('EXACT_ORIGINAL_NFLVERSE_SOURCE_BINDINGS_REQUIRED')
    if (admission.get('schema') != 'B_EMPIRICAL_CURRENT_SOURCE_ADMISSION_v1'
            or admission.get('state') != 'ADMITTED'
            or admission.get('source_SHA256') != hashes['history']
            or admission.get('query_SHA256') != hashes['freeze']
            or admission.get('source_contract_id') != history['source_contract_id']
            or history.get('source_contract_id') != account['source_contract_id']
            or admission.get('identity_namespace') != history.get('identity_namespace')
            or history.get('identity_namespace') != account['identity_namespace']
            or admission.get('source_family') != SOURCE_FAMILY
            or history.get('source_family') != SOURCE_FAMILY
            or admission.get('source_ids_SHA256') != sha(canonical(source_ids))
            or admission.get('kernel_SHA256') != KERNEL_SHA256
            or admission.get('adapter_SHA256') != adapter_hash
            or admission.get('cutoff_UTC') != freeze['common_cutoff_UTC']
            or not admission.get('source_validator_receipt_reference')
            or not admission.get('rights_and_retention_reference')
            or not admission.get('durable_retention_receipt_reference')):
        raise ValueError('ACTUAL_SOURCE_ADMISSION_REQUIRED')
    entry = next(r for r in roster['nominees'] if r['candidate_id'] == CANDIDATE)
    queries = [q for q in freeze['expected_cases'] if q['candidate_id'] == CANDIDATE]
    if not queries:
        raise ValueError('NO_REGISTERED_QUERIES_FOR_THIS_ADAPTER')
    for q in queries:
        if not q.get('expiry_UTC') or epoch(q['expiry_UTC']) > epoch(q['kickoff_UTC']):
            raise ValueError('ORIGINAL_PRODUCER_EXPIRY_REQUIRED')
    # Exclusive attempt directory prevents rerunning an unchanged receipt/path.
    destination.mkdir(parents=True, exist_ok=False)
    export.immutable(destination / 'ATTEMPT.json',
                     dict(schema=VERSION, started_UTC=export.clock(), input_hashes=hashes,
                          authority_scope='Typed receipt/hash binding only; actual approval verified externally'))
    account = data['account']
    def guard():
        if (time.process_time() - cpu > account['CPU_seconds_remaining'] - 20
                or time.monotonic() - wall > account['controlled_wall_seconds_remaining'] - 120
                or resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 > limits['RSS_bytes']):
            raise RuntimeError('STOP_WITH_COMPLETION_RESERVE_NO_FORECAST_ISSUED')
    def save(name, value):
        guard()
        size = len(canonical(value)) + 1
        retained = sum(f.stat().st_size for f in destination.iterdir() if f.is_file()) + size
        if retained > limits['retained_private_bytes'] or retained + input_bytes > limits['peak_private_bytes']:
            raise RuntimeError('RETAINED_PRIVATE_BYTE_LIMIT')
        return export.immutable(destination / name, value)
    state, values = predict(history, queries, entry, cutoff_UTC=freeze['common_cutoff_UTC'], guard=guard)
    if state['adapter_SHA256'] != adapter_hash:
        raise ValueError('ADAPTER_CHANGED_DURING_EXECUTION')
    model = save('EMPIRICAL_STATE.json', state)
    generated = export.clock()
    lookup = {r['case_id']: r for r in values}
    rows = []
    identity_keys = ('case_id', 'game_id', 'player_id', 'position', 'season', 'week',
                     'candidate_id', 'category', 'product', 'kickoff_UTC')
    for q in freeze['expected_cases']:
        row = {k: q[k] for k in identity_keys}
        if q['candidate_id'] != CANDIDATE:
            rows.append(dict(row, status='UNAVAILABLE', value=None,
                             reason='NOT_IMPLEMENTED_BY_THIS_SINGLE_PRODUCT_ADAPTER'))
            continue
        result = lookup[q['case_id']]
        if result.get('status') == 'UNAVAILABLE':
            rows.append(dict(row, status='UNAVAILABLE', value=None, reason=result['reason']))
            continue
        row.update(result, procedure_id=entry['procedure_id'], history_policy_id='H-RECENT',
                   parent_procedure_id=entry['procedure_id'], procedure_version=VERSION,
                   exact_execution_recipe_id=entry['procedure_id']+'::'+VERSION,
                   source_interface_version=VERSION,
                   conditioning_id=entry['conditioning_id'], native_horizon_id=entry['native_horizon_id'],
                   model_SHA256=model['SHA256'], query_SHA256=hashes['freeze'],
                   source_SHA256=hashes['history'], code_SHA256=KERNEL_SHA256,
                   adapter_SHA256=adapter_hash,
                   information_cutoff_UTC=freeze['common_cutoff_UTC'], generated_UTC=generated,
                   expiry_UTC=q['expiry_UTC'], input_availability=history.get('availability_tier', 'UNVERIFIED'),
                   attribution='NATIVE' if result['fallback'] == 'none' else 'FALLBACK')
        if result['fallback'] != 'none':
            row['fallback_procedure_id'] = entry['procedure_id'] + '::' + result['fallback']
        rows.append(row)
    receipt = save('TYPED_OUTPUTS.json', rows)
    save('SELF_CHECK.json',
                     dict(schema=VERSION, state='SELF_CHECK_ONLY_NOT_INDEPENDENT',
                          model=model, outputs=receipt, NFL_optimizer_fits=0,
                          elapsed_CPU_seconds=time.process_time() - cpu,
                          controlled_wall_seconds=time.monotonic() - wall,
                          issued=False, server_persistence='NOT_PROVED',
                          next_stage='Existing weekly_producer assemble plus actual server proof and C review'))
    print(json.dumps(dict(state='TYPED_VALUES_RETAINED_NOT_ISSUED', outputs=receipt,
                          fits=0, independent_review=False)))


if __name__ == '__main__':
    main()
