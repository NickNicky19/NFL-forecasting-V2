"""Qualify one retained season of inputs for B's existing rec_yd adapter.

This stage reads pinned official CSV bodies. The caller must verify the real
owner receipt, feature-use scope and private recipient. It opens no network
connection, creates no queries, and issues no forecasts.
"""
import argparse
import collections
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from . import empirical_benchmark as original
from . import empirical_current_adapter as adapter


def instant(value):
    stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.utcoffset() is None:
        raise ValueError('Source and cutoff clocks must include a UTC offset')
    return stamp.astimezone(dt.timezone.utc)


def checked(path, binding):
    if path.stat().st_size != binding['bytes'] or not 0 < binding['bytes'] <= adapter.MAX_INPUT_BYTES:
        raise ValueError('Source length mismatch or excessive source size')
    body = path.read_bytes()
    if len(body) != binding['bytes'] or hashlib.sha256(body).hexdigest() != binding['SHA256']:
        raise ValueError('Source hash mismatch')
    return body


def reader(body, fields):
    csv_rows = csv.DictReader(io.StringIO(body.decode('utf-8-sig'), newline=''))
    header = csv_rows.fieldnames or []
    if len(header) != len(set(header)) or not fields.issubset(header):
        raise ValueError('Missing or duplicate source fields')
    return csv_rows


def season_stage(stats, schedule, bindings, season, cutoff):
    adapter.kernel_identity()
    cutoff = instant(cutoff)
    if season not in (2025, 2026) or cutoff.year != 2026:
        raise ValueError('Outside frozen H-RECENT history')
    if {bindings['stats']['name'], bindings['schedule']['name']} != {f'stats_player_week_{season}.csv', 'games.csv'}:
        raise ValueError('Wrong source body names')
    if stats.stat().st_size + schedule.stat().st_size > adapter.MAX_INPUT_BYTES:
        raise ValueError('Combined inputs exceed the weekly ceiling')
    clocks = []
    for binding in (bindings['stats'], bindings['schedule']):
        observed = instant(binding['observed_UTC'])
        available = instant(binding['available_UTC'])
        if available > observed or observed >= cutoff or observed > dt.datetime.now(dt.timezone.utc):
            raise ValueError('Source clocks contradict the origin or observation')
        clocks.append((available, observed))
    available = max(c[0] for c in clocks)
    observed = max(c[1] for c in clocks)
    games = {}
    for row in reader(checked(schedule, bindings['schedule']), {'game_id','season','game_type','week','gameday','gametime','home_team','away_team'}):
        if (row['season'], row['game_type']) != (str(season), 'REG'):
            continue
        game = row['game_id']
        if not game or game in games:
            raise ValueError('Missing or duplicate schedule game')
        if row['gameday'] and not row['gametime']:
            earliest = dt.datetime.fromisoformat(row['gameday']).replace(tzinfo=ZoneInfo('America/New_York'))
            if earliest + dt.timedelta(days=7) >= cutoff:
                games[game] = None
                continue
        if not row['gametime'] or not row['gameday']:
            raise ValueError('Schedule origin cannot be classified')
        kickoff = dt.datetime.fromisoformat(row['gameday']+'T'+row['gametime']).replace(tzinfo=ZoneInfo('America/New_York')).astimezone(dt.timezone.utc)
        if kickoff + dt.timedelta(days=7) < cutoff:
            games[game] = (int(row['week']), kickoff, row['home_team'], row['away_team'])
        else:
            games[game] = None
    ids = {'season','season_type','week','game_id','player_id','team','opponent_team','position'}
    fields = set(original.PHYSICAL_COUNTS) | set(original.PHYSICAL_YARDS)
    seen, represented = set(), set()
    counts = collections.Counter()
    output = []
    for row in reader(checked(stats, bindings['stats']), ids | fields):
        counts['raw'] += 1
        if row['season'] != str(season):
            raise ValueError('Unexpected season in official annual stats')
        if row['season_type'] != 'REG':
            counts['outside_regular_season'] += 1
            continue
        game = row['game_id']
        if game not in games:
            raise ValueError('Native game absent from calendar')
        if games[game] is None:
            counts['outside_seven_day_boundary'] += 1
            continue
        week, kickoff, home, away = games[game]
        if int(row['week']) != week or (row['team'],row['opponent_team']) not in ((home,away),(away,home)):
            raise ValueError('Stat row and game-week/team-opponent disagree')
        represented.add(game)
        if row['position'] not in adapter.ROLES:
            counts['outside_roles'] += 1
            continue
        identity = game, row['player_id']
        if not re.fullmatch(r'00-\d{7}', identity[1]):
            counts['unqualified_player_identity'] += 1
            continue
        if identity in seen:
            raise ValueError('Duplicate or conflicting player-game')
        seen.add(identity)
        values = {k: original.numeric(row[k]) for k in fields}
        if any(row[k].strip() and values[k] is None for k in fields):
            raise ValueError('Malformed nonblank numeric source field')
        played = (any(original.valid_count(values[k]) and values[k] > 0 for k in original.PHYSICAL_COUNTS)
                  or any(values[k] is not None and values[k] != 0 for k in original.PHYSICAL_YARDS))
        value = original.target_value('rec_yd', values) if played else None
        status = 'participation_unknown' if not played else ('played_yards_unknown' if value is None else 'played_yards_known')
        counts[status] += 1
        if value is not None and value == 0:
            counts['explicit_zero_with_play_evidence'] += 1
        output.append(dict(season=season, game_id=game, player_id=identity[1], position=row['position'],
                           kickoff_UTC=kickoff.isoformat(), source_available_UTC=available.isoformat(),
                           source_observed_UTC=observed.isoformat(), identity_state='STABLE_EVENT_TIME_IDENTITY',
                           position_state='EVENT_TIME_POSITION', participation_state='QUALIFIED_PLAYED' if played else 'UNKNOWN',
                           value=value))
    eligible = {k for k, v in games.items() if v is not None}
    counts['expected_games_by_age'] = len(eligible)
    counts['represented_games'] = len(represented)
    counts['missing_games'] = len(eligible - represented)
    return dict(season=season, cutoff_UTC=cutoff.isoformat(), source_ids=[bindings['stats'],bindings['schedule']],
                counts=dict(counts), observations=output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('stats', 'schedule', 'bindings', 'private-output'):
        parser.add_argument('--'+name, required=True, type=Path)
    parser.add_argument('--season', choices=(2025,2026), required=True, type=int)
    parser.add_argument('--cutoff', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    repo = Path(__file__).resolve().parents[1]
    if args.private_output.resolve().is_relative_to(repo):
        parser.error('Private source rows require the existing private recipient')
    bindings = json.loads(args.bindings.read_bytes())
    stage = season_stage(args.stats,args.schedule,bindings,args.season,args.cutoff)
    result = adapter.export.immutable(args.private_output,stage)
    print(json.dumps(dict(technical_stage='PREPARED_SEASON_INPUT',counts=stage['counts'],**result)))


if __name__ == '__main__':
    main()
