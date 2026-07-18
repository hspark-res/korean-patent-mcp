# Local Security Notes

## Installation

- Upstream: `https://github.com/Tech-curator/korean-patent-mcp`
- Reviewed commit: `6fff5ddb8da9e8e890496b7cd8bda4211a95d302`
- Transport: local MCP `stdio` only
- Codex MCP name: `korean-patent`

## Local hardening

- Forced the KIPRIS Plus API base URL from HTTP to HTTPS.
- Disabled redirect following so an HTTPS request cannot silently downgrade to HTTP.
- Replaced `xml.etree.ElementTree` with `defusedxml.ElementTree`.
- Added a 10 MiB API response limit.
- Removed Smithery request configuration, public HTTP mode, wildcard CORS, disabled DNS-rebinding protection, and `0.0.0.0` listener.
- Removed automatic `.env` loading from the application code.
- Sanitized non-200 API errors so the API key in the query string is not included in MCP error output.
- Upgraded and locked dependencies. `pip-audit` reported no known vulnerabilities after hardening.
- `bandit` reported no static-analysis findings after hardening.
- Added a Lustre-compatible file response cache and atomic monthly request slots.
- The default local budget is 950 network requests per KST month; cache hits do not consume it.
- Each retry and failed network attempt is counted conservatively.

## API key

The server reads `KIPRIS_API_KEY` only from its process environment. Do not put the key in this repository or a project `.env` file. Restart Codex after adding the variable to the environment that launches Codex.

`KIPRIS_MONTHLY_BUDGET` can lower the local monthly budget from its default of 950. Values above 1000 are rejected.

## Residual risks

- The upstream project is beta software with one visible contributor and no release artifacts.
- KIPRIS requires the API key as an HTTPS query parameter. KIPRIS infrastructure can therefore observe it in server-side request logs.
- The local counter cannot see calls made by other programs using the same KIPRIS account.
- The implemented tools are limited to applicant-name search, application-number detail lookup, and citing-patent lookup.
- Do not pull upstream updates over the local changes without repeating source review, dependency audit, and MCP tests.
