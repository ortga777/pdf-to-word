# Deployment

## Docker

The application listens on the `PORT` environment variable and defaults to
port `8000`.

Build:

```bash
docker build -t pdf-to-word .
```

Run:

```bash
docker run --rm -p 8000:8000 pdf-to-word
```

## Hyperlift

Configure the deployment as a Docker/container application using the project's
Dockerfile.

Recommended production settings:

- private GitHub repository access
- production secrets configured in the platform
- HTTPS
- health check: `/health`
- application port: `8000` unless the platform supplies `PORT`
- resource limits
- conversion timeout
- logs that do not contain document contents

Exact platform settings should follow the current Hyperlift documentation.

## Production checklist

- [ ] GitHub repository is private
- [ ] no secrets committed
- [ ] HTTPS enabled
- [ ] health check configured
- [ ] resource limits configured
- [ ] rate limiting enabled
- [ ] file-signature validation implemented
- [ ] dependencies updated
- [ ] monitoring configured
