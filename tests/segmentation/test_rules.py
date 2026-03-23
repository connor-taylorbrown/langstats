from langstats.segmentation.rules import close_rules, open_rules


class TestLatinCloseRules:
    def test_full_stop_space(self):
        assert close_rules["."](next_char=" ")

    def test_full_stop_eof(self):
        assert close_rules["."](next_char=None)

    def test_full_stop_quote(self):
        assert close_rules["."](next_char='"')

    def test_full_stop_letter_no_close(self):
        assert not close_rules["."](next_char="A")

    def test_comma(self):
        assert close_rules[","](next_char="x")

    def test_question_mark(self):
        assert close_rules["?"](next_char="x")

    def test_exclamation_mark(self):
        assert close_rules["!"](next_char="x")

    def test_closing_quote(self):
        assert close_rules["\u201d"](next_char="x")

    def test_closing_paren(self):
        assert close_rules[")"](next_char="x")


class TestLatinOpenRules:
    def test_quote_after_space(self):
        assert open_rules["\u201c"](prev_char=" ")

    def test_quote_after_null(self):
        assert open_rules["\u201c"](prev_char=None)

    def test_quote_after_letter_no_open(self):
        assert not open_rules["\u201c"](prev_char="a")

    def test_open_paren_ignores_lookbehind(self):
        assert open_rules["("](prev_char="a")
        assert open_rules["("](prev_char=None)


class TestCJKCloseRules:
    def test_cjk_full_stop_no_whitespace(self):
        assert close_rules["\u3002"](next_char="\u6b21")

    def test_cjk_full_stop_eof(self):
        assert close_rules["\u3002"](next_char=None)

    def test_cjk_closing_quote(self):
        assert close_rules["\u300d"](next_char="\u6b21")


class TestCJKOpenRules:
    def test_cjk_open_quote_ignores_lookbehind(self):
        assert open_rules["\u300c"](prev_char="\u8a9e")
        assert open_rules["\u300c"](prev_char=None)

    def test_cjk_double_open_quote(self):
        assert open_rules["\u300e"](prev_char="\u8a9e")


class TestHebrewCloseRules:
    def test_geresh_space(self):
        assert close_rules["\u05f3"](next_char=" ")

    def test_geresh_eof(self):
        assert close_rules["\u05f3"](next_char=None)

    def test_geresh_letter_no_close(self):
        assert not close_rules["\u05f3"](next_char="\u05d9")

    def test_gershayim_space(self):
        assert close_rules["\u05f4"](next_char=" ")

    def test_gershayim_eof(self):
        assert close_rules["\u05f4"](next_char=None)

    def test_gershayim_letter_no_close(self):
        assert not close_rules["\u05f4"](next_char="\u05dc")

    def test_gershayim_before_close_punct(self):
        assert close_rules["\u05f4"](next_char=".")

    def test_sof_pasuq_always_closes(self):
        assert close_rules["\u05c3"](next_char="\u05d5")
        assert close_rules["\u05c3"](next_char=None)


class TestHebrewOpenRules:
    def test_gershayim_after_space(self):
        assert open_rules["\u05f4"](prev_char=" ")

    def test_gershayim_after_null(self):
        assert open_rules["\u05f4"](prev_char=None)

    def test_gershayim_after_letter_no_open(self):
        assert not open_rules["\u05f4"](prev_char="\u05d4")


class TestNonPunctuation:
    def test_regular_letter_not_in_close(self):
        assert "a" not in close_rules

    def test_regular_letter_not_in_open(self):
        assert "a" not in open_rules

    def test_hebrew_letter_not_in_close(self):
        assert "\u05d0" not in close_rules

    def test_digit_not_in_close(self):
        assert "5" not in close_rules
