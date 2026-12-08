# resource-groups Delta Specification

## MODIFIED Requirements

### Requirement: Machine membership projection

Group views SHALL list a machine once when any of its sources belongs to the group. Cluster memberships SHALL include source memberships and a machine SHALL have one displayed room. Existing source placement SHALL remain accessible. When a room assignment is updated or cleared or a cluster link is removed on a merged canonical machine via either the allocation canvas or traditional forms, Wattline SHALL synchronize all verified linked sources of that machine within the same transaction so cleared rooms or removed clusters do not reappear on refresh.

#### Scenario: Several sources share the same cluster
- **WHEN** two linked sources are assigned to a cluster or conflicting rooms and an operator clears the machine's room or removes the cluster link
- **THEN** the cluster lists and counts one machine, all verified linked sources update atomically in the same transaction, the cleared room or removed cluster stays cleared after refresh, and detail links resolve to the machine
