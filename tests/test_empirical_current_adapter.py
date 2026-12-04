"""Synthetic adapter parity and boundary checks; no NFL forecast evidence."""
import copy
import json
from pathlib import Path
import unittest

from nfl_v2 import empirical_benchmark as old
from nfl_v2 import empirical_current_adapter as a

CUT = '2026-12-04T00:45:00Z'


def entry():
    return dict(candidate_id=a.CANDIDATE, category='rec_yd', product='LOWER_MEDIAN_POINT',
                history_policy_id='H-RECENT', procedure_id='empirical-player-history-control-v1:known-target-time-v1')


def query(player='P', position='WR', case='CASE'):
    return dict(case_id=case, candidate_id=a.CANDIDATE, category='rec_yd',
                product='LOWER_MEDIAN_POINT', player_id=player, game_id='TARGET',
                position=position, season=2026, week=13,
                kickoff_UTC='2026-12-04T01:15:00Z', identity_namespace='SYNTHETIC_EVENT_IDS',
                legitimate_teammate_context=['P', 'TEAMMATE'])


def row(value, *, player='P', game='OLD', position='WR', season=2026,
        kickoff='2026-11-01T18:00:00Z', available='2026-11-10T00:00:00Z',
        observed='2026-11-24T00:00:00Z'):
    return dict(value=value, player_id=player, game_id=game, position=position, season=season,
                kickoff_UTC=kickoff, source_available_UTC=available,
                source_observed_UTC=observed, identity_state='STABLE_EVENT_TIME_IDENTITY',
                position_state='EVENT_TIME_POSITION', participation_state='QUALIFIED_PLAYED')


def packet(rows):
    return dict(schema='B_QUALIFIED_EMPIRICAL_HISTORY_v1', source_contract_id='SYNTHETIC_QUALIFIED_VIEW',
                identity_namespace='SYNTHETIC_EVENT_IDS', observations=rows)


