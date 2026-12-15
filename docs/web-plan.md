# Web dashboard — design & batch log

`skillshuttle web` serves a single-page dark dashboard on 127.0.0.1.
This file records the design decisions and the batch plan, so the
dashboard's "why" survives in the repo instead of a session transcript.

## 1. Batch 1 — read-only dashboard (v1.3.0)

Skill × product status matrix, conflict attention box, per-skill audit
scores, SSE live refresh (`/api/stream`, reusing watch's snapshot diff),
dark theme, loopback bind only.

## 2. Batch 2 — writes via a per-launch token (v1.3.0)

sync / adopt / remove, each POST gated by a 128-bit token printed in the
startup URL (header `X-Skillshuttle-Token`), double confirmation
(`confirm` must repeat the skill name or `"all"`), a write audit log, and
`--read-only` to disable the write routes entirely.

## 3. Security model

- **Loopback bind** — the server only listens on 127.0.0.1.
- **Host/Origin guard** — requests whose `Host` (or `Origin`) header does
  not name the loopback server get 403. A DNS-rebinding page therefore
  cannot read the status matrix or audit scores; writes were already
  token-gated because cross-origin requests cannot attach the custom
  header. (Added after batch 2 — see CHANGELOG Unreleased.)
- **Constant-time token compare** — `secrets.compare_digest` over encoded
  bytes; odd header values are a 403, never a 500.
- **Write audit log** — `%LOCALAPPDATA%\skillshuttle\gui-actions.log`,
  one line per write. Deliberate deviation from the batch-2 plan draft:
  it lives in the tool-state dir, NOT the central repo — a growing file
  under the central tree would pollute watch's central snapshot and fire
  a fake change event on every write.

## 4. Batch 3 — depth views (read-only, no new write routes)

1. **Audit detail inline** — the score chip becomes clickable; opens a
   modal with verdict, summary buckets and the full findings list
   (severity / category / message / file:line) from the existing
   `GET /api/audit/<skill>`. No API change.
2. **Product drill-down** — the product columns get real (clickable)
   headers; clicking one opens a modal with that product's skills sorted
   conflicts-first, including the conflict reason and the link method.
   Pure frontend: the matrix payload already carries every cell.
   This also fixes the batch-1 gap where 14 product columns had no
   per-column header.
3. **Skills-switch view** — new `GET /api/settings`: for products
   declaring `settings_mode == "skills-switch"` (WorkBuddy, CodeBuddy),
   read the top-level `"skills": {name: bool}` map of their
   `settings.json`. A locked (IDE running) or missing file surfaces as
   `error: "locked" | "missing"` instead of failing the payload.
   Surfaced as a switches strip under the toolbar and as on/off chips in
   the product drill-down modal. Read-only on purpose: toggling a single
   switch is a settings.json write with per-product locking semantics —
   `skillshuttle sync` already owns that path and its backup/locked
   handling; the dashboard should not grow a second writer until there is
   a use case the CLI cannot serve.

## 5. Non-goals

- No remote access, no auth beyond the loopback token, no multi-user.
- No new write routes in batch 3 (see 4.3).
