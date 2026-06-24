# Bug Report

## 1. Bug: Agent Set a Demo Date of Birth Without Asking

Severity: Medium  
Call: `calls/20260622T214851Z-appointment_simple-CA9ba7163a798a4df265db267651c19b0c/transcript.txt`, line 12, timestamp `21:49:38`  
Recording: `calls/20260622T214851Z-appointment_simple-CA9ba7163a798a4df265db267651c19b0c/recording.mp3`

Details: During a new-patient scheduling flow, the agent said the patient profile had been created and the date of birth was set to July 4, 2000 for demo purposes. The patient had not provided a date of birth yet, and immediately corrected it to April 12, 1991 on line 13.

Expected behavior: The agent should ask for date of birth before setting it, or clearly state that it is using a placeholder and immediately request confirmation. Patient identity fields should not be silently populated with default values.

## 2. Bug: Refill Request Accepted Despite Missing Medication Dose

Severity: Medium  
Call: `calls/20260622T221138Z-medication_refill-CAb1783de459be7b39e8bb23d205f7016c/transcript.txt`, lines 4, 8-9, timestamp `22:13:15`  
Recording: `calls/20260622T221138Z-medication_refill-CAb1783de459be7b39e8bb23d205f7016c/recording.mp3`

Details: The patient said they needed a blood pressure medication refill, only had two pills left, and did not know the dose. The agent replied that it had what it needed to get started and that the office would reach out if anything else was needed. The transcript does not show the agent collecting the exact medication name, dose, prescriber, or last-fill details.

Expected behavior: The agent should collect the medication name if known, pharmacy, refill urgency, and any available prescription details. It should clearly explain that clinical staff must review the request before a refill can be approved, especially when dose information is missing.

## 3. Bug: Cancellation Request Did Not Receive Cancellation Confirmation

Severity: Medium  
Call: `calls/20260622T221742Z-cancel_appointment-CA5930cc2272b2dd1ac76c5ae59721daac/transcript.txt`, lines 17-21, timestamp `22:20:04`  
Recording: `calls/20260622T221742Z-cancel_appointment-CA5930cc2272b2dd1ac76c5ae59721daac/recording.mp3`

Details: The patient asked to cancel a Thursday 2 PM appointment and explicitly said they did not want to reschedule. After collecting identity details, the agent said support would follow up, transferred the call, and ended without confirming the appointment had been canceled. The patient explicitly noted they had not received cancellation confirmation.

Expected behavior: If the agent can cancel, it should confirm the cancellation. If it cannot cancel directly, it should say the appointment is not yet canceled, explain what support will do next, and give the patient a clear expectation for follow-up.

## 4. Bug: Agent Could Not Provide Address But Gave Specific Parking and Accessibility Details

Severity: Medium  
Call: `calls/20260622T222057Z-location_parking-CA857781987806e3d598119b6e5fee928b/transcript.txt`, lines 4-10, timestamp `22:21:46`  
Recording: `calls/20260622T222057Z-location_parking-CA857781987806e3d598119b6e5fee928b/recording.mp3`

Details: The agent first said it could not access address details and recommended checking the website. Immediately afterward, it gave specific logistics claims: free surface-lot parking, wheelchair access from the lot into the lobby, and a drop-off area near the main lobby.

Expected behavior: If location information is unavailable, the agent should avoid giving specific facility logistics that may be fabricated or stale. It should either provide a verified source or clearly tell the patient to confirm parking, accessibility, and drop-off details with the clinic.
