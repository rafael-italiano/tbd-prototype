# Label-driven release bot

A local Python bot that watches PR comments in this repository and runs the release workflow.
Approvals are simulated with PR labels: `Dev approval`, `QA approval`, `PM approval`.
Deployments are simulated by the GitHub Actions workflow `.github/workflows/deploy.yml`.

| Step | Who | Action |
|---|---|---|
| 1 | Dev | Open PR1 (feature branch into `main`); add label `Dev approval` |
| 2 | Dev | Comment `/proceed qa`: bot runs `scripts/test.sh`, checks Dev approval, opens and merges PR2 into `staging`, triggers the QA deploy, which notifies stakeholders for UAT |
| 3 | QA / PM | Test on QA; add labels `QA approval` and `PM approval` |
| 4 | Dev | Comment `/proceed prod`: bot checks the PR head equals the version deployed to QA and that all three labels exist, merges PR1 into `main`, triggers the PROD deploy |
| – | Dev | Comment `/rollback` on a merged PR: bot reverts it on `main` and redeploys PROD |

Only users with write access can run commands. New commits on a PR remove its approval labels
(`reset-approvals.yml`). The bot polls GitHub, so no public URL or tunnel is needed.

## One-time setup
1. Push this repo to GitHub; create the `staging` branch from `main`.
2. Run the "Setup labels" workflow (Actions tab). Create environments `qa` and `prod`.
3. Create a fine-grained personal access token for this repository with read/write on
   Contents, Pull requests, Issues and Actions. Use a dedicated bot account if you want
   the bot's comments to be distinguishable from yours; the bot ignores its own comments.
4. Configure and run:

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # fill in GITHUB_TOKEN
set -a; source .env; set +a
.venv/bin/python -m release_bot.main
```

The bot ignores comments created before it first started. State is kept in `.release_bot_state.json`.
Replace `scripts/test.sh` with the real unit tests. Run the bot's own tests with `.venv/bin/pytest`.
