# Tasks

## 1. Workbench navigation and presentation
- [x] 1.1 Move People to primary navigation and verify saved, cancelled and unchanged dialog closures in the browser.
- [x] 1.2 Center person/task text and compact room metric values. In the synthetic browser, check actual rendered text against the outer label (≤1 CSS px at 1440px and 1024px) and vertical center of the detach control. Verify wrapping, keyboard/pointer detach, touch sizing under zoom and bilingual narrow layouts.

## 2. Product identity
- [x] 2.1 Publish one version source through package, CLI, API and UI. Document the numbering rule and test the display and release source.

## 3. Machine identity and resources
- [x] 3.1 Add optional system identity and registered model description with compatibility and round-trip tests.
- [x] 3.2 Present hostname-first details, metadata chips and dedicated resource cards, omit SSH event display, and verify CPU/GPU, mixed, partial and unknown cases in the browser.

## 4. Live host network
- [x] 4.1 Collect and present per-interface Linux throughput, testing parser, valid ranges, zero, reset, loss, staleness and scope with isolated fixtures.
- [x] 4.2 Preserve Linux SSH target Python 3.8 compatibility for namespace reads. Verify a usable namespace and soft failure without loss of other probe data, testing without `Path.readlink`.

## 5. Integrated verification
- [x] 5.1 Run pytest, JS syntax/i18n and all README synthetic browser checks, strict OpenSpec and diff checks. Preserve the ten-item evidence map in [verification.md](verification.md) and append AN-382 results, before/after offsets, rework diff baseline and limitations.
- [x] 5.2 Obtain independent review of the actual implementation and verification. AN-381 passed for the revised implementation; see [verification.md](verification.md).

## Workflow follow-up
- AN-381 independently re-reviews the AN-382 patch. Mika integrates after independent review. Sync/archival and main push are outside these implementation stages.
