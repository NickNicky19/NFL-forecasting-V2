"""Synthetic export/history contract checks, not original NFL forecasts."""
import copy, unittest
from nfl_v2 import weekly_producer as w

class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.at='2026-12-03T17:00:00+00:00'
        self.roster=dict(nominees=[dict(candidate_id='EXISTING',category='rec',product='MEAN_POINT',roles=['WR'],procedure_id='original',history_policy_id='original-history',code_SHA256=['code'],conditioning_id='appearance',native_horizon_id='native-left-limit',allowed_fallback_procedure_ids=['registered-prior'])])
        self.cycle=dict(cycle_id='SYNTHETIC',execution_account='synthetic',common_contract_reference='synthetic',common_origin_admission_SHA256='origin-admission',independent_reviewer='C_TO_CHECK',common_cutoff_UTC=self.at,issue_deadline_UTC='2026-12-03T18:00:00+00:00',expected_cases=[dict(case_id='ONE',game_id='synthetic',player_id='synthetic',position='WR',season=2026,week=13,candidate_id='EXISTING',category='rec',product='MEAN_POINT',kickoff_UTC='2026-12-04T01:00:00+00:00')])
        self.freeze=w.freeze_cycle(self.cycle,self.roster,self.at)
        self.row=dict(self.cycle['expected_cases'][0],value=0.0,model_SHA256='model',query_SHA256='query',source_SHA256='source',code_SHA256='code',procedure_id='original',history_policy_id='original-history',conditioning_id='appearance',native_horizon_id='native-left-limit',information_cutoff_UTC=self.at,generated_UTC=self.at,input_availability='AUTHENTICATED_PRE_CUTOFF',attribution='NATIVE')
        self.row['expiry_UTC']='2026-12-03T19:00:00+00:00'
        self.artifacts={x:{}for x in ('model','query','source','code')}
        self.artifacts['origin-admission']=dict(payload=dict(schema='B_COMMON_ORIGIN_ADMISSION_v1',state='ADMITTED',owner='C',cycle_id='SYNTHETIC',common_cutoff_UTC=self.at,issue_deadline_UTC=self.cycle['issue_deadline_UTC'],compatible_native_horizon_ids=['native-left-limit'],compatible_conditioning_ids=['appearance']))
    def bind_offer(self):
        offer=dict(case_id='ONE',game_id='synthetic',player_id='synthetic',category='rec',book='synthetic',period='FULL_GAME',line=2.5,sides=['OVER','UNDER'],observed_UTC=self.at,offer_version='synthetic-v1',offer_body_SHA256='offer')
        self.cycle['expected_cases'][0]['offer_contract']=copy.deepcopy(offer);self.freeze=w.freeze_cycle(self.cycle,self.roster,self.at);self.row['offer']=offer
        self.artifacts['offer']=dict(payload=dict({k:v for k,v in offer.items()if k!='offer_body_SHA256'},schema='B_ADMITTED_EXACT_OFFER_v1',state='ADMITTED'))
    def test_missing_row_is_coverage_not_abstention(self):
        v=w.assemble_cycle(self.freeze,self.roster,[],self.artifacts,self.at)
        self.assertEqual(v['records'][0]['status'],'NO_PACKET_ROW');self.assertEqual(v['expected_cases'],1)
    def test_zero_value_survives_and_self_check_not_server_admission(self):
        v=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
        self.assertEqual(v['records'][0]['value'],0);self.assertEqual(v['records'][0]['status'],'PENDING_SERVER_PROOF_COMMON_ORIGIN_CANDIDATE');self.assertFalse(v['primary_activation'])
    def test_late_persistence_stage_stays_shadow(self):
        v=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,'2026-12-03T18:01:00+00:00')
        self.assertEqual(v['records'][0]['status'],'LATE_ORIGIN_SHADOW')
    def test_changed_history_rejected(self):
        self.row['history_policy_id']='repaired-inputs-without-refit'
        with self.assertRaisesRegex(ValueError,'Recipe/history'):w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
    def test_future_offer_rejected(self):
        self.bind_offer();self.row['offer']['observed_UTC']='2026-12-03T17:10:00+00:00';self.cycle['expected_cases'][0]['offer_contract']['observed_UTC']=self.row['offer']['observed_UTC'];self.freeze=w.freeze_cycle(self.cycle,self.roster,self.at)
        with self.assertRaisesRegex(ValueError,'Later offer'):w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
    def test_forecast_only_cannot_invent_selected_side(self):
        self.row['selected_side']='OVER'
        with self.assertRaisesRegex(ValueError,'Forecast-only'):w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
    def test_inference_outcome_and_changed_kickoff_rejected(self):
        for field in ('actual','outcome','target_game_workload'):
            r=dict(self.row,**{field:None})
            with self.assertRaisesRegex(ValueError,'Outcome fields'):w.assemble_cycle(self.freeze,self.roster,[r],self.artifacts,self.at)
        self.row['kickoff_UTC']='2026-12-05T01:00:00+00:00'
        with self.assertRaisesRegex(ValueError,'Output identity changed kickoff'):w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
    def test_conditioning_change_rejected(self):
        self.row['conditioning_id']='all-roster-no-appearance'
        with self.assertRaisesRegex(ValueError,'Target conditioning'):w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
    def test_unadmitted_native_horizon_stays_shadow(self):
        del self.artifacts['origin-admission']
        r=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)['records'][0]
        self.assertEqual(r['status'],'SHADOW_NATIVE_HORIZON_UNADMITTED')
    def test_source_adapter_successor_needs_its_own_admission_binding(self):
        self.row['adapter_SHA256']='synthetic-new-adapter'
        self.artifacts['synthetic-new-adapter']={}
        out=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
        self.assertEqual(out['records'][0]['status'],'SHADOW_NATIVE_HORIZON_UNADMITTED')
        self.artifacts['origin-admission']['payload']['compatible_adapter_SHA256']=['synthetic-new-adapter']
        del self.artifacts['synthetic-new-adapter']
        out=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
        self.assertEqual(out['records'][0]['status'],'SHADOW_NATIVE_HORIZON_UNADMITTED')
        self.artifacts['synthetic-new-adapter']={}
        out=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
        self.assertEqual(out['records'][0]['status'],'PENDING_SERVER_PROOF_COMMON_ORIGIN_CANDIDATE')
    def test_unregistered_fallback_stays_shadow(self):
        self.row.update(attribution='FALLBACK',fallback_procedure_id='invented')
        r=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)['records'][0]
        self.assertIn('SHADOW_UNADMITTED_FALLBACK',r['qualification_limits'])
    def test_exact_offer_checks_values_identity_and_actual_body(self):
        self.bind_offer();w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
        for field,value,reason in [('line',None,'Finite exact'),('line',float('nan'),'Finite exact'),('sides',[],'Invalid offered'),('sides',['YES'],'Invalid offered'),('period','FIRST_HALF','Incompatible offer'),('player_id','wrong','Offer case identity')]:
            r=copy.deepcopy(self.row);r['offer'][field]=value
            with self.assertRaisesRegex(ValueError,reason):w.assemble_cycle(self.freeze,self.roster,[r],self.artifacts,self.at)
        self.artifacts['offer']['payload']['line']=3.5
        with self.assertRaisesRegex(ValueError,'Actual reopened offer body'):w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)
    def test_any_dictionary_or_unrelated_receipt_cannot_qualify_law(self):
        self.roster['nominees'][0]['product']='COUNT_LAW';self.cycle['expected_cases'][0]['product']='COUNT_LAW';self.row.update(product='COUNT_LAW',value={'not_a_valid_law':1},law_validator_receipt_SHA256='source');self.freeze=w.freeze_cycle(self.cycle,self.roster,self.at)
        r=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,self.at)['records'][0]
        self.assertIn('UNQUALIFIED_LAW',r['qualification_limits']);self.assertNotIn('COMMON_ORIGIN_CANDIDATE',r['status'])
    def test_producer_expiry_is_required_and_preserved(self):
        r=dict(self.row);del r['expiry_UTC']
        with self.assertRaisesRegex(ValueError,'Missing output binding expiry_UTC'):
            w.assemble_cycle(self.freeze,self.roster,[r],self.artifacts,self.at)
        out=w.assemble_cycle(self.freeze,self.roster,[self.row],self.artifacts,'2026-12-03T19:00:00+00:00')
        self.assertEqual(out['records'][0]['status'],'EXPIRED_NOT_CURRENT')
        self.assertEqual(out['records'][0]['expiry_UTC'],self.row['expiry_UTC'])
    def test_self_as_independent_reviewer_rejected(self):
        self.cycle['independent_reviewer']='B'
        with self.assertRaisesRegex(ValueError,'Separate reviewer'):w.freeze_cycle(self.cycle,self.roster,self.at)
    def test_history_explicit_zero_and_unknown_slots_are_distinct(self):
        from nfl_v2.hgb_control import FeatureHistory
        rows=[dict(player_id='synthetic',game_id=str(i),available=i,kickoff=i-1,values={'pass_int':y})for i,y in [(1,2),(2,None),(3,0),(4,9)]]
        features,last=FeatureHistory(rows).get('synthetic','QB','pass_int',4)
        self.assertEqual(features[0],1.0);self.assertEqual(features[1],2.0);self.assertEqual(last,3)
        self.assertEqual(features[4],0);self.assertEqual(features[9],1.0)
    def test_td_positive_is_sufficient_but_no_requires_both_zeros(self):
        from nfl_v2.empirical_benchmark import target_value
        self.assertEqual(target_value('anytime_td',{'rushing_tds':1,'receiving_tds':None}),1)
        self.assertIsNone(target_value('anytime_td',{'rushing_tds':0,'receiving_tds':None}))
        self.assertEqual(target_value('anytime_td',{'rushing_tds':0,'receiving_tds':0}),0)
if __name__=='__main__':unittest.main()
