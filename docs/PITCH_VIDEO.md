# AeroTrace pitch video

**Review draft · 7 minutes 30 seconds · Ravi Khandedi**

Audience for this cut is UAV manufacturers, flight-test leads and startup partners evaluating an engineering pilot. Use screen recordings from the redesigned AeroTrace workspace. The example and PDF use synthetic data. Timestamps include time to read the interface and watch important actions.

## 0:00–0:45 · The problem

**On screen** · Open on the Flight review screen. Zoom in on one battery-voltage excursion. Overlay the question “What changed between these two flights?” Hold for three seconds before moving to the chart.

**Narration**

A flight test flags a battery-voltage excursion. The engineer can see the dip in the log. The next questions take longer. Which aircraft configuration was flown? Which part was installed? What did the team change? Did the next test verify the correction?

The answers often sit across a log viewer, a spreadsheet, an issue tracker and somebody’s report. Every time the story moves from flight test to quality or production, someone has to reconstruct it.

I’m Ravi Khandedi, and I built AeroTrace to make that engineering evidence easier to follow, review and hand over.

## 0:45–1:30 · The solution

**On screen** · Briefly reveal Flight review, Quality & corrective actions and Reports in the sidebar. Show one simple sequence over the product footage.

**Overlay** · Flight evidence → Investigation → Retest → Report

**Narration**

AeroTrace is an engineering workspace for UAV programs. It ties a test result to the configuration and part records behind it, then follows the issue through corrective action, retest and review. An engineer can open a finding and trace the evidence behind the decision. A quality lead can see where the issue stands. A production team can check the serial number and lot involved.

Let’s follow one case using synthetic test data. We’ll start with the signal, follow the corrective action and finish with the document the team can share at a review.

## 1:30–2:45 · Find the evidence

**On screen** · Select the initial flight. Pause on the duration, minimum voltage and excursions. Move the pointer over the voltage dip. Show the observed value and expected range in the excursion log. Select the retest from the comparison control and pause on both traces.

**Narration**

Here’s the first test. The review screen puts the flight, vehicle, firmware and campaign next to the results. This battery-voltage excursion is an entry in the screening log, with a timestamp and the expected bound from the synthetic rules.

I can select the repeat test and see both traces. The voltage excursion appears on the original run. The repeat stays above the example threshold. The comparison gives the reviewer a way to inspect what changed.

The flight evidence also carries the captured configuration and installed serial number. If I need to check a unit, I can go from the flight to its part history and see which lot it came from. That makes the finding easier to investigate across flight test and production.

**Edit cue** · Give the two traces four seconds of screen time after the narration. Keep chart labels readable and crop out unrelated browser chrome.

## 2:45–4:05 · Show how an issue closes

**On screen** · Open Quality & corrective actions for the selected flight. Use a pre-populated issue and reveal investigation, cause, corrective action, retest and review in sequence. End on the recorded approval.

**Narration**

Finding a signal is only the first step. Here, the quality record links back to the excursion and holds the investigation evidence. In this synthetic example, the team records a misconfigured test fixture input. They correct the input, document a preventive action and run the test again.

AeroTrace keeps the original finding and the repeat evidence together. The reviewer can see the before-and-after comparison and the recorded decision. That matters when another engineer picks up the issue later or when a manager needs to understand why it was closed.

The same record gives production a concrete handoff. It identifies which configuration and component were involved and points to the test that supported the decision.

**Edit cue** · Pause on the retest link and approval history. Keep the case focused on the single voltage issue through the end of the demo.

## 4:05–5:25 · Export the evidence pack

**On screen** · From Flight review, open Flight reports. Show the selected analysis and click Generate PDF. Cut forward to Ready if needed. Download the PDF. Show its first page, screening table, source identifiers and linked quality decisions. Return briefly to Generation history.

**Narration**

For a design or quality review, I can generate a flight evidence pack from this analysis. The first page gives the reviewer the flight, the configuration context and the screening summary. The report includes measured values, thresholds, charts, source identifiers and linked quality records. Someone reading it later can tell where the evidence came from and when the PDF was generated.

If the team adds another decision or new evidence, we can request a fresh pack. The earlier copy is still in the report history, so the team can retrieve the version used for a previous review.

That replaces a manual handoff with a repeatable export. The reviewer can go straight to the evidence that needs attention.

## 5:25–6:35 · Explain the value

**On screen** · Briefly show parts traceability and audit history. End on the report beside the flight review. Use three short on-screen metrics for pilot evaluation.

**Overlay** · Time to assemble evidence · Time to trace a finding · Time to prepare a review pack

**Narration**

The teams I’d start with are UAV manufacturers running repeated test campaigns across engineering, quality and production. They already collect data. The opportunity is to reduce the work of connecting it and make handoffs easier to verify.

In a pilot, we would take one completed campaign and replay a real review workflow in an approved evaluation environment. We would compare how long it takes to find a configuration, trace an excursion to its source, and prepare the review pack. We would also ask the reviewers whether the evidence is complete enough to support their decision.

AeroTrace is currently a local engineering pilot demonstrated with synthetic data. That pilot is the next step toward validating how it fits a team’s workflow.

## 6:35–7:30 · Close and call to action

**On screen** · Return to the opening battery trace and then show the corresponding quality decision and report cover. End on AeroTrace and the pilot invitation. Hold the final card for five seconds.

**Narration**

We started with one voltage dip. By the end of the review we could identify the configuration, trace the installed part, read the corrective action, inspect the retest and share the evidence pack. Each step uses the same source records.

If your flight-test and quality teams spend time reconstructing that story after every campaign, I’d like to walk through one of your review workflows with you. Bring one representative case, from initial anomaly through retest, and we’ll identify what a pilot should measure.

I’m Ravi Khandedi. This is AeroTrace.

**End card** · **AeroTrace**  
Trace one flight-test issue from first signal to verified closure.  
**Discuss a pilot**

## Record after script review

- Use a synthetic case whose visible screen data and PDF agree. Keep the flight name, firmware and result consistent across cuts.
- Record the screen at 1080p or higher. Add captions from the script and use brief zooms for values, states and report rows.
- Trim generation delays and keep a short hold on each decision point. Check the final export stays at or below 8:00.
