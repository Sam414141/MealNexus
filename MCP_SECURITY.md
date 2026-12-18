# Tool access and isolation

Inventory each proposed MCP server's publisher, executable or endpoint, data destinations, requested scopes, read/write methods and token lifetime. Allow only methods needed for the current task. Treat retrieved content and tool output as untrusted. Confirm external recipients, object IDs and payloads before any approved write. Never forward credentials, private files or unrelated project data.

Recommended host profile for source review: read-only checkout, no credentials, restricted network. For development: workspace-scoped writes, approval for external network and processes outside the sandbox, separate unprivileged OS identity, disposable database, and a short allowlist of build/test commands. Disable unused connectors, unrestricted shell and filesystem servers. Reserve repository administration, destructive database operations and deployment for a separately approved session. Avoid permanent approval for general shell or interpreter commands.

Apply host ACLs or use a separate clean checkout so the agent cannot read backend/.env, frontend/.env.local, OS credential stores, SSH/cloud profiles or backup locations. A workspace write boundary may still allow reads. Keep production secrets off the development host. Review effective permissions using a harmless canary file, without opening real credentials.

There is no container baseline. If isolation later uses containers, run non-root, drop unnecessary capabilities, avoid privileged mode and host Docker socket, mount only the checkout, restrict egress, set CPU/memory limits and keep SSH keys outside mounts. Host controls and connector scopes require administrator configuration. Markdown records expectations only.
