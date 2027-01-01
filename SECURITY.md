# Security Policy

## Scope

`run-budget` is a local library and CLI. It executes the commands found in a
plan file the caller supplies. Treat a plan file as code: anyone who can edit the
plan can run commands as the user running the tool.

## No secrets in the project

The project ships no credentials and performs no network access. Do not add
defaults that embed keys or tokens.

## Reporting

Open a private issue or contact the maintainer directly with a reproduction.
Include the plan and the report JSON. Please do not include real credentials in
a report.

## Support policy

The current line only. Stdlib-only means no dependency CVEs to chase.