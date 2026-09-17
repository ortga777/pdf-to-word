# Security Design

## Current

The application limits file size, validates PDF extensions, creates randomized
temporary workspaces, sanitizes output filenames, and removes temporary files.

## Important next hardening steps

### File validation

Move from extension/MIME checks toward file-signature validation.

### Resource control

Add CPU, memory and conversion-time limits to reduce abuse and denial-of-service
risk.

### Rate limiting

Introduce per-IP or authenticated-user limits before opening the service to
large public traffic.

### Isolation

For higher-risk public deployments, run conversion workers in isolated
containers or sandboxed workers.

### Secrets

Secrets must be supplied through the deployment environment or secret manager,
never committed to Git.

### Privacy

Do not put document contents, extracted text, filenames containing sensitive
information, or generated files into application logs unless there is a
specific, documented need.

## Intellectual property

Copyright © 2026 FLÁVIO SEBASTIÃO. All rights reserved.
