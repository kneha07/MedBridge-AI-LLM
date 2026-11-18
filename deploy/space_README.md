---
title: MedBridge
emoji: 🩺
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: AI prior-authorization assistant with a human approval step
---

# MedBridge — prior authorization assistant (research prototype)

An LLM agent that reads a payer's published policy, checks the patient's record against it, drafts the request,
and waits for a human reviewer before anything is submitted. Payers are simulated; patients are synthetic or
de-identified (MIMIC-IV demo, Synthea). Do not enter real patient data.

Sign in with the demo accounts shown on the sign-in screen. The demo resets when the Space restarts.

Data: policy documents from the payers' public websites; MIMIC-IV Clinical Database Demo (PhysioNet); Synthea
synthetic patients; California DMHC Independent Medical Review decisions (CC BY).
