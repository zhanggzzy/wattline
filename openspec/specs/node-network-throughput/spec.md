# node-network-throughput Specification

## Purpose

Give the operator direct evidence of current ingress and egress on a monitored Linux host without implying physical link utilization.

## Requirements

### Requirement: Current throughput on verified Linux host interfaces

A Linux host with system monitoring enabled SHALL show receive and transmit throughput per observed non-loopback interface, with units and the interval between two eligible samples of the same source and boot. The view SHALL identify this as observed throughput, not utilization, and SHALL NOT add stacked interfaces together.

#### Scenario: Eligible consecutive samples
- **WHEN** fresh same-source observations of the same boot and interface set have progressing time and non-decreasing byte counts
- **THEN** rates are calculated independently by direction for each interface, including genuine zero rates, with the elapsed sampling interval

#### Scenario: Ineligible samples
- **WHEN** samples are absent, initial, interrupted, stale, from different boots or interface sets, have reset counters, or lack a verified Linux host network view
- **THEN** the dashboard displays throughput as unavailable and does not fabricate zero rates

#### Scenario: Namespace availability on an existing Linux SSH target
- **WHEN** the Linux SSH probe runs on a target with Python 3.8
- **THEN** a readable network namespace is eligible for the same throughput checks as on newer interpreters
- **AND** an unreadable namespace makes only the network observation unavailable without aborting other collection
