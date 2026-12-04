"""Source intake invariants for the two funded B weekly origins."""
import csv
import hashlib
import tempfile
import unittest
from pathlib import Path

from nfl_v2 import empirical_benchmark as kernel
from nfl_v2.empirical_weekly_source import season_stage


class WeeklySourceTest(unittest.TestCase):
    cutoff = '2026-12-04T00:45:00Z'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = dict(game_id='g', season=2026, game_type='REG', week=12, gameday='2026-11-26',
                         gametime='15:00', home_team='AA', away_team='BB')
        self.row = dict(season=2026, season_type='REG', week=12, game_id='g', team='AA',
                        opponent_team='BB', position='WR', player_id='00-0000001')
        self.row.update(dict.fromkeys(kernel.PHYSICAL_COUNTS + kernel.PHYSICAL_YARDS, ''))

    def source(self, name, rows):
        path = self.root / name
        with path.open('w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        body = path.read_bytes()
        return path, dict(name=name, SHA256=hashlib.sha256(body).hexdigest(), bytes=len(body),
                          observed_UTC='2026-11-28T19:00:00Z', available_UTC='2026-11-28T17:00:00Z')

    def stage(self, rows, games=None, change=None):
        stat, sb = self.source('stats_player_week_2026.csv',rows)
        sched, gb = self.source('games.csv',games or [self.game])
        if change:
            sb.update(change)
        return season_stage(stat,sched,dict(stats=sb,schedule=gb),2026,self.cutoff)

    def test_played_zero_unknown_and_negative(self):
        rows = [dict(self.row, targets='1', receiving_yards='0'), dict(self.row, player_id='00-0000002', receiving_yards='0'),
                dict(self.row, player_id='00-0000003', carries='1'), dict(self.row, player_id='00-0000004', receiving_yards='-2')]
        result = self.stage(rows)
        self.assertEqual([r['value'] for r in result['observations']], [0,None,None,-2])
        self.assertEqual(result['counts']['explicit_zero_with_play_evidence'],1)
        self.assertEqual(result['counts']['participation_unknown'],1)
        self.assertEqual(result['counts']['played_yards_unknown'],1)

    def test_age_cutoff_before_numeric_value_and_absent_games(self):
        games = [self.game,dict(self.game,game_id='later',gametime='19:45'),dict(self.game,game_id='absent')]
        result = self.stage([self.row,dict(self.row,game_id='later', receiving_yards='invalid')],games)
        self.assertEqual(result['counts']['outside_seven_day_boundary'],1)
        self.assertEqual(result['counts']['expected_games_by_age'],2)
        self.assertEqual(result['counts']['missing_games'],1)

    def test_source_binding_and_native_identity(self):
        for rows,change in (([self.row],{'SHA256':'0'*64}),
                            ([self.row],{'observed_UTC':'2026-11-28T12:00:00Z'}),
                            ([self.row],{'observed_UTC':self.cutoff}),
                            ([dict(self.row,opponent_team='CC')],None),
                            ([self.row,dict(self.row,targets='3')],None)):
            with self.subTest(change=change,rows=len(rows)),self.assertRaises(ValueError):
                self.stage(rows,change=change)