class EmpiricalCurrentTests(unittest.TestCase):
    def predict(self, rows, qs=None):
        return a.predict(packet(rows), qs or [query()], entry(), cutoff_UTC=CUT)

    def test_own_lower_median_matches_unchanged_series(self):
        rows = [row(v, game=str(i)) for i, v in enumerate([40, 0, 9, 21])]
        state, values = self.predict(rows)
        direct = old.Series([(r['available'], (r['game_id'], r['player_id']), r['value'])
                             for r in state['consumed_design']]).at(a.epoch(CUT))
        self.assertEqual(values[0]['value'], direct[2])
        self.assertEqual(values[0]['value'], 9)
        self.assertEqual(values[0]['own_n'], 4)
        self.assertEqual(values[0]['fallback'], 'none')

    def test_fallback_is_same_position_not_global_or_other_role(self):
        _, values = self.predict([row(11, player='OTHER'), row(999, player='RB', position='RB')])
        self.assertEqual(values[0]['value'], 11)
        self.assertEqual(values[0]['own_n'], 0)
        self.assertEqual(values[0]['used_n'], 1)
        self.assertEqual(values[0]['fallback'], 'position_empirical')

    def test_no_own_or_position_history_is_literal_zero_with_fallback(self):
        _, values = self.predict([row(999, player='RB', position='RB')])
        self.assertEqual(values[0]['value'], 0)
        self.assertEqual(values[0]['used_n'], 0)
        self.assertEqual(values[0]['fallback'], 'constant_zero')

    def test_recent_window_is_two_seasons_and_not_last_n(self):
        _, values = self.predict([row(4, game='2025', season=2025, kickoff='2025-11-01T18:00:00Z'),
                                  row(8, game='2026'),
                                  row(999, game='2024', season=2024, kickoff='2024-11-01T18:00:00Z')])
        self.assertEqual(values[0]['own_n'], 2)
        self.assertEqual(values[0]['value'], 4)

    def test_zero_and_unknown_are_distinct_and_signed_yards_preserved(self):
        state, values = self.predict([row(None, game='UNKNOWN'), row(0, game='ZERO'), row(-4, game='NEGATIVE')])
        self.assertEqual(values[0]['own_n'], 2)
        self.assertEqual(values[0]['value'], -4)
        self.assertEqual(state['coverage']['unknown_not_zero_filled'], 1)

    def test_exact_seven_day_equality_is_excluded(self):
        _, values = self.predict([row(100, kickoff='2026-11-27T00:45:00Z', observed='2026-11-28T00:00:00Z'),
                                  row(6, game='ELIGIBLE')])
        self.assertEqual(values[0]['own_n'], 1)
        self.assertEqual(values[0]['value'], 6)

    def test_real_source_observation_and_available_clocks_are_both_enforced(self):
        for key in ('source_observed_UTC', 'source_available_UTC'):
            r = row(100);r[key] = CUT
            state, values = self.predict([r])
            self.assertEqual(values[0]['fallback'], 'constant_zero')
            self.assertEqual(state['coverage']['excluded_not_available_strictly_before_cutoff'], 1)

    def test_historical_role_is_not_copied_from_current_query(self):
        state, values = self.predict([row(100, position='TE'), row(3, player='OTHER', game='PEER')])
        self.assertEqual(values[0]['value'], 3)
        self.assertEqual(values[0]['own_n'], 0)
        bad = row(100);bad['position_state'] = 'CURRENT_ROSTER_PROXY'
        self.assertEqual(self.predict([bad])[1][0]['fallback'], 'constant_zero')

    def test_full_context_target_future_value_mutation_cannot_change_design_or_predictions(self):
        rows = [row(3), row(100, game='TARGET'),
                row(999, player='TEAMMATE', game='FUTURE', kickoff='2026-12-05T18:00:00Z')]
        qs = [query(), query('TEAMMATE', case='SECOND')]
        before = self.predict(rows, qs)
        changed = copy.deepcopy(rows)
        changed[1]['value'] = {'prohibited_target_value': 'must never be read'}
        changed[2]['value'] = None
        after = self.predict(changed, copy.deepcopy(qs))
        self.assertEqual(before, after)
        self.assertEqual(before[0]['consumed_design'], after[0]['consumed_design'])

    def test_duplicate_conflict_is_not_silently_deduplicated(self):
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_OR_CONFLICTING_HISTORY_IDENTITY'):
            self.predict([row(0), row(3)])

    def test_namespace_bridge_must_be_actual_and_explicit(self):
        q = query();q['identity_namespace'] = 'OTHER_NAMESPACE'
        with self.assertRaisesRegex(ValueError, 'IDENTITY_NAMESPACE'):
            self.predict([row(3)], [q])

    def test_upstream_unavailable_query_is_not_filled_by_fallback(self):
        q = query();q['blocked_reason'] = 'SYNTHETIC_IR_UNAVAILABLE'
        _, values = self.predict([row(99)], [q])
        self.assertIsNone(values[0]['value'])
        self.assertEqual(values[0]['status'], 'UNAVAILABLE')
        self.assertEqual(values[0]['reason'], q['blocked_reason'])

    def test_query_outcome_and_changed_product_rejected(self):
        q = query();q['actual'] = None
        with self.assertRaisesRegex(ValueError, 'TARGET_OUTCOME_IN_QUERY'):
            self.predict([row(3)], [q])
        r = entry();r['product'] = 'MEAN_POINT'
        with self.assertRaisesRegex(ValueError, 'NOT_THE_FROZEN_PRODUCT'):
            a.predict(packet([row(3)]), [query()], r, cutoff_UTC=CUT)

    def test_safe_json_state_and_inputs_unchanged(self):
        p = packet([row(0)]);before = copy.deepcopy(p)
        state, values = a.predict(p, [query()], entry(), cutoff_UTC=CUT)
        self.assertEqual(p, before)
        self.assertEqual(state['optimizer_fit_attempts'], 0)
        self.assertEqual(json.loads(a.canonical(state))['consumed_design'][0]['value'], 0)
        self.assertEqual(json.loads(a.canonical(values))[0]['value'], 0)

    def test_no_closed_or_unbound_account_is_opened_by_the_adapter(self):
        freeze = dict(cycle_id='SYNTHETIC', execution_account='SYNTHETIC_ACCOUNT',
                      common_cutoff_UTC=CUT, issue_deadline_UTC='2026-12-04T01:00:00Z')
        hashes = dict(query='QUERY', source='SOURCE', adapter=a.sha(Path(a.__file__).read_bytes()))
        with self.assertRaisesRegex(ValueError, 'ACTUAL_OPEN_OWNER_ACCOUNT_REQUIRED'):
            a.authorization_gate({}, freeze, {}, hashes, now_UTC=CUT)
        account = dict(schema='B_WEEKLY_PRODUCER_AUTHORIZATION_v1', state='OPEN',
                       role='B_producer', controlling_B_package_id=a.PACKAGE,
                       authority_receipt_reference='SYNTHETIC_NOT_ACTUAL_APPROVAL',
                       account_id='SYNTHETIC_ACCOUNT', cycle_id='SYNTHETIC',
                       query_SHA256='QUERY', source_SHA256='SOURCE', roster_SHA256=a.sha(a.canonical({})),
                       adapter_SHA256=hashes['adapter'], kernel_SHA256=a.KERNEL_SHA256,
                       source_family=a.SOURCE_FAMILY, source_contract_id='SYNTHETIC_QUALIFIED_VIEW',
                       identity_namespace='SYNTHETIC_EVENT_IDS',
                       allowed_candidate_ids=[a.CANDIDATE], CPU_seconds_remaining=75,
                       controlled_wall_seconds_remaining=510, threads=1,
                       resource_limits=dict(RSS_bytes=2*1024**3, maximum_input_body_bytes=32*1024**2,
                                            retained_private_bytes=64*1024**2, peak_private_bytes=256*1024**2),
                       window_opens_UTC=CUT, window_closes_UTC='2026-12-04T01:00:00Z')
        # This binds a typed synthetic declaration, never claims actual approval.
        a.authorization_gate(account, freeze, {}, hashes, now_UTC=CUT)
        account['CPU_seconds_remaining'] = 20
        with self.assertRaisesRegex(ValueError, 'ACCOUNT_REMAINDER_OR_RESERVE'):
            a.authorization_gate(account, freeze, {}, hashes, now_UTC=CUT)
        account['CPU_seconds_remaining'] = 75
        account['source_family'] = 'WEBSITE_SLEEPER_LITERAL_VALUES'
        with self.assertRaisesRegex(ValueError, 'ACTUAL_FROZEN_SOURCE_CONTRACT_BINDING_REQUIRED'):
            a.authorization_gate(account, freeze, {}, hashes, now_UTC=CUT)


if __name__ == '__main__':
    unittest.main()
