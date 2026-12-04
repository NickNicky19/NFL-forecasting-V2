"""Read-only assertions for a delivered, normalized strength-result witness.

This does not create forecasts, choose an origin, reconstruct a Website
selector, authenticate source outcomes, or replace the canonical grader.
Schema adapters must bind exact delivered fields before these helpers run.
Missing evidence is reported, never converted into a successful audit.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
import math

from nfl_v2.multiplier_strength_review import finite_number, validate_control_views


# Arm and predicted side are deliberately absent. Outcome version is compared
# separately, so differing grades cannot silently become different opportunities.
OPPORTUNITY_FIELDS = (
    'season', 'week', 'game_id', 'player_id', 'category', 'origin_id', 'book',
    'market', 'period', 'line', 'offer_snapshot_id',
)
NUMERICAL_FIELDS = ('season', 'week', 'game_id', 'player_id', 'category')
SIDES = ('OVER', 'UNDER')
TERMINAL_GRADES = ('WIN', 'LOSS', 'PUSH', 'UNKNOWN', 'STATISTICAL_DNP', 'BOOK_VOID')


def opportunity_key(row):
    values = []
    for field in OPPORTUNITY_FIELDS:
        value = row.get(field)
        if value is None or value == '':
            raise ValueError('MISSING_OPPORTUNITY_FIELD:' + field)
        if field == 'line' and not finite_number(value):
            raise ValueError('INVALID_EXACT_LINE')
        values.append(value)
    return tuple(values)


def bet_key(row):
    if row.get('selected_side') not in SIDES:
        raise ValueError('BET_REQUIRES_EXPLICIT_SIDE')
    return opportunity_key(row) + (row['selected_side'],)


def count_grades(rows):
    """Preserve nondecided states; no zero filling or DNP inference."""
    counts = Counter(r['status'] for r in rows)
    if not set(counts) <= set(TERMINAL_GRADES):
        raise ValueError('UNKNOWN_GRADE_STATE')
    n = counts['WIN'] + counts['LOSS']
    return dict(selected=len(rows), wins=counts['WIN'], losses=counts['LOSS'],
                decided=n, rate=counts['WIN'] / n if n else None,
                pushes=counts['PUSH'], unknown=counts['UNKNOWN'],
                statistical_DNP=counts['STATISTICAL_DNP'], book_void=counts['BOOK_VOID'])


def validate_known_crossing(row):
    """Arithmetic only on an explicitly known outcome, not source validation."""
    if any(not isinstance(row.get(k), str) or not row[k].strip()
           for k in ('outcome_version', 'target_contract', 'conditioning')):
        raise ValueError('EXPLICIT_OUTCOME_TARGET_CONDITIONING_CONTRACT_REQUIRED')
    side = row.get('selected_side')
    if side not in SIDES:
        raise ValueError('NO_SIDE_TO_GRADE')
    state = row.get('outcome_state')
    status = row.get('status')
    if state == 'KNOWN':
        if not finite_number(row.get('actual')):
            raise ValueError('KNOWN_OUTCOME_REQUIRES_FINITE_VALUE')
        actual, line = Decimal(str(row['actual'])), Decimal(str(row['line']))
        expected = ('PUSH' if actual == line else
                    'WIN' if (actual > line) == (side == 'OVER') else 'LOSS')
    elif state in ('UNKNOWN', 'STATISTICAL_DNP', 'BOOK_VOID'):
        if state == 'UNKNOWN' and row.get('actual') is not None:
            raise ValueError('UNKNOWN_OUTCOME_CANNOT_HAVE_VALUE')
        expected = state
    else:
        raise ValueError('EXPLICIT_OUTCOME_STATE_REQUIRED')
    if status != expected:
        raise ValueError('DELIVERED_CROSSING_MISMATCH')
    return expected


def audit_same_bets(rows):
    """Require identical offers/sides/outcome versions to settle identically."""
    groups = defaultdict(list)
    actual_contracts = {}
    crossing_checks = 0
    for row in rows:
        key = opportunity_key(row)
        version = row.get('outcome_version')
        if not version:
            raise ValueError('OUTCOME_VERSION_REQUIRED')
        contract = (row.get('outcome_state'), row.get('actual'),
                    row.get('target_contract'), row.get('conditioning'))
        if (key, version) in actual_contracts and actual_contracts[key, version] != contract:
            raise ValueError('SAME_OPPORTUNITY_OUTCOME_CONFLICT')
        actual_contracts[key, version] = contract
        if row.get('selected_side') in SIDES:
            validate_known_crossing(row)
            crossing_checks += 1
            groups[bet_key(row), version].append(row)
    pairs = 0
    for same in groups.values():
        if len({r['status'] for r in same}) != 1:
            raise ValueError('IDENTICAL_BET_SETTLEMENT_CONFLICT')
        pairs += len(same) * (len(same) - 1) // 2
    return dict(state='PASS_SCOPED_SUPPLIED_BET_ARITHMETIC',
                crossing_checks=crossing_checks, identical_bet_pairs=pairs,
                source_authentication='NOT_ESTABLISHED_BY_THIS_HELPER')


def index_arm_rows(rows):
    groups = defaultdict(dict)
    for row in rows:
        arm = row.get('arm')
        if not arm:
            raise ValueError('EXACT_ARM_REQUIRED')
        key = opportunity_key(row)
        if key in groups[arm]:
            raise ValueError('DUPLICATE_ARM_OPPORTUNITY')
        groups[arm][key] = row
    return dict(groups)


def reference_on_candidate_selected(candidate_rows, reference_rows):
    """Candidate pool is fixed before outcome filtering, including unknowns.

    This reports the reference's own side/abstention/unavailability on that
    pool and preserves candidate-v-reference direction disagreements.
    """
    refs = {}
    for row in reference_rows:
        key = opportunity_key(row)
        if key in refs:
            raise ValueError('DUPLICATE_REFERENCE_OPPORTUNITY')
        refs[key] = row
    selected = [r for r in candidate_rows if r.get('selected_side') in SIDES]
    states, paired, same_bets, disagreements = Counter(), [], [], 0
    for candidate in selected:
        ref = refs.get(opportunity_key(candidate))
        if ref is None:
            states['ROW_MISSING'] += 1
            continue
        for field in ('outcome_version', 'outcome_state', 'actual', 'target_contract', 'conditioning'):
            if candidate.get(field) != ref.get(field):
                raise ValueError('PAIRED_OUTCOME_OR_CONTRACT_MISMATCH:' + field)
        if not ref.get('available', False):
            state = 'UNAVAILABLE'
        elif ref.get('selected_side') not in SIDES:
            state = 'ABSTAIN'
        else:
            state = ref['selected_side']
        states[state] += 1
        if state in SIDES:
            validate_known_crossing(candidate)
            validate_known_crossing(ref)
            if state == candidate['selected_side']:
                if ref['status'] != candidate['status']:
                    raise ValueError('SAME_BET_DIFFERENT_SETTLEMENT')
                same_bets.append(candidate)
            else:
                disagreements += 1
            if candidate['status'] in ('WIN', 'LOSS') and ref['status'] in ('WIN', 'LOSS'):
                paired.append((candidate, ref))
    if sum(states.values()) != len(selected):
        raise ValueError('CANDIDATE_SELECTED_STATE_CONSERVATION')
    a = sum(x['status'] == 'WIN' for x, y in paired)
    b = sum(y['status'] == 'WIN' for x, y in paired)
    return dict(candidate_selected=count_grades(selected),
                reference_states=dict(states), paired_decided=len(paired),
                candidate_paired_wins=a, reference_paired_wins=b,
                paired_win_difference=a-b, direction_disagreements=disagreements,
                identical_bets=count_grades(same_bets),
                identical_bet_win_difference=0 if same_bets else None,
                scope='Same-offer direction contrasts differ from identical-bet settlement and own-list quality.')


def numerical_summary(rows):
    """One caller-declared primary origin per player/game/category/arm.

    Repeated bookmaker views deduplicate only when forecasts and outcome
    bindings agree. No origin is selected by this helper.
    """
    unique, origins = {}, {}
    for row in rows:
        if row.get('primary_origin') is not True:
            raise ValueError('FROZEN_PRIMARY_ORIGIN_ADMISSION_REQUIRED')
        key = (row['arm'],) + tuple(row[k] for k in NUMERICAL_FIELDS)
        origin = row.get('origin_id')
        if not origin:
            raise ValueError('NUMERICAL_ORIGIN_REQUIRED')
        if key in origins and origins[key] != origin:
            raise ValueError('MULTIPLE_PRIMARY_ORIGINS_FOR_ONE_FORECAST')
        origins[key] = origin
        state = (row.get('forecast'), row.get('actual'), row.get('outcome_state'),
                 row.get('outcome_version'), row.get('base_source'),
                 row.get('target_contract'), row.get('conditioning'), row.get('available'))
        if key in unique and unique[key][0] != state:
            raise ValueError('DUPLICATE_NUMERICAL_FORECAST_CONFLICT')
        unique[key] = (state, row)
    groups = defaultdict(list)
    for state, row in unique.values():
        groups[row['arm'], row['category']].append(row)
    result = []
    for (arm, category), rr in sorted(groups.items()):
        errors = []
        weeks = defaultdict(list)
        unavailable = unknown = 0
        strata = Counter()
        outcome_states = Counter()
        for r in rr:
            strata[r.get('base_source', 'UNCLASSIFIED')] += 1
            outcome_states[r.get('outcome_state', 'NOT_SUPPLIED')] += 1
            if not r.get('available', False) or not finite_number(r.get('forecast')):
                unavailable += 1
            elif r.get('outcome_state') != 'KNOWN':
                unknown += 1
            elif not finite_number(r.get('actual')):
                raise ValueError('KNOWN_OUTCOME_REQUIRES_FINITE_VALUE')
            else:
                error = r['forecast'] - r['actual']
                errors.append(error)
                weeks[r['season'], r['week']].append(error)
        def metrics(ee):
            n=len(ee)
            return dict(n=n, MAE=sum(abs(x) for x in ee)/n if n else None,
                        MSE=sum(x*x for x in ee)/n if n else None,
                        RMSE=math.sqrt(sum(x*x for x in ee)/n) if n else None,
                        bias=sum(ee)/n if n else None)
        weekly=[dict(season=s, week=w, **metrics(ee)) for (s,w),ee in sorted(weeks.items())]
        result.append(dict(arm=arm, category=category, unique_forecasts=len(rr),
                           unavailable=unavailable, unknown_or_nonplayed=unknown,
                           outcome_states=dict(outcome_states),
                           base_strata=dict(strata), pooled_unique=metrics(errors),
                           equal_week_MAE=sum(x['MAE'] for x in weekly)/len(weekly) if weekly else None,
                           weekly=weekly))
    return result


def audit_first_six(ordered_under_list, declared_first_six, *, board_complete):
    """Validate a supplied frozen ordered prefix; never rank or replace legs."""
    if board_complete is not True:
        return dict(state='UNAVAILABLE', reason='FULL_FROZEN_BOARD_NOT_ESTABLISHED')
    if any(r.get('selected_side') != 'UNDER' for r in ordered_under_list):
        raise ValueError('UNDER_LIST_REQUIRES_UNDER_SIDES')
    keys = [bet_key(r) for r in ordered_under_list]
    if len(keys) != len(set(keys)):
        raise ValueError('DUPLICATE_LEG_IN_ORDERED_LIST')
    expected = keys[:6] if len(keys) >= 6 else []
    actual = [bet_key(r) for r in declared_first_six]
    if actual != expected:
        raise ValueError('FIRST_SIX_NOT_EXACT_FROZEN_PREFIX')
    if len(keys) < 6:
        return dict(state='NO_TICKET', eligible_under_picks=len(keys))
    for saved, declared in zip(ordered_under_list[:6], declared_first_six):
        if any(saved.get(k) != declared.get(k) for k in
               ('status', 'actual', 'outcome_state', 'outcome_version')):
            raise ValueError('FIRST_SIX_GRADE_OR_OUTCOME_VERSION_CHANGED')
    summary=count_grades(declared_first_six)
    if summary['losses']:
        state='NOT_ALL_HIT'
    elif summary['unknown']:
        state='UNKNOWN'
    elif summary['pushes'] or summary['statistical_DNP'] or summary['book_void']:
        state='NONSTANDARD_SETTLEMENT_REQUIRES_BOOK_CONTRACT'
    else:
        state='ALL_HIT' if summary['wins'] == 6 else 'NOT_ALL_HIT'
    return dict(state=state, legs=summary, weekly_ticket_count=1,
                source_scope='Supplied ordered list only; ranking-rule reproduction and full-week sequential replay separate.')


def audit_saved_membership(board_rows, selected_rows, *, board_complete):
    """Validate supplied own-list membership without pretending to re-rank."""
    board = {(r['arm'], opportunity_key(r)): r for r in board_rows}
    if len(board) != len(board_rows):
        raise ValueError('DUPLICATE_ARM_BOARD_OPPORTUNITY')
    seen=set()
    for row in selected_rows:
        key=(row['arm'], opportunity_key(row))
        if key in seen:
            raise ValueError('DUPLICATE_SELECTED_OPPORTUNITY')
        seen.add(key)
        if key not in board:
            raise ValueError('SELECTED_CASE_NOT_IN_FROZEN_BOARD')
        ref=board[key]
        if not ref.get('available', False) or row.get('selected_side') not in SIDES:
            raise ValueError('UNAVAILABLE_OR_ABSTAIN_CANNOT_BE_SELECTED')
        for field in ('outcome_version','outcome_state','actual','target_contract','conditioning'):
            if row.get(field) != ref.get(field):
                raise ValueError('SELECTED_BOARD_CONTRACT_MISMATCH:' + field)
        validate_known_crossing(row)
    return dict(state='PASS_SUPPLIED_MEMBERSHIP_ONLY' if board_complete is True else
                'PARTIAL_SUPPLIED_MEMBERSHIP_FULL_BOARD_UNVERIFIED',
                selected=count_grades(selected_rows),
                own_over=count_grades([r for r in selected_rows if r['selected_side']=='OVER']),
                own_under=count_grades([r for r in selected_rows if r['selected_side']=='UNDER']),
                ordering_and_policy='NOT_REPRODUCED_BY_MEMBERSHIP_CHECK')


def matched_capacity_saved_lists(candidate, reference):
    """Equal capacity within each saved origin, preserving each list's order."""
    a,b=[],[]
    batches=sorted({(r['season'],r['week'],r['origin_id']) for r in candidate+reference})
    for batch in batches:
        aa=[r for r in candidate if (r['season'],r['week'],r['origin_id'])==batch]
        bb=[r for r in reference if (r['season'],r['week'],r['origin_id'])==batch]
        k=min(len(aa),len(bb))
        a.extend(aa[:k]);b.extend(bb[:k])
    return dict(candidate=count_grades(a),reference=count_grades(b),
                capacity_equal=len(a)==len(b),
                scope='Each saved own list at common per-origin capacity; neither identical-bet nor ranking reproduction.')


def audit_saved_control_arithmetic(records):
    """Reuse the existing exact strength checker; no base reconstruction."""
    return [validate_control_views(record) for record in records]
