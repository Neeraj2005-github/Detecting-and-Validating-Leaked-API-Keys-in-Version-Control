# CP2 demonstration video log

## 00:00 Detecting secrets across Git history

Current files, historical findings, and issuer evidence.

- Current-source fixture detected
- The exposed database URI was removed from HEAD.
- The O2 scanner found the removed URI in commit 1470d9c0.

## 00:08 Deletion leaves the exposure open

NT-1 deposits a history finding with an active issuer record.

- Issuer status  /  active
- Closure held  /  original credential still active
- The historical finding remains in the audit evidence.

## 00:16 Verify the linked replacement

The owner-controlled SQLite issuer verifies both credential records.

- Original before response  /  active
- Original after response  /  inactive
- Linked replacement active  /  rotation verified

## 00:24 Exercise the five negative conditions

One trial covers the following initial holds and recovery checks.

- NT-1  /  original still active  /  recovered
- NT-2  /  history evidence missing  /  recovered
- NT-3  /  original still active  /  recovered
- NT-4  /  audit evidence invalid  /  recovered
- NT-5  /  configuration changed  /  recovered

## 00:32 Formal acceptance remains on hold

Results from the local, synthetic campaign.

- 100% validity accuracy on the fixed oracle
- 0 unsafe closures across 30 cases
- Independent review and historical detection improvement pending.
