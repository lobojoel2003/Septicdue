# Security policy

## Supported versions

| Version | Security fixes |
|---|---|
| 1.x (latest minor) | Yes |
| Older | Upgrade to the latest 1.x |

## Reporting a vulnerability

Please **do not** open a public issue. Use GitHub's
[private vulnerability reporting](https://github.com/lobojoel2003/Septicdue/security/advisories/new)
with a description, steps to reproduce and the version (`/version.json`).
You'll get an acknowledgement within a few days and a fix or mitigation plan
as soon as the problem is confirmed.

## What Septicdue does to protect data

- Role-based access: county staff, provider staff (limited to their own
  reports), and homeowners only through signed links that show no contact
  details.
- Photos and documents are served only through access-checked views.
- Strict Content Security Policy with no inline code, `Permissions-Policy`,
  clickjacking protection, secure cookies and HSTS in production.
- Uploaded photos are re-encoded and stripped of metadata.
- The inbound SMS webhook requires a secret in its URL.
- The container runs as an unprivileged user.
