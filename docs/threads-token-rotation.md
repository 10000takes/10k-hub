# Automatic Threads token renewal

The `Refresh Threads access tokens` GitHub Actions workflow renews all six
long-lived Threads user tokens every Monday at 7:17 a.m. America/Chicago. It
uses Meta's `th_refresh_token` endpoint, checks that each renewed token belongs
to the expected Threads account, and replaces only that account's repository
secret. Token values are never printed or committed. A failed account is
reported as a failed workflow run; successful accounts can still be renewed.

Meta's [Threads API documentation](https://www.postman.com/meta/threads/documentation/dht3nzz/threads-api)
requires a still-valid long-lived token for refresh. A token that has already
expired must first be reauthorized with `threads_setup.py exchange` and saved
as its existing GitHub Actions secret.

## One-time setup

1. Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new)
   owned by a repository administrator. Limit its repository access to
   `10000takes/10k-hub` and grant **Repository permissions → Secrets → Read
   and write**. No Contents or Actions write permission is needed. Choose the
   longest expiration allowed by your GitHub account or organization policy,
   and record a reminder before it expires. GitHub's
   [permission reference](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens)
   lists Secrets write for updating repository Actions secrets.
2. Add that token under **Settings → Secrets and variables → Actions → Secrets**
   as `THREADS_SECRET_ROTATION_TOKEN`. Do not replace any Threads account secret
   with this GitHub token.
3. In **Actions → Refresh Threads access tokens → Run workflow**, leave
   **check_only** selected and run it. Confirm all six accounts are verified.
   This checks the token identities and that the GitHub credential can read
   the secret encryption key, without rotating a token. GitHub Secrets write
   access is confirmed by the first actual rotation. If the check fails, keep
   automatic refresh disabled and inspect the named account or GitHub error.
4. In **Settings → Secrets and variables → Actions → Variables**, set
   `THREADS_AUTO_REFRESH_ENABLED` to `true`. Scheduled runs are skipped until
   this variable is set. The next Monday run will rotate the tokens. Check that
   the run reports six renewed accounts and that a later **Collect follower
   counts** run succeeds.

## Operations

- The workflow's manual **check_only** mode verifies access without consuming
  or replacing the tokens. Uncheck it to rotate immediately, provided the
  current long-lived tokens are at least 24 hours old.
- `THREADS_AUTO_REFRESH_ENABLED=false` pauses scheduled rotation. It does not
  affect follower collection.
- A token cannot be refreshed after it expires or is revoked. Reauthorize that
  account, replace its `THREADS_ACCESS_TOKEN_*` secret, and rerun **check_only**.
- If `THREADS_SECRET_ROTATION_TOKEN` expires, replace that GitHub secret before
  the next Monday run. The workflow will fail visibly if it cannot access
  repository secrets.
