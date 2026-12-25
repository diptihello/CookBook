from cookbook import auth, make_code


def test_new_codes_are_strong_and_different():
    a, b = make_code.new_code(), make_code.new_code()
    assert auth.is_strong_enough(a) and a != b and len(a) >= 24


def test_save_replaces_only_the_code_line(tmp_path):
    env = tmp_path / ".env"
    env.write_text("GROQ_API_KEY=keep-me\nAPP_ACCESS_CODE=old\nOTHER=1\n", encoding="utf-8")
    make_code.save_code(env, "NEWCODE")
    assert env.read_text(encoding="utf-8") == "GROQ_API_KEY=keep-me\nAPP_ACCESS_CODE=NEWCODE\nOTHER=1\n"


def test_save_adds_the_line_when_missing_or_no_file(tmp_path):
    env = tmp_path / ".env"
    make_code.save_code(env, "X1")
    assert env.read_text(encoding="utf-8") == "APP_ACCESS_CODE=X1\n"
    env.write_text("GROQ_API_KEY=k", encoding="utf-8")
    make_code.save_code(env, "X2")
    assert env.read_text(encoding="utf-8") == "GROQ_API_KEY=k\nAPP_ACCESS_CODE=X2\n"
