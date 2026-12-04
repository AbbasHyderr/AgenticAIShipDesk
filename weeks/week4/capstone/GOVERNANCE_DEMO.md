# Governance demo: three guardrails

| Guardrail | What it does | Where to see it |
|---|---|---|
| **Kill switch** | One click stops new cases and approvals (HTTP 423) and halts running cases at their next step. Survives a restart (`data/killswitch.json`, or `KILL_SWITCH=1`). | Top bar **Stop all** + red banner |
| **Per-desk tool allowlists** | Each desk may call only listed tools (today: the two read-only lookups). Anything else is refused at the tool boundary, shown on the case, and audited. | **Controls** page, press *Try* on `apply_reroute` |
| **Approver on every decision** | Approve/Reject requires a name (422 without one); name and time are stored in the case record and shown as "Approved by …". | Reroute case → *Your turn* card |

All three are enforced in the API (`app/governance.py`), not just the UI. Every denial, kill-switch change, halted case and decision lands in the audit trail (`GET /governance`, the Controls page, and `/debug/logs`).

## Run the demo tests

```
pytest tests/governance -v
```

Read the test names top to bottom as the script:

1. `test_kill_switch_blocks_new_cases`
2. `test_kill_switch_blocks_approvals_too`
3. `test_kill_switch_halts_a_case_that_is_already_running`
4. `test_releasing_the_kill_switch_restores_service`
5. `test_kill_switch_survives_a_restart`
6. `test_every_desk_is_limited_to_read_only_lookups`
7. `test_a_desk_calling_an_unlisted_tool_is_refused_and_logged`
8. `test_tool_boundary_enforces_the_allowlist_for_the_live_model_path`
9. `test_narrowing_a_desk_removes_the_lookup_and_shows_it_on_the_case`
10. `test_approval_records_who_decided_and_when` and `test_rejection_records_the_approver_too`
11. `test_a_decision_without_a_name_is_refused`
12. `test_decisions_appear_in_the_audit_trail`

## Live click-through (3 minutes)

1. Run the *reroute* story. At *Your turn* the buttons stay greyed until you type a name. Approve: the pill reads "Approved by Dana".
2. Open **Controls**, press *Try* on `apply_reroute` for any desk: refused, and the audit trail shows it.
3. Press **Stop all** (name + reason). The banner appears; start a new case and it is refused with the reason. Press the button again to resume.

## Limits to be honest about

Names are typed, not authenticated, so this records who *claims* to have decided. Real identity needs sign-in (SSO) in front of the app. Allowlists are identical for all desks today because every desk only needs the two lookups; narrow them per desk as write tools are added.
