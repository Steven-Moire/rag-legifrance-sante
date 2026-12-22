from review_app.api.v1.pdf_text_utils import safe_latin1


class TestSafeLatin1:
    def test_replaces_em_and_en_dash(self):
        assert safe_latin1("a—b–c") == "a-b-c"

    def test_replaces_curly_quotes(self):
        assert safe_latin1("‘hi’ “there”") == "'hi' \"there\""

    def test_replaces_ellipsis(self):
        assert safe_latin1("wait…") == "wait..."

    def test_truncates_to_max_chars(self):
        assert len(safe_latin1("x" * 500, max_chars=10)) == 10

    def test_strips_characters_outside_latin1(self):
        result = safe_latin1("emoji 🎉 test")
        # non-latin1 chars replaced, must not raise and must stay latin-1 encodable
        result.encode("latin-1")

    def test_plain_ascii_passes_through_unchanged(self):
        assert safe_latin1("plain text") == "plain text"
