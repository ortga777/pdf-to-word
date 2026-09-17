# Operations

## Health

Use:

```text
GET /health
```

Expected response:

```json
{
  "status": "ok",
  "service": "pdf-to-word",
  "version": "1.1.0"
}
```

## Operational principles

- Do not log PDF contents.
- Do not log DOCX contents.
- Avoid storing uploaded documents permanently.
- Monitor conversion errors and latency.
- Keep infrastructure credentials outside Git.
- Patch dependencies regularly.

## Incident response

If suspicious activity is detected:

1. Preserve relevant metadata and logs without collecting document contents.
2. Restrict or disable the affected endpoint if necessary.
3. Rotate compromised credentials.
4. Patch the affected dependency or application component.
5. Review access logs.
6. Document the incident and corrective action.
