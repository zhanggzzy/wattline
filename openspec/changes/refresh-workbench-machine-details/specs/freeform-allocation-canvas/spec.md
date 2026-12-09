# Spec Delta

## ADDED Requirements

### Requirement: Centered assignment and task labels

Machine cards on the allocation canvas SHALL horizontally center the actual person and task label text within each label's outer border and vertically center it relative to the existing remove control without reducing interactive target sizes.

#### Scenario: Labels with remove controls
- **WHEN** the operator views a card with assigned people and tasks
- **THEN** at 1440px and 1024px in the desktop browser check, each rendered text line's horizontal center is within 1 CSS px of its label's outer center and the text block's vertical center is within 1 CSS px of the corresponding remove control
- **AND** long text wraps without overlapping the remove control, which remains usable with the existing touch and zoom sizes
