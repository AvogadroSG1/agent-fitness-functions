# Issue tracker adapter

## Conventions

Beads is the work tracker of record. Run `bd prime` for current CLI guidance; use `bd create` to create issues, `bd show <id>` to read, `bd update <id>` to update, and `bd close <id> --reason "Completed"` to close. Put Given/When/Then acceptance criteria in `--acceptance`. Use `--parent <epic-id>` for children and `bd dep add <blocked-id> <blocker-id>` for blocking edges. Find unblocked work with `bd ready` and claim it atomically with `bd update <id> --claim`. Sync durable changes with `bd dolt push` when authorized.

## Publish a spec

Create an epic using `bd create` with the spec in its description and the skill's `ready-for-agent` label; retain the returned ID.

## Fetch an issue

Use `bd show <id>` to read the full issue and comments; inspect related issues as needed.

## Publish tickets

Create each Work Item with `bd create --parent <epic-id> --acceptance "Given ... When ... Then ..."`, applying `ready-for-agent` as directed by the skill. Create blockers first and add each native dependency with `bd dep add <blocked-id> <blocker-id>`.

## Pull requests

Beads tracks issues; GitHub hosts code and pull requests. A PR is not a separate triage item.

## Wayfinding operations

Create a map as an epic labeled `wayfinder:map`. Create its child decision tickets using `--parent <map-id>` and label each `wayfinder:<type>`. Add blocking edges with `bd dep add <blocked-id> <blocker-id>`. Find the frontier with `bd ready --parent <map-id> --unassigned --json` and claim a ticket with `bd update <id> --claim`. Resolve decisions and close them with `bd close <id> --reason "Resolved: ..."`; close out-of-scope decisions with a reason explaining why.

## Execution Handoff

When a map reaches its destination, offer `/to-spec` → `/to-tickets`. Once an Execution Epic and its child Work Items are published, explicitly ask the user before applying `kandev:ready` to the epic. For a standalone parentless Work Item, ensure Given/When/Then `--acceptance` is present and explicitly ask before applying `kandev:ready`. Never dispatch a map or child Work Item as a root. The skills' automatic `ready-for-agent` label is distinct and is not authorization to dispatch.
