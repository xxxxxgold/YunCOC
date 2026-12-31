# Security Policy / 安全策略

## Supported Versions / 支持版本

| Branch / Version | Supported |
|---|---|
| `main` (latest stable) | ✅ Yes |
| `dev` (experimental) | ⚠️ Best-effort |
| Older local snapshots | ❌ No |

## Reporting a Vulnerability / 漏洞报告

If you discover a security issue (for example, command injection in ADB/PowerShell helpers, unsafe file extraction in updater/packaging code, or unintended credential exposure), please report it privately via **GitHub Security Advisories** on this repository rather than opening a public issue:

- Go to **Security → Advisories → Report a vulnerability** on `xxxxxgold/YunCOC`.

If the issue originates in upstream [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM), please coordinate disclosure with the upstream maintainers as well.

## User Privacy & Local Secrets / 隐私与本地敏感文件

When reporting bugs or sharing logs, **never upload or commit**:

- `farmbot.toml` (may contain Discord webhook URLs or local host settings)
- `profiles/`, `screens/`, `templates/redact/` (player names, village tags, Clan Castle screenshots)
- `attacks.csv`, `commander.jsonl`, `web-devices.json`, `logs/farmbot.log` (without redacting account names/tags)

These paths are ignored by default in `.gitignore`.
