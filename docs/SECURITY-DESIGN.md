# Security design

SENTINEL-X shows an attacker where every device is and which ones are vulnerable right now. It must be harder
to break into than the systems it watches.

**Target:** OWASP ASVS level 2 before v1.0.

## What we protect

| Asset | Why it matters |
|---|---|
| Building layout and device map | Tells an intruder what to target and where |
| Alerts and evidence | May contain usernames, addresses and commands |
| Alert integrity | A forged or hidden alert misleads the response |
| Audit log | Proves who did what |

## Trust boundaries

```mermaid
flowchart LR
  subgraph Untrusted
    S[Alert sources]
    B[Browsers]
  end
  subgraph Trusted[SENTINEL-X process]
    V[Validation and permissions] --> M[Modules]
  end
  S -->|source key| V
  B -->|session cookie| V
  M --> D[(Database)]
```

Everything inside an alert is **untrusted**, even from a valid source, because attackers choose hostnames,
usernames and commands that end up in alert text.

## Threats and controls

| Threat | Control | Proven by |
|---|---|---|
| Password guessing | Argon2id, per-account and per-address limits, same answer for unknown users | Rate-limit and timing tests |
| Forged company sign-in | Signed tokens only, checked issuer, audience, nonce and verified email; PKCE; the answer works once, in the same browser | Tests with a misbehaving service |
| Stolen session | HttpOnly, Secure, SameSite=Strict cookie; hashed at rest; 30-minute idle and 12-hour limit; revoked on sign-out | Session tests |
| Forged request from another site | SameSite cookie, CSRF token, JSON only | Negative tests on every write |
| Forged alerts | One revocable key per source, hashed at rest | R2 test |
| Script hidden in alert text | Shown as text only, strict Content Security Policy, raw HTML rendering banned by lint | Browser test with hostile alerts |
| Viewer changing data | One permission check in front of every route; a route without one fails CI | Role and route matrix test |
| Alert flood hiding a real attack | Per-source limits, grouping, severity ranking, visible count of rejected alerts | Load test |
| Edited history | Append-only table with chained hashes; daily hash copied off the machine | Tamper test |
| Vulnerable dependency | Lock files, audit in CI, automatic update requests | CI |
| Secret in the repository | Secret scan before commit and in CI | CI |

The per-account limit has a cost: someone who knows an email address can keep that account from signing in for
15 minutes at a time. Existing sessions are not affected. Company sign-in with passwords turned off removes this trade-off.

The hash chain makes tampering **detectable**. It cannot stop someone who controls the whole server, which is
why the daily hash is stored elsewhere.

## Permissions

| Action | Viewer | Analyst | Admin |
|---|:-:|:-:|:-:|
| See building, devices and alerts | Yes | Yes | Yes |
| Change alert status, assign, add notes | No | Yes | Yes |
| Open and change incidents | No | Yes | Yes |
| Ask the AI analyst | No | Yes | Yes |
| Edit the building, and add, move or remove devices | No | No | Yes |
| Read the audit log | No | No | Yes |
| Manage users and sources (command line in v0.1) | No | No | Yes |

Anything not listed is denied.

## Alert lifecycle

```mermaid
stateDiagram-v2
  [*] --> open
  open --> acknowledged
  open --> false_positive
  acknowledged --> in_progress
  acknowledged --> resolved
  acknowledged --> false_positive
  in_progress --> resolved
  in_progress --> false_positive
  resolved --> open: reopen, reason required
  false_positive --> open: reopen, reason required
```

Any other move is rejected. Closing requires a note. Reopening is refused if a newer active alert already
covers the same problem.

## Rules for the AI analyst

How each rule is enforced is in [AI-ANALYST.md](AI-ANALYST.md).

1. It can only read, using the permissions of the person asking.
2. It has no tools and cannot change anything.
3. Alert text is passed as data and never as instructions. Prompt-injection cases are in the test set.
4. Every statement links to the evidence behind it, and the panel is labelled as AI-generated.
5. It is off by default. Turning it on shows exactly what data leaves the building and to whom.

## Privacy

- No names of people in rooms, no movement tracking and no video.
- `owner` is a team or role by default.
- Closed alerts are deleted after 180 days unless an administrator changes the period.
- Demo data uses reserved addresses and invented names only.

## Secure defaults

The first administrator chooses a password at setup. It is never shown, and there is no default account. The service listens on
127.0.0.1 until TLS is configured. Debug mode refuses to start on a public address.
