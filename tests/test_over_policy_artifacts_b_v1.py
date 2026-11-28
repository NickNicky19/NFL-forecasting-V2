"""Synthetic logic checks; no NFL evidence or new selection policy."""
import copy,importlib.util,pathlib,unittest
P=pathlib.Path(__file__).resolve().parents[1]/'tools/verify_over_policy_artifacts_b_v1.py'
spec=importlib.util.spec_from_file_location('b_over_artifacts',P);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def fixture():
    rows=[]
    examples=[('s1',3,2.5,'WIN','OVER','WIN'),('s2',0,.5,'LOSS','UNDER','WIN'),('s3',None,1.5,'MISSING_ACTUAL','OVER','MISSING_ACTUAL')]
    for cid,y,line,status,side,baseline_status in examples:
        a=dict(case_id=cid,canonical_case_key='synthetic:'+cid,category='rec',season=2026,week=4,game_id='synthetic-game',player_id=cid,venue='SYNTHETIC',line=line,position='WR',outcome_version='synthetic-v1',actual=y,method='CANDIDATE',available=True,selected_side='OVER',status=status,game_origin_key='synthetic-batch')
        rows+=[a,dict(a,method='W0',selected_side=side,status=baseline_status),dict(a,method='W1',selected_side='ABSTAIN'if cid!='s2'else None,available=cid!='s2',status='ABSTAIN'if cid!='s2'else'UNAVAILABLE_FORECAST')]
    return dict(raw_grades=rows,own_selection_policies=[])
class AccountingTests(unittest.TestCase):
    def test_identical_overs_have_zero_difference_and_baseline_abstain_kept(self):
        r=m.row_audit(fixture());self.assertEqual(r['identical_over_method_pairs_checked'],2)
        cc=r['full_board'][0]['baseline_comparisons'];w0=next(x for x in cc if x['control']=='W0');w1=next(x for x in cc if x['control']=='W1')
        self.assertEqual(w0['identical_over_win_difference'],0);self.assertEqual(w0['direction_on_candidate_pool']['candidate_wins'],1);self.assertEqual(w0['direction_on_candidate_pool']['baseline_wins'],2)
        self.assertEqual(sum(w1['baseline_all_states'].values()),3);self.assertEqual(w1['baseline_all_states']['ABSTAIN:ABSTAIN'],2)
        self.assertTrue(r['state'].startswith('PARTIAL'))
    def test_settlement_discordance_fails(self):
        v=fixture();v['raw_grades'][1]['status']='VOID'
        with self.assertRaisesRegex(ValueError,'IDENTICAL_OVER_BETS_SETTLEMENT_DISCORDANCE'):m.row_audit(v)
    def test_incorrect_numeric_grade_fails(self):
        v=fixture();v['raw_grades'][0]['status']='LOSS'
        with self.assertRaisesRegex(ValueError,'INDEPENDENT_STATISTICAL_CROSSING_GRADE'):m.row_audit(v)
    def test_saved_own_lists_and_capacity(self):
        v=fixture()
        for method,ids in [('CANDIDATE',['s1','s2','s3']),('W0',['s1','s2','s3']),('W1',[])]:
            rr=[r for r in v['raw_grades']if r['method']==method and r['case_id']in ids]
            v['own_selection_policies'].append(dict(method=method,category='rec',fraction=.5,case_ids=ids,own_selected_summary=m.summary(rr)))
        r=m.row_audit(v);self.assertTrue(r['state'].startswith('PASS_SCOPED'));self.assertEqual(len(r['matched_capacity_own_lists']),2)
    def test_no_raw_packet_is_not_a_pass(self):
        with self.assertRaisesRegex(ValueError,'ACTUAL_RAW_GRADE_WITNESS_REQUIRED'):m.row_audit(dict(raw_grades=[]))
    def test_same_canonical_key_cannot_hide_changed_identity(self):
        v=fixture();v['raw_grades'][1]['case_id']='alias';v['raw_grades'][1]['player_id']='different'
        with self.assertRaisesRegex(ValueError,'CANONICAL_IDENTITY_ALIAS_CONFLICT'):m.row_audit(v)
    def test_saved_list_cannot_contain_abstention(self):
        v=fixture();rr=[r for r in v['raw_grades']if r['method']=='W1'and r['case_id']=='s1'];v['own_selection_policies']=[dict(method='W1',category='rec',fraction=.5,case_ids=['s1'],own_selected_summary=m.summary(rr))]
        with self.assertRaisesRegex(ValueError,'SAVED_LIST_CONTAINS_UNAVAILABLE_OR_ABSTAIN'):m.row_audit(v)
    def test_baseline_only_lists_cannot_pass(self):
        v=fixture();rr=[r for r in v['raw_grades']if r['method']=='W0'];v['own_selection_policies']=[dict(method='W0',category='rec',fraction=.5,case_ids=['s1','s2','s3'],own_selected_summary=m.summary(rr))]
        r=m.row_audit(v);self.assertTrue(r['state'].startswith('PARTIAL'));self.assertEqual(r['available_candidates_missing_own_lists'],[dict(method='CANDIDATE',category='rec')])
    def test_missing_baseline_own_list_cannot_pass(self):
        v=fixture();rr=[r for r in v['raw_grades']if r['method']=='CANDIDATE'];v['own_selection_policies']=[dict(method='CANDIDATE',category='rec',fraction=.5,case_ids=['s1','s2','s3'],own_selected_summary=m.summary(rr))]
        r=m.row_audit(v);self.assertTrue(r['state'].startswith('PARTIAL'));self.assertEqual(sum(x.get('state')=='BASELINE_OWN_LIST_MISSING'for x in r['matched_capacity_own_lists']),2)
if __name__=='__main__':unittest.main()
