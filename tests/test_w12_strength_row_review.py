import unittest
from tools.review_w12_strength_rows_v1 import ok,settle,decision,tally,metrics

class W12IndependentRowReviewTests(unittest.TestCase):
    def row(self,**updates):
        r=dict(game_id='G',player_id='P',category='rec',line_from='dk',line=3.5,prediction=4.,outcome=0.,participation='played')
        r.update(updates);return r
    def test_opposite_decisions_remain_same_opportunity(self):
        a=self.row();b=self.row(prediction=3.)
        self.assertEqual(ok(a),ok(b));self.assertEqual(decision(a),'over');self.assertEqual(decision(b),'under')
        self.assertEqual(settle(decision(a),a),'miss');self.assertEqual(settle(decision(b),b),'hit')
    def test_explicit_zero_differs_missing_and_dnp(self):
        self.assertEqual(settle('under',self.row()),'hit')
        self.assertEqual(settle('under',self.row(outcome=None)),'unresolved')
        self.assertEqual(settle('under',self.row(participation='dnp')),'dnp')
    def test_push_abstention_remain_distinct(self):
        self.assertEqual(settle('under',self.row(outcome=3.5)),'push')
        self.assertEqual(settle(None,self.row()),'abstain')
        self.assertEqual(tally(['hit','miss','push','unresolved','dnp'])['decided'],2)
    def test_no_internal_reference_offer(self):
        self.assertIsNone(decision(self.row(line_from='ours')))
    def test_unknown_does_not_enter_numeric_denominator(self):
        self.assertEqual(metrics([self.row(),self.row(outcome=None)])['decided'],1)
        self.assertEqual(metrics([self.row()])['MAE'],4.)

if __name__=='__main__':unittest.main()
