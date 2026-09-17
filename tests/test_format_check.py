"""The format self-check is only worth running if it fails on the mistakes it exists to catch.
Each test breaks one rule in an otherwise good file and expects a problem that names it."""
import unittest

from gamepulse_convert.emitter import format_game
from tests import format_check
from tests.sample_game import sample_game


def set_cell(text: str, section: str, row_index: int, column: str, value: str) -> str:
    _, sections, _ = format_check.read(text)
    number, cells = sections[section]["rows"][row_index]
    cells = list(cells)
    cells[sections[section]["columns"].index(column)] = value
    lines = text.split("\n")
    lines[number - 1] = ",".join(cells)
    return "\n".join(lines)


class FormatCheckCatchesTest(unittest.TestCase):
    def setUp(self):
        self.good = format_game(sample_game())

    def assertCaught(self, text: str, fragment: str):
        problems = format_check.check_text(text)
        self.assertTrue(any(fragment in problem for problem in problems),
                        f"no problem mentioning {fragment!r}; got {problems}")

    def test_a_good_file_has_no_problems(self):
        self.assertEqual(format_check.check_text(self.good), [])

    def test_true_instead_of_1(self):
        self.assertCaught(set_cell(self.good, "GAME_INNING_SCORES", 0, "is_top_half", "True"),
                          "is_top_half is 'True', not 1 or 0")

    def test_decimal_or_blank_games_number(self):
        for value in ("5.0", ""):
            with self.subTest(value=value):
                self.assertCaught(set_cell(self.good, "GAMES", 0, "home_hits", value),
                                  f"home_hits is {value!r}, not a whole number")

    def test_space_after_a_comma_in_a_header(self):
        self.assertCaught(self.good.replace("game_id,project_id,player_id", "game_id, project_id,player_id", 1),
                          "header ' project_id' has spaces")

    def test_blank_line_inside_a_section(self):
        _, sections, _ = format_check.read(self.good)
        number = sections["GAME_BATTING"]["rows"][0][0]
        lines = self.good.split("\n")
        self.assertCaught("\n".join(lines[:number] + [""] + lines[number:]), "data outside any section")

    def test_spreadsheet_padded_section_name(self):
        self.assertCaught(self.good.replace("[GAMES]", "[GAMES],,,", 1), "data outside any section")

    def test_games_id_that_differs_from_the_manifest(self):
        self.assertCaught(set_cell(self.good, "GAMES", 0, "game_id", "other"), "does not match the manifest game_id")

    def test_no_pitching_rows(self):
        _, sections, _ = format_check.read(self.good)
        numbers = {number for number, _ in sections["GAME_PITCHING"]["rows"]}
        text = "\n".join(line for n, line in enumerate(self.good.split("\n"), 1) if n not in numbers)
        self.assertCaught(text, "[GAME_PITCHING] has no data rows")

    def test_substitution_slot_counted_from_1(self):
        self.assertCaught(set_cell(self.good, "GAME_SUBSTITUTIONS", 0, "batting_order_slot", "9"),
                          "outside -1..8 (counts from 0)")

    def test_date_not_written_yyyy_mm_dd(self):
        self.assertCaught(self.good.replace("# game_date=2001-06-01", "# game_date=06/01/2001", 1),
                          "is not a YYYY-MM-DD date")

    def test_appearance_order_not_restarting_for_the_second_team(self):
        pitching = format_check.records(format_check.read(self.good)[1], "GAME_PITCHING")
        index = [r["player_id"] for r in pitching].index("bpit001")
        self.assertCaught(set_cell(self.good, "GAME_PITCHING", index, "appearance_order", "3"),
                          "appearance_order does not restart at 1")

    def test_padded_team_id(self):
        self.assertCaught(set_cell(self.good, "GAME_BATTING", 0, "team_id", "AAA "), "has spaces around it")

    def test_runs_that_do_not_add_up(self):
        self.assertCaught(set_cell(self.good, "GAME_BATTING", 0, "r", "5"), "batting r totals")


if __name__ == "__main__":
    unittest.main()
