"""A hand-built, consistent intermediate game for the emitter tests. No adapter is involved.

AAA 2 at BBB 3 on 2001-06-01. BBB led after eight and a half innings, so there is no bottom of
the 9th. AAA's pitcher bats: a pinch hitter replaces him in the 7th and a reliever takes the
slot. BBB uses a designated hitter, so its pitching change involves no batting slot.
"""
import datetime

from gamepulse_convert.model import BattingLine, FieldingLine, Game, InningScore, PitchingLine, Substitution

AWAY_LINE = [0, 1, 0, 0, 0, 0, 1, 0, 0]
HOME_LINE = [1, 0, 2, 0, 0, 0, 0, 0]


def sample_game() -> Game:
    return Game(
        source_ref="sample", date=datetime.date(2001, 6, 1), game_number=0, home_team="BBB", away_team="AAA",
        home_score=3, away_score=2, home_hits=5, away_hits=4, home_errors=0, away_errors=1,
        home_lob=6, away_lob=5, home_risp_lob=3, away_risp_lob=2,
        winning_pitcher="bpit001", losing_pitcher="apit001", save_pitcher="bclo001", player_of_game="btwo001",
        inning_scores=[InningScore(i, True, runs) for i, runs in enumerate(AWAY_LINE, 1)]
                      + [InningScore(i, False, runs) for i, runs in enumerate(HOME_LINE, 1)],
        batting=[
            BattingLine("aone001", "AAA", 1, "CF", True, ab=4, r=1, h=1),
            BattingLine("atwo001", "AAA", 2, "2B", True, ab=4, r=1, h=1, doubles=1),
            BattingLine("athr001", "AAA", 3, "1B", True, ab=4, h=1),
            BattingLine("afou001", "AAA", 4, "LF", True, ab=4, so=1),
            BattingLine("afiv001", "AAA", 5, "SS", True, ab=3, bb=1, ibb=1),
            BattingLine("asix001", "AAA", 6, "3B", True, ab=3),
            BattingLine("asev001", "AAA", 7, "RF", True, ab=3),
            BattingLine("aeig001", "AAA", 8, "C", True, ab=3, hbp=1),
            BattingLine("apit001", "AAA", 9, "P", True, ab=2, sh=1),
            BattingLine("aphh001", "AAA", 9, "PH", False, ab=1, h=1),
            BattingLine("arel001", "AAA", 9, "P", False),
            BattingLine("bone001", "BBB", 1, "CF", True, ab=4, r=1, h=2),
            BattingLine("btwo001", "BBB", 2, "2B", True, ab=4, r=1, h=1, hr=1, rbi=2),
            BattingLine("bthr001", "BBB", 3, "1B", True, ab=3, r=1, h=1, bb=1),
            BattingLine("bfou001", "BBB", 4, "DH", True, ab=3, h=1),
            BattingLine("bfiv001", "BBB", 5, "SS", True, ab=3),
            BattingLine("bsix001", "BBB", 6, "3B", True, ab=3, so=1),
            BattingLine("bsev001", "BBB", 7, "RF", True, ab=3),
            BattingLine("beig001", "BBB", 8, "C", True, ab=3),
            BattingLine("bnin001", "BBB", 9, "LF", True, ab=3),
        ],
        pitching=[
            PitchingLine("apit001", "AAA", 1, 18, h=4, r=3, er=2, bb=1, so=3, hr=1, bfp=23, loss=True),
            PitchingLine("arel001", "AAA", 2, 6, h=1, bfp=7),
            PitchingLine("bpit001", "BBB", 1, 24, h=4, r=2, er=2, bb=1, ibb=1, so=5, hbp=1, bfp=30, pk=1, win=True),
            PitchingLine("bclo001", "BBB", 2, 3, so=1, bfp=3, save=True),
        ],
        fielding=[
            FieldingLine("aone001", "AAA", "CF", po=3), FieldingLine("atwo001", "AAA", "2B", po=2, a=4),
            FieldingLine("athr001", "AAA", "1B", po=9), FieldingLine("afou001", "AAA", "LF", po=2),
            FieldingLine("afiv001", "AAA", "SS", a=3, e=1), FieldingLine("asix001", "AAA", "3B", a=2),
            FieldingLine("asev001", "AAA", "RF", po=1), FieldingLine("aeig001", "AAA", "C", po=7),
            FieldingLine("apit001", "AAA", "P"), FieldingLine("arel001", "AAA", "P"),
            FieldingLine("bone001", "BBB", "CF", po=4), FieldingLine("btwo001", "BBB", "2B", po=3, a=3, dp=1),
            FieldingLine("bthr001", "BBB", "1B", po=10, dp=1), FieldingLine("bfiv001", "BBB", "SS", a=4, dp=1),
            FieldingLine("bsix001", "BBB", "3B", a=1), FieldingLine("bsev001", "BBB", "RF", po=2),
            FieldingLine("beig001", "BBB", "C", po=6, pb=1), FieldingLine("bnin001", "BBB", "LF", po=2),
            FieldingLine("bpit001", "BBB", "P"), FieldingLine("bclo001", "BBB", "P"),
        ],
        substitutions=[
            Substitution("AAA", "PH", "apit001", "aphh001", 9, 7, True, "PH"),
            Substitution("AAA", "P", "aphh001", "arel001", 9, 7, False, "P"),
            Substitution("BBB", "P", "bpit001", "bclo001", None, 9, True, "P"),
        ],
    )
