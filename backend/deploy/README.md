# Public hosting

The app can run on a Linux Python/container host. The frontend, authentication and API are served by Django on one origin. The Node development server is not required in production.

`Dockerfile` includes Python, the PostgreSQL driver, FFmpeg and the application dependencies. `compose.yaml` runs the web app, Redis and one Celery worker. Web and worker share a persistent recordings volume; Redis has a persistent volume as well. Uploaded media is served only through authenticated API endpoints. Static assets are served by WhiteNoise after collectstatic.

1. Copy `deploy/production.env.example` to `deploy/production.env` on the host and provide production values through its secrets manager or that untracked file.
2. Set the actual host and HTTPS origin. Use a fresh application secret. Keep the database URL private.
3. Configure the host's HTTPS reverse proxy to forward to `127.0.0.1:8000`, support WebSocket upgrades and accept the configured video upload size. Only enable `DJANGO_TRUST_PROXY` when that proxy overwrites the forwarded protocol header.
4. Run `docker compose --env-file deploy/production.env up --build -d`. Startup applies migrations and collects static assets.
5. Verify registration, login/logout, private upload/playback, reports and deletion over the final HTTPS URL. Set up backups for the database and recordings volume.

For container platforms that provide their own ingress and persistent disks, configure a web service and worker from the same image, a managed Redis service, and a shared private recordings store. The web startup honors `PORT`. The filesystem storage in this version requires a volume shared by web and worker; separate instance-local disks will not work. Supabase Storage integration is not yet implemented.

No public deployment has been made yet. Hosting account access and a destination are required. Computer-vision models remain unconfigured, so deploying does not enable validated AI measurements. This package has not been container-tested on this Windows workspace.
