# NCAA Tournament refresh Worker

This Worker starts the GitHub Action that rebuilds `tournament-tracker/data/latest.json`. It holds the GitHub token. The page never sees that token.

The Action is the authority for the 24-hour limit. The Worker’s KV timestamp is only a first filter.

## What Jared needs to do

Do not paste the GitHub token or any other secret into chat.

1. Create a free Cloudflare account at https://dash.cloudflare.com/sign-up if you do not already have one.
2. On GitHub, open Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token.
3. Name it `ncaa-tournament-refresh`. Set the expiration to **December 31, 2027**.
4. Resource owner: `jared-holsing`. Repository access: only `jared-holsing/jared-holsing`.
5. Permissions: Actions → Read and write. Leave every other permission at No access. Metadata stays Read, which GitHub requires.
6. Generate the token and keep it on your machine. Do not paste it into chat.
7. In this repository’s `worker` folder, run `npx wrangler login`, then `npx wrangler kv namespace create REFRESH_KV`.
8. Put the namespace id from that command into `worker/wrangler.toml` in place of `REPLACE_WITH_KV_NAMESPACE_ID`.
9. Run `npx wrangler secret put GITHUB_DISPATCH_TOKEN` and paste the token only into that prompt.
10. Run `npx wrangler deploy`.
11. Send the public Worker URL, which looks like `https://ncaa-tournament-refresh.<your-subdomain>.workers.dev`. That URL is not a secret.

The refresh Action must be on `main` before the Worker can start it. The live site publishes from `main`.

The token expires on December 31, 2027. After that date the weekly timer and visitor refresh will stop until a new token is saved as `GITHUB_DISPATCH_TOKEN`.
