# Manual load-test result review

This bundle contains no result-file validator. Review the measurements and thresholds together; a result is evidence only for the workload, data, environment and duration actually tested.

## Required measurements

Record the tool, run date, code version, environment, workload shape, duration and request count. Include the number of failed requests or an error rate, p50, p99 and p99.9 latency, and achieved throughput. Keep p99 and the error rate beside the thresholds declared before the run. A mean alone cannot describe tail latency.

Confirm the request count is positive; counts and duration are plausible and non-negative; errors do not exceed requests; error rate is between zero and one and agrees with the error count; and percentiles are non-negative and in order (`p50 <= p99 <= p99.9`). If p99.9 or duration is unavailable, state that limitation explicitly.

Reject a run if its declared p99 or error-rate threshold is exceeded. A missing p99 or missing threshold means the run cannot be evaluated against the stated standard. Confirm the thresholds were committed before the run by inspecting their history; merely copying them into a result record does not prove they were pre-registered.

Do not treat a result with zero requests, contradictory fields, duplicate JSON object keys or unreadable data as a pass. State the request count beside every verdict. A passing result means only that the measured run met the recorded thresholds.

## Recording results

A flat JSON record can use `requests`, `errors` or `error_rate`, `p50_ms`, `p99_ms`, `p999_ms`, `mean_ms`, `duration_s`, and `thresholds` containing `p99_ms_max` and `max_error_rate`. Express `max_error_rate` as a fraction (for example, 0.01 for one percent), not as a whole-number percentage.

For k6, preserve its summary metrics, including p50, p99, p99.9, failed-request rate, request count and run duration. Configure the tool to emit the required percentiles and include the pre-registered thresholds in the run record. Do not discard fields needed to interpret or independently review the result.

## What this review cannot prove

The figures alone do not show whether the load was realistic, the environment production-like, the thresholds appropriate, or the system resilient to deployment or dependency failure. Review the workload, seed data, environment and monitoring separately. Follow the limits in `../SKILL.md`.
