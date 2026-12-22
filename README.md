# harbor (Render Singapore entry)

No secrets in this repo. Set env vars on Render:
- `UUID` — VLESS user UUID (reuse the existing node UUID)
- `FEED_TOKEN` — subscription path token (reuse the existing feed token)

Deploy: Render Dashboard -> New -> Web Service -> Public Git repository -> paste this repo URL
(or Blueprint with render.yaml). Region: Singapore. Plan: Free.
Subscription after deploy: `https://<service>.onrender.com/feed-<FEED_TOKEN>`
