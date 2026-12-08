# Feishu notifications Specification

## Purpose

Provides opt-in sustained alert webhook delivery and whitelisted group availability queries with strict privacy redaction.

## ADDED Requirements

### Requirement: Sustained alert delivery and fail-fast offline configuration

Feishu webhook and bot channels SHALL default to disabled, SHALL read publication lists solely from owner-only offline JSON configuration validated at startup (fail-fast on invalid entries or permissions), and SHALL send sustained alerts only after repeated observations pass configured thresholds.

#### Scenario: Invalid publication config at startup
- **WHEN** the configured Feishu JSON file contains duplicate labels within a group or loose file permissions
- **THEN** Wattline fails startup explicitly without sending notifications

### Requirement: Scoped group registration reply with derived redacted labels

Whitelisted group `@` queries SHALL return only real-time derived redacted labels (`已登记`, `共享`, `未登记`) plus observation timestamp for published machines, SHALL never disclose person names, assignee counts, schedule spans, task notes, SSH sessions, or internal addresses, and SHALL return an identical not-found message for unpublished and nonexistent labels.

#### Scenario: Multi-person machine queried in group chat
- **WHEN** a whitelisted group member `@` mentions the bot for a published machine assigned to three people
- **THEN** the reply reports `已登记` without listing names, headcount, wattage, or schedule history
