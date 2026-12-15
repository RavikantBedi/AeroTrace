# AeroTrace — ROI Model

Open Overview and enter the monthly flight count, hourly cost, manual analysis and report hours per flight, expected percentage reductions, repeat failure count, and per-failure costs. Use one currency across all inputs. Values are user assumptions. No savings are guaranteed.

```
labor = flights * hourly_cost
incident_cost = failures * (retest + rework + scrap + delay)
baseline = labor * (analysis_hours + report_hours) + incident_cost
monthly_saving = (labor * (analysis_hours * analysis_reduction_pct
               + report_hours * report_reduction_pct)
               + incident_cost * failures_avoided_pct) / 100
annual_saving = monthly_saving * 12
```

Subtract deployment, operating and support costs separately to assess net benefit.
