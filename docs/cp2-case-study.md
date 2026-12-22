# Verifying credential rotation after Git exposure

An operator removes a leaked configuration file and closes the incident. An older commit still contains the credential, and the issuer may still accept it. The system treats Git exposure and issuer validity as separate observations.

The existing O2 scanner searches branches, tags, and reflog-visible history. The CP2 command links an observed synthetic finding to an issuer-owned record, checks its state, and verifies rotation from two issuer facts. The original is inactive and the active replacement points back to it. Missing history, a truncated audit trail, a timeout, and a configuration change leave the incident open.

Across three repetitions of the fixed synthetic oracle, the candidate classified all seven scored validity cases per trial, verified three initial rotations, and recorded zero unsafe closures. The five negative conditions were diagnosed and recovered in each trial. The shared history detector found one of five historical fixtures. That result limits the end-to-end benefit until the detector covers more of the fixture workload.

The work illustrates how an operator can distinguish source cleanup from confirmed credential retirement. The local rehearsal provides traceable evidence for those decisions. The formal gate remains on hold for the detection target, independent review, and an approved acceptance workload.

- [Validation report and reproducibility instructions](cp2-validation-report.md)
- [Poster](../artifacts/cp2_poster.png)
- [Demonstration walkthrough](../artifacts/cp2_demo.avi) and [video log](cp2-demo-log.md)
