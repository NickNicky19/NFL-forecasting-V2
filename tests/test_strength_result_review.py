"""Boundary tests for result-witness review, not new NFL evidence."""
from copy import deepcopy
import unittest

from nfl_v2.strength_result_review import (
    opportunity_key, audit_same_bets, reference_on_candidate_selected,
    numerical_summary, audit_first_six, audit_saved_membership,
    matched_capacity_saved_lists,
)


def case(player='p', **changes):
    row=dict(season=2026,week=4,game_id='g',player_id=player,category='rec',
             origin_id='frozen-origin',book='book',market='main',period='game',
             line=3.5,offer_snapshot_id='snapshot',arm='1',prediction=4.0,
             forecast=4.0,actual=5.0,outcome_state='KNOWN',outcome_version='v1',
             target_contract='receptions',conditioning='statistical-appearance',
             selected_side='OVER',status='WIN',available=True,
             primary_origin=True,base_source='PROVIDER')
    row.update(changes)
    return row


class StrengthResultTests(unittest.TestCase):
    def test_opportunity_join_preserves_opposite_sides(self):
        a=case();b=case(arm='0',selected_side='UNDER',status='LOSS')
        self.assertEqual(opportunity_key(a),opportunity_key(b))
        v=reference_on_candidate_selected([a],[b])
        self.assertEqual(v['direction_disagreements'],1)
        self.assertEqual(v['paired_decided'],1)
        self.assertEqual(v['paired_win_difference'],1)
        self.assertEqual(v['identical_bets']['selected'],0)

    def test_candidate_pool_keeps_abstention_missing_and_unknown(self):
        rows=[case('p1'),case('p2',actual=None,outcome_state='UNKNOWN',status='UNKNOWN'),case('p3')]
        refs=[case('p1',arm='0',selected_side=None,status='ABSTAIN'),
              case('p2',arm='0',actual=None,outcome_state='UNKNOWN',status='UNKNOWN')]
        v=reference_on_candidate_selected(rows,refs)
        self.assertEqual(v['candidate_selected']['selected'],3)
        self.assertEqual(v['candidate_selected']['unknown'],1)
        self.assertEqual(v['reference_states'],{'ABSTAIN':1,'OVER':1,'ROW_MISSING':1})
        self.assertEqual(v['paired_decided'],0)

    def test_identical_bet_settlement_checks_both_sides(self):
        a=case();b=case(arm='0')
        self.assertEqual(audit_same_bets([a,b])['identical_bet_pairs'],1)
        b['status']='LOSS'
        with self.assertRaisesRegex(ValueError,'CROSSING'):audit_same_bets([a,b])

    def test_shared_outcome_conflict_cannot_become_different_case(self):
        a=case();b=case(arm='0',actual=0,status='LOSS')
        with self.assertRaisesRegex(ValueError,'OUTCOME_CONFLICT'):audit_same_bets([a,b])
        b=case(arm='0',outcome_version='v2')
        with self.assertRaisesRegex(ValueError,'PAIRED_OUTCOME'):reference_on_candidate_selected([a],[b])

    def test_absence_is_not_known_zero_or_dnp(self):
        a=case(actual=None,outcome_state='UNKNOWN',status='UNKNOWN')
        self.assertEqual(audit_same_bets([a])['crossing_checks'],1)
        a['status']='WIN'
        with self.assertRaisesRegex(ValueError,'CROSSING'):audit_same_bets([a])
        a=case(actual=None,outcome_state='KNOWN')
        with self.assertRaisesRegex(ValueError,'FINITE_VALUE'):audit_same_bets([a])

    def test_missing_book_and_origin_are_not_invented(self):
        for field in ('book','origin_id','period','offer_snapshot_id'):
            a=case();a.pop(field)
            with self.assertRaisesRegex(ValueError,'MISSING_OPPORTUNITY'):opportunity_key(a)

    def test_missing_target_or_conditioning_is_not_a_shared_contract(self):
        for field in ('target_contract','conditioning'):
            a=case();a.pop(field)
            with self.assertRaisesRegex(ValueError,'CONTRACT_REQUIRED'):
                audit_same_bets([a])

    def test_numerical_book_duplicates_count_once(self):
        a=case();b=case(book='other')
        v=numerical_summary([a,b])[0]
        self.assertEqual(v['unique_forecasts'],1)
        self.assertEqual(v['pooled_unique']['n'],1)
        self.assertEqual(v['pooled_unique']['MAE'],1)
        self.assertEqual(v['pooled_unique']['bias'],-1)
        b['forecast']=9
        with self.assertRaisesRegex(ValueError,'NUMERICAL_FORECAST_CONFLICT'):numerical_summary([a,b])

    def test_numerical_multiple_origins_require_explicit_panel_choice(self):
        a=case();b=case(origin_id='later-refresh')
        with self.assertRaisesRegex(ValueError,'MULTIPLE_PRIMARY'):numerical_summary([a,b])
        with self.assertRaisesRegex(ValueError,'PRIMARY_ORIGIN'):numerical_summary([case(primary_origin=False)])

    def test_numerical_unknown_push_dnp_states_not_discarded(self):
        rows=[case('p1'),case('p2',actual=None,outcome_state='UNKNOWN'),
              case('p3',actual=None,outcome_state='STATISTICAL_DNP'),
              case('p4',available=False,actual=None,outcome_state='UNKNOWN')]
        v=numerical_summary(rows)[0]
        self.assertEqual(v['unique_forecasts'],4)
        self.assertEqual(v['pooled_unique']['n'],1)
        self.assertEqual(v['unavailable'],1)
        self.assertEqual(v['unknown_or_nonplayed'],2)
        self.assertEqual(v['outcome_states']['STATISTICAL_DNP'],1)

    def test_first_six_is_exact_prefix_before_outcomes(self):
        rows=[case(str(i),selected_side='UNDER',actual=2,status='WIN')for i in range(7)]
        rows[0].update(actual=None,outcome_state='UNKNOWN',status='UNKNOWN')
        v=audit_first_six(rows,rows[:6],board_complete=True)
        self.assertEqual(v['state'],'UNKNOWN')
        self.assertEqual(v['legs']['selected'],6)
        self.assertEqual(v['legs']['unknown'],1)
        with self.assertRaisesRegex(ValueError,'FROZEN_PREFIX'):
            audit_first_six(rows,rows[1:7],board_complete=True)

    def test_missing_board_and_short_complete_board_differ(self):
        rows=[case(str(i),selected_side='UNDER',actual=2,status='WIN')for i in range(5)]
        self.assertEqual(audit_first_six(rows,[],board_complete=False)['state'],'UNAVAILABLE')
        self.assertEqual(audit_first_six(rows,[],board_complete=True)['state'],'NO_TICKET')

    def test_known_ticket_loss_survives_an_unknown_leg(self):
        rows=[case(str(i),selected_side='UNDER',actual=2,status='WIN')for i in range(6)]
        rows[0].update(actual=5,status='LOSS')
        rows[1].update(actual=None,outcome_state='UNKNOWN',status='UNKNOWN')
        v=audit_first_six(rows,rows,board_complete=True)
        self.assertEqual(v['state'],'NOT_ALL_HIT')
        self.assertEqual(v['legs']['losses'],1)
        self.assertEqual(v['legs']['unknown'],1)

    def test_first_six_cannot_change_grade_on_same_membership(self):
        rows=[case(str(i),selected_side='UNDER',actual=2,status='WIN')for i in range(6)]
        altered=deepcopy(rows);altered[0]['status']='LOSS'
        with self.assertRaisesRegex(ValueError,'GRADE_OR_OUTCOME_VERSION'):
            audit_first_six(rows,altered,board_complete=True)

    def test_own_membership_unknown_is_selected_and_partial_board_not_pass(self):
        row=case(actual=None,outcome_state='UNKNOWN',status='UNKNOWN')
        v=audit_saved_membership([row],[row],board_complete=False)
        self.assertTrue(v['state'].startswith('PARTIAL'))
        self.assertEqual(v['selected']['unknown'],1)
        self.assertEqual(v['selected']['selected'],1)

    def test_matched_capacity_retains_each_own_prefix(self):
        candidate=[case('loss',actual=1,status='LOSS'),case('win')]
        ref=[case('other',arm='0')]
        v=matched_capacity_saved_lists(candidate,ref)
        self.assertTrue(v['capacity_equal'])
        self.assertEqual(v['candidate']['selected'],1)
        self.assertEqual(v['candidate']['losses'],1)
        self.assertEqual(v['reference']['wins'],1)


if __name__=='__main__':unittest.main()
