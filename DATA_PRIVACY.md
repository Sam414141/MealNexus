# Personal and sensitive data

Collect only fields needed for an approved feature. Treat customer identities, contact details, addresses, meal attendance, account identifiers and support records as sensitive if introduced. Confirm purpose, access roles, retention period and deletion owner before collection. Keep provisional policy decisions open.

Use synthetic examples for development, screenshots, tests and agent context. Mask identifiers and remove free-text details before sharing diagnostics. Avoid importing customer exports or production database dumps into development. Store necessary operational data with restricted access and encryption appropriate to its environment.

Log outcomes, status codes and correlation identifiers where needed. Exclude credentials, tokens, request bodies, connection URLs and personal records. Agree retention and deletion periods for records, backups and diagnostics before rollout, and document exceptions and authorized access. For exposure follow [incident response](INCIDENT_RESPONSE.md).
