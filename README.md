# Label-driven release workflow

Approvals are simulated with PR labels: `Dev approval`, `QA approval`, `PM approval`.
Commands are PR comments. Everything runs as GitHub Actions in this repository.

| Step | Who | Action |
|---|---|---|
| 1 | Dev | Open PR1 (feature branch into `main`); add label `Dev approval` |
| 2 | Dev | Comment `/proceed qa`: runs unit tests, checks Dev approval, opens and merges PR2 into `staging`, deploys to QA, notifies stakeholders for UAT |
| 3 | QA / PM | Test on QA; add labels `QA approval` and `PM approval` |
| 4 | Dev | Comment `/proceed prod`: checks the PR head equals the version deployed to QA and that all three labels exist, merges PR1 into `main`, deploys to PROD |
| – | Dev | Comment `/rollback` on a merged PR: reverts it on `main` and redeploys PROD |

New commits on PR1 remove all approval labels.

## One-time setup
1. Create the `staging` branch from `main`.
2. Run the "Setup labels" workflow (Actions tab).
3. Settings > Actions > General > Workflow permissions: "Read and write", and enable "Allow GitHub Actions to create and approve pull requests".
4. Create environments `qa` and `prod` (optional protection rules).
5. Replace `scripts/test.sh` with the real unit tests.
