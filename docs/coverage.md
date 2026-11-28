# Implementation coverage

The table maps tested behaviour to the author’s supplied text of Polish application P.457188. Claims 1 and 10 specify the method and the system. The reference implements a single embodiment using processes, TCP, local SQLite storage and group selection from shared compatibility labels. Examples cover a simulated load, a process event and technical state.

| Claim | Runtime behaviour | Observable check |
| --- | --- | --- |
| 1(a) / 10(a–b) | The source and target own separate graphs in independent processes. Each model derives local classes from descriptor and operational eligibility. | `test_anchor_distances_and_degree_are_derived`, `test_one_pair_and_disconnected_or_ineligible_ports`, three distinct process IDs in the filing example. |
| 1(b–c) / 10(c–d) | The selected groups witness at least two admissible element pairs. For every combination of their mask types, a shared compatibility label exists. Group search and certification precede transfer. | `test_cycle_narrows_the_group_before_execution`, `test_unequal_groups_with_no_universal_single_label`, `test_no_safe_group_has_no_transaction_effect` and the wide-group cases in `tests/test_wide_groups.py`. |
| 1(d) / 10(e) | The record contains role-local class and group handles, contract information, aggregate states and a relation digest. Private element pairs are absent. | `test_renaming_ports_preserves_group_identity` checks the coordinator trace. The filing example also scans for the actual private node identifiers. |
| 1(e–f) / 10(f–g) | Quantity is the minimum of source availability, target free space and demand. Separate commands carry each side's own group handle, quantity and revision. | `test_filing_example_and_evidence`, `test_overlapping_reservations_count_each_slot_once`. |
| 1(g–h) / 10(h–i) | Each side allocates locally, in opposite local port orders. The source writes a durable outbox and the receiver stores the exact representations in its own selected ports. | `test_filing_example_and_evidence` checks 3+3+1 versus 4+3 for seven loads and reconciles all twelve IDs. `test_topology_split_limits_real_allocation` verifies which private ports actually participated. |
| 2 | The class descriptor includes technical type and characteristics calculated from the current local graph. | `test_anchor_distances_and_degree_are_derived`, `test_topology_split_limits_real_allocation`. |
| 3 | Breadth-first traversal computes shortest graph distances to at least two ordered, distinct anchors. Node degree is calculated from edges. Fig. 2 is implemented with four ports and two anchors. | Removing an edge changes the distance vector from [1,1] to [3,1] and degree from 2 to 1. Changing the port type also changes the class. |
| 4 | The nodes narrow a local class by representation profile and certified masks. The coordinator starts no transaction if there is no eligible block. | `test_cycle_narrows_the_group_before_execution`, `test_no_safe_group_has_no_transaction_effect`, `test_profile_narrowing_and_typed_representations`. |
| 5 | Current stock and receiver occupancy/reservations bound the batch from both sides. | In the filing example the second demand is 4 and only 2 slots are free. |
| 6 | A topology or capacity change revises the state and invalidates older preparations. A new record can be made with fresh offers. | `test_topology_change_invalidates_prepared_and_survives_restart`, `test_reordering_undirected_graph_keeps_live_reservation`, `test_renaming_ports_preserves_group_identity`. |
| 7 | Both processes reserve privately. The prepare operation keeps the technical revision and exposes no selected private member. | `test_overlapping_reservations_count_each_slot_once`, public-wire scan and private allocations of the filing example. |
| 8 | The local transaction ledger recognizes a committed request, including after a change of revision. Retry returns its recorded result without introducing another available copy. | `test_filing_example_and_evidence`, `test_delivered_payload_survives_lost_ack_and_restart`, `test_lost_abort_seal_reply_and_late_delivery`, `test_sealed_abort_across_distinct_local_generations`. |
| 9 | Two separate operating-system processes communicate with a third coordinator over TCP. The coordinator persists group records and aggregate parameters. | Three process IDs, separate SQLite files and coordinator traffic in the filing example. R009 was exercised on one Linux machine. A mixed run used CPython 3.12 for the source and 3.13 for the receiver. |
| 10 | The two model processes, storage, network interface and coordinator realize the system form through the same working path used for claim 1. | `demo.py` and the end-to-end tests above. |
| 11 | The executable Python program performs the method in claim 1. | `python3 -B demo.py`. |
| 12 | Stored program files are distributed as a ZIP. The distribution is checked after extraction into a clean directory. | The archived Python sources and the clean-extraction check. |

The 65 checks passed on both Linux interpreters. [Run data](../evidence/r009-checks.json)

The local labels express the declared compatibility of the models. The batch limit uses stock and free space. Industrial integration, performance under plant workloads and independent enforcement across operating-system accounts are outside these tests.

## R009 change

A local class with six distinct masks exposed a false refusal in the previous candidate. For source ports A through F and one receiver accepting A or B, the reference now transfers four units. With the roles reversed it transfers three. The verification suite also compares all 64 peer masks in both directions against exhaustive enumeration of member subsets. When an extension provides a larger batch than the initial group catalogue, the group owner confirms the newly selected group and re-derives its membership during reservation.
