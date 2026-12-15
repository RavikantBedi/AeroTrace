# AeroTrace pilot acceptance

Use the synthetic engineering workflow to decide whether to advance to a supervised pilot. Record the commit, environment, reviewer and results for each check.

## Run the review

1. Start a fresh development checkout using the [quick start](../README.md#quick-start-development). Confirm all five upstream services are ready in **System health**.
2. From the repository root, run `uv run pytest -m smoke -v`. Confirm the three smoke modules ran with zero skips. The engineering smoke creates synthetic vehicles, two flights and independent reviewer accounts.
3. In **Test campaigns**, inspect the voltage case and its approved runs. The demo requires 121 samples from 0 to 120 seconds, a maximum gap of 1 second, and battery voltage in the synthetic 10.5–13 V range. Review the reported outcome separately from the measured outcome.
4. In **Issues & CAPA**, open the voltage issue linked to the first demo flight. Follow the approved retest comparison and verify separate contributor and final reviewer identities.
5. Generate an evidence pack in **Flight Reports**. Download the PDF and **Download frozen inputs** from the same generation. Compute the JSON digest with `Get-FileHash -Algorithm SHA256 <downloaded-json>` and compare it with `inputs_sha256` on the report record. Check the analysis ID, as-tested manifest hash, case revision, measured outcome and closure reviewer in the JSON.

## Decision gates

| Gate | Evidence required |
|---|---|
| Correct disposition | Complete out-of-limit evidence rejects PASS. Incomplete coverage rejects approval. Complete in-limit evidence can be independently approved and traced to closure. |
| Configuration and provenance | A hardware change between PRE and POST blocks completion. The downloaded inputs match their digest and identify the exact accepted evidence. |
| Reproducible release | Hosted CI from a clean checkout passes the full-stack job. Staging records the commit and image digests. |
| Operational recovery | Restore the staging database, broker state and shared evidence storage to a consistent checkpoint. Demonstrate recovery of interrupted jobs and verify retained report digests. |
| Supported ingest and load | Validate representative authorized logs with isolated parsing. Measure error rate, processing latency and backlog recovery during sustained mixed traffic. |
| Production access and deployment | Verify role permissions, session revocation, independent review, the full Helm deployment and enforced service transport policy in staging. |
| Operator acceptance | A test engineer and an independent reviewer complete the workflow and recover the evidence without developer assistance. Record elapsed time and failure points. |

Synthetic evaluation exercises the workflow. Approval for real data and QA use requires evidence for all applicable decision gates.

## Local parser and capacity checks

- DataFlash, ULog, CSV and JSON synthetic fixtures passed in a network-disabled, read-only Linux container with temporary storage. Windows parser tests also exercised timeout and recovery. The backend image built successfully and ran the packaged parser under the same read-only and network-disabled container restrictions.
- A Windows development check submitted five concurrent synthetic logs of 500 samples each and made 32 analytics reads over 35.66 seconds. All logs reached analytics after 4.38 seconds, read p95 was 125 ms, and there were zero HTTP errors. The earlier attempt hit PostgreSQL's connection ceiling while superseded preview workers were still connected. Their pools were retired and Operations now defaults to a smaller per-replica connection budget.
- These are development measurements. The production load and recovery gates still require the target replica count, representative inputs, sustained traffic and a verified shared object store. The local optional MinIO image pull was denied.
