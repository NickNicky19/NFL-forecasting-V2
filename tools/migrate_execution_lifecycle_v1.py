"""Exact, allowlisted split of legacy lifecycle evidence from execution IDs.

The checkpoint validator is deliberately unchanged. Unknown/malformed execution
records are never filtered. Old records acquire no synthetic run_id. Applying is
an explicit owner action; staging does not change canonical files.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, os
from pathlib import Path

def sha(body):
    return hashlib.sha256(body).hexdigest()

def parse(body):
    return json.loads(body, parse_constant=lambda x: (_ for _ in ()).throw(ValueError('NONFINITE_JSON')))

def execution_ids(body):
    """Strictly require real, nonempty, unique recorded IDs in the run lane."""
    ids = []
    for line in body.splitlines():
        if not line.strip():
            raise ValueError('BLANK_EXECUTION_RECORD')
        row = parse(line)
        if not isinstance(row, dict) or not isinstance(row.get('run_id'), str) or not row['run_id'].strip():
            raise ValueError('MISSING_OR_INVALID_EXECUTION_ID')
        ids.append(row['run_id'])
    if len(ids) != len(set(ids)):
        raise ValueError('DUPLICATE_EXECUTION_ID')
    return ids

def project(body, manifest, root):
    if manifest.get('schema') != 'B_EXECUTION_LIFECYCLE_SPLIT_ALLOWLIST_v1':
        raise ValueError('UNKNOWN_MIGRATION_SCHEMA')
    if len(body) != manifest['source_bytes'] or sha(body) != manifest['source_SHA256']:
        raise ValueError('SOURCE_CHANGED_NOT_APPROVED')
    root = Path(root)
    validator = root / manifest['validator_path']
    if sha(validator.read_bytes()) != manifest['validator_SHA256']:
        raise ValueError('VALIDATOR_CHANGED')
    lines = body.splitlines(keepends=True)
    if len(lines) != manifest['source_lines']:
        raise ValueError('SOURCE_LINE_COUNT')
    allowed = {x['source_line']: x for x in manifest['allowed_events']}
    if len(allowed) != len(manifest['allowed_events']):
        raise ValueError('DUPLICATE_MIGRATION_LINE')
    kept, moved, mapping, ids = [], [], [], []
    for number, line in enumerate(lines, 1):
        row = parse(line)
        if not isinstance(row, dict):
            raise ValueError('NONOBJECT_LEDGER_RECORD')
        if 'run_id' in row:
            if number in allowed:
                raise ValueError('ALLOWLIST_CANNOT_MOVE_EXISTING_EXECUTION_ID')
            kept.append(line)
            ids.append(row['run_id'])
            continue
        evidence = allowed.get(number)
        if evidence is None:
            raise ValueError('UNKNOWN_MISSING_ID_RECORD')
        if (sha(line) != evidence['line_SHA256'] or row.get('event') != evidence['event']
                or row.get('UTC') != evidence['UTC']):
            raise ValueError('LIFECYCLE_COMMITMENT_MISMATCH')
        if not evidence.get('evidence'):
            raise ValueError('DOCUMENTARY_EVIDENCE_REQUIRED')
        for ref in evidence['evidence']:
            relative = Path(ref['path'])
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('INVALID_EVIDENCE_PATH')
            bb = (root / relative).read_bytes()
            if len(bb) != ref['bytes'] or sha(bb) != ref['SHA256']:
                raise ValueError('DOCUMENTARY_EVIDENCE_CHANGED')
        moved.append(line)
        mapping.append(dict(source_line=number, lifecycle_line=len(moved),
                            line_SHA256=sha(line), event=row['event'], UTC=row['UTC']))
    if set(allowed) != {x['source_line'] for x in mapping}:
        raise ValueError('UNCONSUMED_ALLOWLIST')
    run_body, event_body = b''.join(kept), b''.join(moved)
    if execution_ids(run_body) != ids:
        raise ValueError('EXECUTION_IDENTITIES_CHANGED')
    # Reconstruct every original byte and ordering from the two lanes.
    ki, mi, restored = iter(kept), iter(moved), []
    for i in range(1, len(lines) + 1):
        restored.append(next(mi) if i in allowed else next(ki))
    if b''.join(restored) != body:
        raise ValueError('ORIGINAL_RECONSTRUCTION_FAILED')
    receipt = dict(migration_id=manifest['migration_id'], source_SHA256=sha(body),
                   source_bytes=len(body), source_lines=len(lines),
                   execution_SHA256=sha(run_body), execution_bytes=len(run_body),
                   execution_records=len(kept), lifecycle_SHA256=sha(event_body),
                   lifecycle_bytes=len(event_body), lifecycle_records=len(moved),
                   mapping=mapping, original_reconstruction='BYTE_EXACT_PASS',
                   invented_execution_ids=0, validator_changed=False)
    return run_body, event_body, receipt

def immutable(path, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != body:
            raise ValueError('PRESERVED_OUTPUT_CONFLICT')
        return
    with path.open('xb') as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != body:
        raise ValueError('OUTPUT_REOPEN_FAILED')

def migrate(root, manifest_path, backup, events, receipt_path, apply=False):
    root = Path(root).resolve()
    manifest = parse(Path(manifest_path).read_bytes())
    source = root / manifest['source_path']
    paths = [source.resolve(), Path(backup).resolve(), Path(events).resolve(), Path(receipt_path).resolve()]
    if len(paths) != len(set(paths)):
        raise ValueError('OUTPUTS_MUST_BE_DISTINCT')
    original = source.read_bytes()
    run_body, event_body, receipt = project(original, manifest, root)
    # Preserve and independently reopen originals before any canonical change.
    immutable(backup, original)
    immutable(events, event_body)
    if apply:
        if source.read_bytes() != original:
            raise ValueError('CANONICAL_CHANGED_BEFORE_APPLY')
        temp = source.with_name(source.name + '.lifecycle-migration-tmp')
        try:
            with temp.open('xb') as f:
                f.write(run_body)
                f.flush()
                os.fsync(f.fileno())
            if source.read_bytes() != original:
                raise ValueError('CANONICAL_CHANGED_DURING_APPLY')
            os.replace(temp, source)
            if source.read_bytes() != run_body:
                raise ValueError('CANONICAL_REOPEN_FAILED')
        finally:
            temp.unlink(missing_ok=True)
    else:
        # The projected run lane is a separate sibling of the requested receipt.
        immutable(Path(receipt_path).with_suffix('.projected.jsonl'), run_body)
    receipt.update(state='APPLIED_EXACT_SPLIT' if apply else 'STAGED_NOT_APPLIED',
                   UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   preservation_scope='Owner-local exact snapshot plus original Git history; no offhost durability or public disclosure claim.')
    immutable(receipt_path, (json.dumps(receipt, indent=2) + '\n').encode())
    return receipt

def verify_applied(root, manifest_path, backup, events, receipt_path):
    """Verify preserved evidence plus the strict current run lane, read-only."""
    root = Path(root).resolve()
    manifest = parse(Path(manifest_path).read_bytes())
    original = Path(backup).read_bytes()
    expected_runs, expected_events, expected = project(original, manifest, root)
    current = (root / manifest['source_path']).read_bytes()
    if not current.startswith(expected_runs):
        raise ValueError('MIGRATED_EXECUTION_PREFIX_CHANGED')
    current_ids = execution_ids(current)  # Also rejects malformed later appends.
    if Path(events).read_bytes() != expected_events:
        raise ValueError('PRESERVED_LIFECYCLE_STREAM_CHANGED')
    receipt = parse(Path(receipt_path).read_bytes())
    if receipt.get('state') != 'APPLIED_EXACT_SPLIT' or any(
            receipt.get(k) != expected[k] for k in expected):
        raise ValueError('APPLIED_RECEIPT_CHANGED')
    return dict(state='PASS_APPLIED_PRESERVATION_AND_STRICT_CURRENT_RUN_IDS',
                original_records=expected['source_lines'], migrated_run_records=expected['execution_records'],
                current_run_records=len(current_ids), lifecycle_records=expected['lifecycle_records'],
                invented_execution_ids=0, validator_changed=False)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'manifest', 'backup', 'events', 'receipt'):
        ap.add_argument('--' + name, required=True, type=Path)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true', help='Owner-only explicit canonical migration')
    mode.add_argument('--verify-applied', action='store_true', help='Read-only ongoing preservation check')
    a = ap.parse_args()
    if a.verify_applied:
        print(json.dumps(verify_applied(a.root, a.manifest, a.backup, a.events, a.receipt)))
    else:
        result = migrate(a.root, a.manifest, a.backup, a.events, a.receipt, a.apply)
        print(json.dumps({k: result[k] for k in ('state', 'execution_records', 'lifecycle_records',
                                                'source_SHA256', 'execution_SHA256', 'lifecycle_SHA256')}))

if __name__ == '__main__':
    main()
