from cookbook.config import load_env


def test_load_env_reads_values_and_skips_comments_and_blanks(tmp_path):
    f = tmp_path / ".env"
    f.write_text("# note\n\nGROQ_API_KEY=abc123\nEMPTY=\nQUOTED=\"x y\"\n", encoding="utf-8")
    env = {}
    load_env(str(f), environ=env)
    assert env == {"GROQ_API_KEY": "abc123", "QUOTED": "x y"}


def test_existing_environment_wins(tmp_path):
    f = tmp_path / ".env"
    f.write_text("GROQ_API_KEY=from_file\n", encoding="utf-8")
    env = {"GROQ_API_KEY": "from_shell"}
    load_env(str(f), environ=env)
    assert env["GROQ_API_KEY"] == "from_shell"


def test_missing_file_is_fine(tmp_path):
    env = {}
    load_env(str(tmp_path / "nope"), environ=env)
    assert env == {}
