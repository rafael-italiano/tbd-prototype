import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    token: str
    repo: str
    main_branch: str = "main"
    staging_branch: str = "staging"
    poll_interval: int = 15
    state_file: str = ".release_bot_state.json"

    @classmethod
    def from_env(cls) -> "Config":
        token = os.environ.get("GITHUB_TOKEN", "")
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        if not token or "/" not in repo:
            raise SystemExit("GITHUB_TOKEN and GITHUB_REPOSITORY (owner/repo) are required.")
        return cls(
            token=token,
            repo=repo,
            main_branch=os.environ.get("MAIN_BRANCH", "main"),
            staging_branch=os.environ.get("STAGING_BRANCH", "staging"),
            poll_interval=int(os.environ.get("POLL_INTERVAL_SECONDS", "15")),
            state_file=os.environ.get("STATE_FILE", ".release_bot_state.json"),
        )
