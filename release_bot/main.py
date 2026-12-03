import json
import logging
import os
import time
from datetime import datetime, timezone

from .commands import Bot, parse_command
from .config import Config
from .github import GitHub

log = logging.getLogger("release_bot")


def load_state(path: str) -> dict:
    if os.path.exists(path):
        with open(path) as f:
            state = json.load(f)
        state.setdefault("qa_sha", {})
        return state
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {"started_at": now, "since": now, "processed": [], "qa_sha": {}}


def save_state(path: str, state: dict) -> None:
    state["processed"] = state["processed"][-500:]
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def poll_once(gh: GitHub, bot: Bot, state: dict) -> None:
    poll_start = datetime.now(timezone.utc).isoformat(timespec="seconds")
    comments = gh.paginate(
        f"/repos/{gh.repo}/issues/comments",
        {"since": state["since"], "sort": "created", "direction": "asc"},
    )
    for c in comments:
        if c["id"] in state["processed"] or c["created_at"] < state["started_at"]:
            continue
        state["processed"].append(c["id"])
        if c["user"]["login"] == bot.login:
            continue
        command = parse_command(c["body"])
        if not command or "/pull/" not in c["html_url"]:
            continue
        number = int(c["issue_url"].rsplit("/", 1)[1])
        log.info("PR #%s: %s from %s", number, command, c["user"]["login"])
        try:
            bot.handle(number, command, c["user"]["login"])
        except Exception as e:  # keep the loop alive
            log.exception("Command failed")
            try:
                gh.comment(number, f"Internal error while running `{command}`: {e}")
            except Exception:
                pass
    state["since"] = poll_start


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    gh = GitHub(cfg.token, cfg.repo)
    state = load_state(cfg.state_file)
    bot = Bot(gh, cfg, state, lambda: save_state(cfg.state_file, state))
    log.info("Watching %s as %s (ignoring comments before %s)", cfg.repo, bot.login, state["started_at"])
    try:
        while True:
            try:
                poll_once(gh, bot, state)
                save_state(cfg.state_file, state)
            except Exception:
                log.exception("Poll failed")
            time.sleep(cfg.poll_interval)
    except KeyboardInterrupt:
        log.info("Stopped.")


if __name__ == "__main__":
    main()
