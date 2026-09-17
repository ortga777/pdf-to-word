# Security Policy

**Project:** PDF to Word  
**Owner:** FLÁVIO SEBASTIÃO  
**Repository:** Private / Proprietary

## Reporting a vulnerability

Do not publish suspected security vulnerabilities, credentials, private URLs,
user documents, or exploit details in public issue trackers.

For a private repository, security reports should be handled through a private
channel controlled by the project owner.

## Current protections

- PDF extension validation
- 20 MB upload limit
- randomized temporary processing workspace
- sanitized output filename
- temporary document processing
- cleanup after conversion
- no intentional permanent document storage in V1

## Production hardening

Before exposing the service to significant public traffic, implement or verify:

- HTTPS
- magic-byte/file-signature validation
- rate limiting
- request-size limits at the reverse proxy
- conversion timeout
- CPU and memory limits
- worker isolation
- dependency vulnerability monitoring
- secure secret management
- structured monitoring without document contents
- abuse detection
- regular backups of configuration and source
- restricted server permissions

## Intellectual property

Copyright © 2026 FLÁVIO SEBASTIÃO. All rights reserved.

The proprietary status of this project does not change the separate licensing
terms applicable to third-party dependencies.
