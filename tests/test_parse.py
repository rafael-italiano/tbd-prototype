from release_bot.commands import parse_command


def test_valid_commands():
    assert parse_command("/proceed qa") == "/proceed qa"
    assert parse_command("  /Proceed   PROD \nthanks") == "/proceed prod"
    assert parse_command("/rollback") == "/rollback"


def test_ignored():
    for body in ["", "proceed qa", "please /proceed qa", "/proceed", "/proceed staging"]:
        assert parse_command(body) is None
