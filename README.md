# harbor (Render Singapore entry)

No secrets in this repo. Set env vars on Render:
- `UUID` — VLESS user UUID (reuse the existing node UUID)
- `FEED_TOKEN` — subscription path token (reuse the existing feed token)
- `PUBLIC_HOST` — public domain of this service, required on platforms that
  don't inject one (Render does via `RENDER_EXTERNAL_HOSTNAME`; Hoskes does
  not — set e.g. `PUBLIC_HOST=render-harbor.cloud.hoskes.com`, otherwise
  subscription links are generated with `localhost` and won't connect)

Deploy: Render Dashboard -> New -> Web Service -> Public Git repository -> paste this repo URL
(or Blueprint with render.yaml). Region: Singapore. Plan: Free.
Subscription after deploy: `https://<service>.onrender.com/feed-<FEED_TOKEN>`
