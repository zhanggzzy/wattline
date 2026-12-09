# Spec Delta

## MODIFIED Requirements

### Requirement: Shared people directory

The dashboard SHALL let the operator add, rename, and delete people in a shared directory. An exact normalized name SHALL identify one directory entry. Renaming SHALL preserve the person's machine associations. A person associated with any machine SHALL be protected from deletion with an explanation to clear the associations first.

#### Scenario: Directory entry reused and renamed
- **WHEN** the same person is selected for two machines and then renamed
- **THEN** both machines show the new name and keep their associations

#### Scenario: Duplicate name and deletion of a linked person
- **WHEN** the operator tries to create or rename to an existing name, or delete a linked person
- **THEN** the operation fails with an explanation and existing names and associations are preserved

#### Scenario: Delete an unused person
- **WHEN** the operator removes a person who has no associations
- **THEN** the person disappears from the directory and from machine selection options

#### Scenario: Enter the directory directly
- **WHEN** an operator selects People in primary navigation or visits its direct route
- **THEN** a standalone list and its existing editing actions are available

#### Scenario: Close the directory editor
- **WHEN** the operator closes the editor after a successful mutation
- **THEN** the underlying list and active assignment views reflect the mutation without a full page reload
- **AND** closing or cancelling with only unsubmitted edits leaves the underlying list unchanged

## ADDED Requirements

### Requirement: Optional registered machine description

Machine registration and configuration SHALL allow an optional single-line machine description to serve as a fallback when the sampled system model is unavailable. Existing registrations SHALL work without it.

#### Scenario: No readable model
- **WHEN** the device has a saved description but no readable model
- **THEN** the detail shows that description as registered information without requesting administrative access
