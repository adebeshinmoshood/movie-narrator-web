# Movie Narrator Vercel frontend deployment

This project has a long-running FastAPI video-processing backend. Deploy only the React/Vite frontend to Vercel; keep FastAPI, its persistent `output/` directory, task checkpoints, OAuth token store, and worker process on a persistent server/container. Vercel Functions are not the video worker.

## Vercel project settings
- Root Directory: `webui`
- Framework: Vite
- Install Command: `npm ci`
- Build Command: `npm run build`
- Output Directory: `dist`
- Environment variables: `VITE_API_BASE_URL=https://YOUR-BACKEND-DOMAIN` and `VITE_WS_BASE_URL=wss://YOUR-BACKEND-DOMAIN`

The backend must allow the exact Vercel origin in `MN_CORS_ORIGINS` and support HTTPS WebSockets. Do not put provider secrets in `VITE_*` variables; Vite embeds those values into browser assets.

## Direct Publish backend settings
Set `MN_PUBLIC_BASE_URL` to the public HTTPS backend URL. The `MN_PUBLISH_ACTION_KEY` is an additional 32+ character random key entered in the Direct Publish screen; it protects upload and creator-info actions on the unauthenticated backend. Configure YouTube OAuth Web application redirect URI as `https://YOUR-BACKEND-DOMAIN/api/publishing/oauth/youtube/callback`, and TikTok redirect URI as `https://YOUR-BACKEND-DOMAIN/api/publishing/oauth/tiktok/callback`. Set `MN_YOUTUBE_CLIENT_ID`, `MN_YOUTUBE_CLIENT_SECRET`, `MN_TIKTOK_CLIENT_KEY`, `MN_TIKTOK_CLIENT_SECRET`, `MN_PUBLISH_TOKEN_KEY`, and `MN_PUBLISH_STATE_SECRET`, and `MN_PUBLISH_ACTION_KEY` on the backend only. Generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`; generate both `MN_PUBLISH_STATE_SECRET` and `MN_PUBLISH_ACTION_KEY` with cryptographically secure random generators (32+ characters each). Preserve the token file and its encryption key across backend restarts.

YouTube requires the YouTube Data API and an authorized OAuth client with upload scope. TikTok requires an approved Content Posting API app with Direct Post and the `video.publish` scope. TikTok app audit status can restrict posts to private visibility.
