# Product plan

**Status:** M0 to M3 done, M4 done except the outside review · **Replaces:** the eight documents in
[archive/vision-2026-07](archive/vision-2026-07/README.md) as the working plan

## Vision

> Security operations should feel like exploring a place, not reading a report.

An alert normally names a hostname or an IP address. Someone then has to work out where that machine is,
who uses it and what else is nearby. SENTINEL-X answers the first question at a glance: **the room lights up.**

## Why the plan changed

The original design describes a complete enterprise platform for a team of eight over sixteen sprints. The
thinking is kept. The delivery is not realistic for one developer, so this plan builds the smallest version
that proves the idea and grows only when a real need appears.

| | Original V1 | This plan, v0.1 |
|---|---|---|
| Team | 8 people | 1 developer |
| Data model | 47 entities | 8 tables |
| Services to run | PostgreSQL, TimescaleDB, Redis, Celery, RabbitMQ, Grafana stack | 1 process, 1 database file |
| Roles | 10 | 3 |
| First usable demo | End of sprint 5 | Milestone 1 |

## Who it is for

| User | Question they need answered | How v0.1 answers it |
|---|---|---|
| Security analyst | What is wrong, where, and what do I do first? | Rooms coloured by worst active alert, plus a ranked list |
| Site or IT engineer | Which physical machine do I go to? | Floor, room and device in every alert |
| Manager | Is the building healthy right now? | One screen, readable without training |

## The core loop

Everything in v0.1 serves these five steps. A feature that does not is out of scope.

1. A source sends an alert.
2. SENTINEL-X matches it to a device, and the device to a room.
3. The room changes colour on every open screen.
4. The analyst opens the room, sees the device and the evidence, and takes ownership.
5. The analyst resolves it, and the room returns to normal.

## Requirements for v0.1

Every requirement has an acceptance test with the same ID. The milestone is finished when all of them pass
automatically.

| ID | The system shall | Accepted when |
|---|---|---|
| R1 | Show a building with floors, rooms and devices in 3D | The sample office (2 floors, 8 rooms, 10 devices) loads from the database |
| R2 | Accept alerts from an authenticated source | A valid key gets 202; a missing or wrong key gets 401 and stores nothing |
| R3 | Accept a repeated delivery safely | Sending the same `external_id` twice leaves one alert |
| R4 | Group repeats of an active alert | Ten matching alerts show as one with a count of 10 |
| R5 | Colour a room by its worst active alert | Critical beats high; the colour clears when the last alert closes |
| R6 | Update open screens without a refresh | A second browser shows the change within the latency target |
| R7 | Never lose an alert it cannot place | An alert for an unknown device appears under **Unplaced** |
| R8 | Move alerts through a fixed lifecycle | Every illegal move is rejected with 409 |
| R9 | Record who changed what | Each change has an audit entry that cannot be edited or deleted |
| R10 | Restrict actions by role | A viewer gets 403 on every write |
| R11 | Work without 3D | Every task can be done from the list with a keyboard only |
| R12 | Show when its data is stale | The page shows a warning within 10 s of losing the server |
| R13 | Provide a demo mode | One click loads the sample office and plays a scripted intrusion |

## Quality targets

Measured in CI or by a repeatable script, never estimated.

| ID | Quality | Target | Measured on |
|---|---|---|---|
| Q1 | Alert accepted to room changed | under 1 s, 95th percentile | 5 browsers, 100 alerts a minute |
| Q2 | API response | under 200 ms, 95th percentile | 500 devices, 50,000 stored alerts |
| Q3 | Burst handling | 1,000 alerts in 10 s, none lost | Load script |
| Q4 | 3D frame rate | 60 fps target, 30 fps minimum | 500 devices, integrated laptop graphics |
| Q5 | First useful view | under 3 s | Production build, 10 Mbit/s |
| Q6 | Recovery | Restored from backup in under 5 minutes | Scripted restore test |
| Q7 | Accessibility | WCAG 2.2 AA outside the 3D canvas | Automated checks and a keyboard walkthrough |
| Q8 | Test coverage | 85% overall, 100% of lifecycle and permission rules | CI |

**Now:** Q1 to Q3, Q6 and Q8 pass in CI. Q7 passes automated checks and a keyboard test. Q4 and Q5 are still to be measured on a
real laptop and a limited connection.

## Milestones

Effort is a planning estimate in full working days for one developer. Replace it with real figures after M1.

| Milestone | Delivers | Exit condition | Effort |
|---|---|---|---|
| **M0 Foundation** | Tooling, CI, migrations, sign-in, health checks | A pull request runs every quality gate | 3 days |
| **M1 Core loop, v0.1** | R1 to R13 | All acceptance tests pass, demo recorded | 15 days |
| **M2 Real alerts, v0.2** | Wazuh connector, incidents, asset import from CSV | A real Wazuh alert lights the right room | 12 days |
| **M3 AI analyst, v0.3** | Plain-language explanation with cited evidence | Passes the evaluation set, including prompt-injection cases | 10 days |
| **M4 Production, v1.0** | PostgreSQL, single sign-on, building editor, hardening | Independent security review, restore drill, upgrade test | 20 days |

### What is left before calling it 1.0

| Open | Why it is still open |
|---|---|
| Independent security review | It must be done by someone who did not build it |
| 3D frame rate on an ordinary laptop (Q4) | Needs a real graphics chip, which CI does not have |
| First load on a 10 Mbit/s connection (Q5) | Not measured yet |
| The question from the risk list: is 3D faster than a list? | Needs five people and a stopwatch |
| Company sign-in with a real provider | Tested against a stand-in only |
| AI analyst with a hosted model | Tested against a stand-in. The free local model is tested for real |
| More than one copy at a time | Live events are in memory. Wait until one copy is not enough |

### Later, only with evidence of need

Live ESP32 sensors, multiple sites, network topology, vulnerability scanning, threat-intelligence feeds,
timeline replay, reports, plugins. The archive holds the design thinking for each.

### Out of scope

- **Automatic response.** SENTINEL-X does not isolate devices or change networks.
- **Tracking people.** No identity-linked occupancy, and no camera footage.
- **Replacing a SIEM.** It receives alerts and does not store raw logs.

## Risks

| Risk | Likelihood | Impact | Response |
|---|---|---|---|
| Scope grows again | High | High | New ideas go to **Later**. Changing v0.1 scope needs an ADR |
| 3D looks good but does not help | Medium | High | After M1, time five people finding the affected device in 3D and in the list. If 3D is not faster, redesign it |
| Devices are not mapped to rooms | High | High | **Unplaced** list from day one, CSV import in M2, building editor in M4 |
| Slow on ordinary laptops | Medium | Medium | Instanced devices and one floor in detail at a time, enforced by Q4 |
| Weakness in the product itself | Medium | High | [Security design](SECURITY-DESIGN.md), dependency audit, review before v1.0 |
| Name conflicts with existing products | Medium | Medium | Fine for a personal project. Do a trademark search before any commercial use |

## Definition of done

A change is done when its acceptance test passes in CI, the contract and docs match the behaviour, new
permissions are covered by a negative test, no quality target regresses, and it works in demo mode.
