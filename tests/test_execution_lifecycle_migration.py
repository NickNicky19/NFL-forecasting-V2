"""Synthetic migration invariants; no NFL data or invented execution IDs."""
import copy, importlib.util, json, pathlib, tempfile, unittest

P = pathlib.Path(__file__).resolve().parents[1] / 'tools/migrate_execution_lifecycle_v1.py'
spec = importlib.util.spec_from_file_location('lifecycle_migration', P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        (self.root / 'validator.py').write_text('STRICT_ORIGINAL_GUARD\n')
        (self.root / 'evidence.json').write_text('{"state":"RETAINED"}\n')
        self.event = b'{"UTC":"synthetic","event":"DOCUMENTED_LIFECYCLE","spent_CPU":7}\n'
        self.original = b'{"run_id":"recorded-A"}\n' + self.event + b'{"run_id":"recorded-B"}\n'
        ref = self.root / 'evidence.json'
        self.manifest = dict(schema='B_EXECUTION_LIFECYCLE_SPLIT_ALLOWLIST_v1', migration_id='SYNTHETIC',
                             source_path='EXECUTIONS.jsonl', source_bytes=len(self.original),
                             source_lines=3, source_SHA256=m.sha(self.original), validator_path='validator.py',
                             validator_SHA256=m.sha((self.root / 'validator.py').read_bytes()),
                             allowed_events=[dict(source_line=2, line_SHA256=m.sha(self.event),
                                 event='DOCUMENTED_LIFECYCLE', UTC='synthetic',
                                 evidence=[dict(path='evidence.json', bytes=ref.stat().st_size, SHA256=m.sha(ref.read_bytes()))])])
        (self.root / 'EXECUTIONS.jsonl').write_bytes(self.original)

    def rebind(self, body):
        self.manifest.update(source_bytes=len(body), source_lines=len(body.splitlines()), source_SHA256=m.sha(body))

    def test_exact_split_preserves_all_ids_and_cpu_evidence(self):
        runs, events, r = m.project(self.original, self.manifest, self.root)
        self.assertEqual(runs, b'{"run_id":"recorded-A"}\n{"run_id":"recorded-B"}\n')
        self.assertEqual(events, self.event)
        self.assertEqual(json.loads(events)['spent_CPU'], 7)
        self.assertEqual(r['invented_execution_ids'], 0)
        self.assertEqual(r['original_reconstruction'], 'BYTE_EXACT_PASS')

    def test_unknown_missing_id_is_not_filtered(self):
        b = self.original + b'{"UTC":"synthetic","event":"LOOKS_LIKE_EVENT"}\n'
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_MISSING_ID'): m.project(b, self.manifest, self.root)

    def test_duplicate_existing_ids_still_fail(self):
        b = self.original.replace(b'recorded-B', b'recorded-A')
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_EXECUTION_ID'): m.project(b, self.manifest, self.root)

    def test_empty_run_id_is_not_reclassified_as_event(self):
        b = self.original.replace(b'recorded-B', b'')
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'MISSING_OR_INVALID'): m.project(b, self.manifest, self.root)

    def test_guard_change_and_evidence_change_fail_closed(self):
        (self.root / 'validator.py').write_text('RELAXED\n')
        with self.assertRaisesRegex(ValueError, 'VALIDATOR_CHANGED'): m.project(self.original, self.manifest, self.root)
        (self.root / 'validator.py').write_text('STRICT_ORIGINAL_GUARD\n')
        (self.root / 'evidence.json').write_text('{}\n')
        with self.assertRaisesRegex(ValueError, 'DOCUMENTARY_EVIDENCE_CHANGED'): m.project(self.original, self.manifest, self.root)

    def test_source_or_line_tampering_fails(self):
        with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGED'): m.project(self.original+b' ', self.manifest, self.root)
        v=copy.deepcopy(self.manifest);v['allowed_events'][0]['line_SHA256']='wrong'
        with self.assertRaisesRegex(ValueError, 'LIFECYCLE_COMMITMENT'): m.project(self.original,v,self.root)

    def test_stage_does_not_mutate_canonical_and_apply_preserves_original(self):
        manifest=self.root/'manifest.json';manifest.write_text(json.dumps(self.manifest))
        backup=self.root/'backup.jsonl';events=self.root/'events.jsonl'
        m.migrate(self.root,manifest,backup,events,self.root/'stage.json')
        self.assertEqual((self.root/'EXECUTIONS.jsonl').read_bytes(),self.original)
        self.assertEqual(backup.read_bytes(),self.original)
        m.migrate(self.root,manifest,backup,events,self.root/'apply.json',apply=True)
        self.assertEqual(m.execution_ids((self.root/'EXECUTIONS.jsonl').read_bytes()),['recorded-A','recorded-B'])
        self.assertEqual(backup.read_bytes(),self.original)
        self.assertEqual(events.read_bytes(),self.event)
        verified=m.verify_applied(self.root,manifest,backup,events,self.root/'apply.json')
        self.assertEqual(verified['current_run_records'],2)
        with (self.root/'EXECUTIONS.jsonl').open('ab')as f:f.write(b'{"run_id":"actual-later-record"}\n')
        self.assertEqual(m.verify_applied(self.root,manifest,backup,events,self.root/'apply.json')['current_run_records'],3)
        events.write_bytes(events.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'PRESERVED_LIFECYCLE_STREAM_CHANGED'):
            m.verify_applied(self.root,manifest,backup,events,self.root/'apply.json')

    def test_no_apply_can_overwrite_original_with_a_backup_alias(self):
        manifest=self.root/'manifest.json';manifest.write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError,'OUTPUTS_MUST_BE_DISTINCT'):
            m.migrate(self.root,manifest,self.root/'EXECUTIONS.jsonl',self.root/'events.jsonl',self.root/'receipt.json',True)
        self.assertEqual((self.root/'EXECUTIONS.jsonl').read_bytes(),self.original)

if __name__ == '__main__': unittest.main()
