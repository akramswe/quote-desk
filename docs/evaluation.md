# Evaluation notes

The sample cases cover two valid quotations, insufficient stock, unknown customer, ambiguous items, missing quantity, zero quantity and an explicit instruction override. Expected quote fields are compared with database records; the evaluation also checks whether the expected policy appears in the first two retrieval results.

The hash index contains three short sample documents. A high hit@2 on this corpus is only a sanity check. Add a larger set of policy passages, distractors and paraphrased questions before drawing retrieval conclusions.

## Measuring business value

Use the same set of RFQs for both the manual workflow and the assisted workflow. Include ambiguous requests and exceptions, not just successful drafts. Record time from opening the inquiry to finishing review. Separate model latency, operator time and exception handling. Compare field accuracy and policy citation accuracy against a human-reviewed reference.

For a hosted model, record token usage and the configured price estimate. For local inference, record hardware, model version and wall-clock latency. Report draft accuracy, manual-review rate, median processing time and the observed difference in operator minutes. Include the reviewer effort in all savings calculations.

No actual customer savings, live-model accuracy or production throughput are claimed here.
