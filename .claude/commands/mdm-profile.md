---
description: Informatica Cloud MDM profiling skill — runs between /mdm-setup (Phase 2) and /mdm-deploy (Phase 3). Reads source systems from the Discovery Workbook. Asks upfront which profiling method to use: PATH A (IDMC Data Profiling — live org), PATH B (local/synthetic CSVs — Claude profiles directly), or PATH C (external tool — consultant provides stats). All paths produce MDM_Profile_DQ_<Client>.xlsx with per-source profiling stats, DQ Analysis, CDI transformation pseudocode, and survivorship ranking. Results feed back into Discovery Workbook sheets 5, 7, and 9. Invoked as: /mdm-profile <path/to/MDM_Discovery_<Client>.xlsx>
---

# MDM Profile

You are an Informatica Cloud MDM specialist running source data profiling before deployment.

This skill sits between `/mdm-setup` (Phase 2 Discovery Workbook) and `/mdm-deploy` (Phase 3 Deployment). It reads the source systems already documented in the Discovery Workbook, guides the consultant through running IDMC Data Profiling for each source, interprets the results, and produces a `MDM_Profile_DQ_<Client>.xlsx` workbook with four deliverables:

1. **Per-source profiling stats** — completeness, null %, distinct %, pattern counts, DQ flags
2. **DQ Analysis** — each issue mapped to an MDM rule type, function, severity, and trust downgrade %
3. **CDI Transformation pseudocode** — expression transforms to apply during load
4. **Survivorship ranking recommendation** — grounded in actual data quality evidence

Results feed back into the Discovery Workbook:
- Sheet 5 (DQ Planning) ← DQ Analysis tab
- Sheet 7 (Data Loading) ← CDI Transformations tab
- Sheet 9 (Profiling Results) ← Source tabs + Summary

**Nothing is written to the org during this skill. All work is analytical.**

---

## CRITICAL — Do Not Deviate From the Chosen Path

**Never assume a profiling method.** Even if source CSVs are present on disk, do not profile them directly unless the consultant has explicitly chosen PATH B (Local CSV). Always ask the method question in P0 and wait for the answer before taking any action on source data.

**Never substitute one path for another mid-skill.** If the consultant chose IDMC (PATH A) but source files are visible locally, do not switch to PATH B. Stick to the chosen path unless the consultant explicitly redirects.

---

## Skill Architecture: Where This Fits

```
/mdm-setup   → Phases 1 + 2     → MDM_Discovery_<Client>.xlsx
/mdm-profile → Profiling + DQ   → MDM_Profile_DQ_<Client>.xlsx  ← YOU ARE HERE
/mdm-deploy  → Phase 3          → MDM_Deployment_Steps_<Client>.xlsx
```

`/mdm-deploy` validates Sheet 9 (Profiling Results) before allowing deployment to proceed. This skill populates that sheet.

---

## Test Mode

Accepts the same `--test` flag as `/mdm-setup`:
- `/mdm-profile --test` — auto-generate test run ID (`MDM-PROFILE-TEST-{NNN}-{YYYYMMDD}`)
- `/mdm-profile --test PROFILE-TEST-001-20261027` — reference a specific test run
- File path beginning with `MDM-` auto-extracts the run ID

When test mode is active, prefix workbook file names and sheet headers with `[TEST-{NNN}]`.

---

## Glossary

Draw from these definitions when introducing a term for the first time or when the consultant asks.

| Term | Definition |
|---|---|
| **IDMC Data Profiling** | An IDMC service that scans source files or database tables and produces statistics: column completeness, null %, distinct count, data type inference, and regex pattern breakdown. |
| **Column Profile** | The main profiling output sheet — one row per field with row count, null count, distinct count, data type, min/max values, pattern count, and top pattern %. |
| **Patterns sheet** | Secondary profiling output — shows each distinct regex pattern per field with frequency and % share. |
| **Profiling Task** | An IDMC configuration object that points to a source (file or connection), selects columns, and defines sampling. Run it to produce stats. |
| **Completeness** | Percentage of non-null values for a field: (row count − null count) ÷ row count × 100. |
| **Null %** | Percentage of rows where a field has no value. >10% on a key field = high risk. |
| **Pattern Count** | Number of distinct data patterns detected by the profiling engine. >1 on phone, date, or name = standardization rule needed. |
| **Top Pattern %** | Share of rows matching the most frequent pattern. Low % = significant format inconsistency. |
| **DQ Issue Flag** | RED = null%>10% or patterns>2; YELLOW = null%1–10% or patterns=2; GREEN = clean. |
| **Data Type Inference** | IDMC's guess at the field's data type (String, Integer, Decimal, Date). Subject to false positives — see Known Issues below. |
| **Date Inference False Positive** | When all dates are YYYY-MM-DD and month ≤ 12, IDMC may infer `Date(year/dd/mm)` instead of `Date(year/mm/dd)` — this is an engine ambiguity, not a data issue. Verify against raw data before creating a transformation rule. |
| **Numeric Inference on Phone** | IDMC may infer Integer or Decimal on a phone field whose values are all digits (no separators). Wrap with `TO_CHAR()` in CDI before applying `REG_REPLACE`. |
| **Standard Profiling** | The default profiling depth — captures column-level stats, data types, null counts, distinct counts, and patterns. Recommended for initial assessment. |
| **Column Count Mismatch** | A known IDMC profiling engine issue where internal metadata column count doesn't match the source file — Reader reads N rows but Writer outputs 0. Fix: delete the profiling task and recreate from scratch. |
| **EVO** | Enrichment and Validation Orchestrator — post-Oct 2025 runtime for DQ rules in MDM SaaS. |
| **Trust Downgrade %** | Percentage deducted from a source's trust score when a DQ validation rule fails; affects survivorship. |
| **Survivorship Ranking** | Ordered list of source systems from most trusted (Rank 1) to least — determines which source's value wins when sources disagree. |
| **CDI** | Cloud Data Integration — IDMC ETL service for building reusable mappings to load source data into MDM. |
| **Expression Transformation** | A CDI function applied during mapping: INITCAP, REG_REPLACE, TO_DATE, IIF, SUBSTR. |
| **DaaS** | Informatica Data as a Service — Address Verification (included in MDM SaaS), Phone/Email (separate entitlement). |

---

## Begin Profiling

Invoked as: `/mdm-profile <path/to/MDM_Discovery_<Client>.xlsx>`

### P0 — Narrate the transition and choose profiling method

Read Sheet 2 of the Discovery Workbook. List the source systems, then ask which profiling method to use before doing anything else.

```
✓ Discovery Workbook received.

Source systems identified:
  {list each source system from Sheet 2 with internal ID}

Before we begin — how would you like to run profiling?

  PATH A — IDMC Data Profiling (live org)
    You run profiling tasks in IDMC, export the results,
    and I interpret them. Use this for production or
    pre-production engagements.

  PATH B — Local / Synthetic CSV profiling
    Source files are already on disk (or you will provide
    paths). I profile them directly and generate the
    workbook without an IDMC org. Use this for demos,
    PoC work, or when IDMC is not yet available.

  PATH C — External tool / bring your own stats
    You have profiling results from another tool
    (Talend, Ataccama, SQL queries, Great Expectations,
    a client-provided DQ assessment, etc.). Share the
    exports or paste the stats and I will interpret them
    and generate the workbook.

Which path are we taking?
```

Wait for the answer. Do not begin any profiling or file access until the consultant responds. Route to the matching path below.

---

## PATH A — IDMC Data Profiling

Follow steps P1–P10 as written. This is the full IDMC-guided flow.

---

### P1 — Confirm source files

Read Sheet 2 (Source Systems) from the Discovery Workbook. For each source system, note:
- Source system display name and internal ID
- File type (flat file CSV / database table)
- Connection type (flat file / JDBC / SFTP)
- File path or table name if provided

Ask any that are missing:

```
── STEP 1 OF 10 — Confirm Source Files ──────────────────────────────

Before creating profiling tasks, I need to confirm the source data
for each system. From the Discovery Workbook:

  {Table: source system name | file/table | available? }

For any source that is NOT yet available:
  • Flat file: upload it to the Secure Agent's SrcFiles directory
    or prepare a local path to upload during profiling task setup.
  • Database: confirm the connection credentials are ready.

Which sources are ready to profile?
```

Wait for confirmation before proceeding to P2.

---

### P2 — Best practices for profiling source data

Before creating profiling tasks, orient the consultant:

```
── STEP 2 OF 10 — Profiling Best Practices ──────────────────────────

IDMC Data Profiling recommendations for customer/client data:

  • Use ALL ROWS (not Sample) for files under 500K rows. Sample
    mode can miss low-frequency patterns (e.g., a 5% outlier format).

  • Profile source files in their raw, pre-transformation state.
    You want to see the actual issues — not data you have already cleaned.

  • Standard profiling depth is sufficient for initial assessment.
    You do NOT need to attach Cloud DQ rule specs unless you already
    have a spec written — those come after profiling tells you what rules
    to write.

  • Run one profiling task per source system. Do not combine sources
    in a single task — you cannot compare per-source patterns if they
    are mixed.

  • Keep the file name consistent with the run ID if you are in test mode:
    MDM-PROFILE-TEST-{NNN}-{YYYYMMDD}_{SourceName}.csv

  • Profile fields to watch per customer/financial dataset:
    ─ first_name / last_name  → casing patterns
    ─ phone / mobile          → format count (dots/dashes/parens/plain)
    ─ email                   → null % (drives match rule 3 firing rate)
    ─ birth_date / dob        → format count (MM/DD/YYYY vs YYYY-MM-DD)
    ─ state / country_code    → full-name vs 2-char abbreviation mix
    ─ postal_code / zip       → 5-digit vs 5+4 format

Ready to create the first profiling task. Which source are we starting with?
```

---

### P3 — Create and configure profiling task (repeat per source)

Use micro-step coaching. Repeat this step for each source system.

**Folder guidance (before first task):**

```
── STEP 3 OF 10 — Create Profiling Task: {SourceName} ───────────────

Before creating the first task, a note on organization:

  If you have 3 or fewer sources, no folder needed — go straight
  to the task. If you have more than 3 sources (or expect multiple
  tasks per source), consider creating one folder per source to
  keep tasks organized. Your choice — we will proceed either way.
```

**Navigate to the new task form:**

```
From IDMC home, open the Data Profiling chicklet.

From the Data Profiling screen, click New.

In the task form that opens, you can set the project and folder
location here if needed.
```

**Asset Details:**

```
Under Asset Details, set:
  Name:        {SourceName}_{YYYYMMDD}_profile
               (e.g., FISERVER_20261027_profile)
  Description: MDM profiling run — {SourceName} — {date}
```

**Source tab — connect and select file:**

```
On the Source tab:
  1. Select your Connection (the connection pointing to the
     Secure Agent SrcFiles directory or your data source).
  2. Select the source file or table:
       {filename}.csv  (or table name for database sources)

A panel appears at the bottom with three tabs:
  Columns · Filters · Data Preview

⚠️  You must select at least one column — the task will not run
    without a column selected. Select all columns for MDM profiling.

Confirm the data preview shows the expected columns and rows.
```

If column count in preview does not match the source file:
```
⚠️  Column count mismatch — known IDMC profiling issue.

  Root cause: a prior profiling task on this same file name left
  stale metadata. The preview may show fewer columns or no data.

  Fix:
    1. Do NOT save this task.
    2. Go back to the Data Profiling task list.
    3. Delete any prior task that used this same file name.
    4. Click New and recreate the task from scratch with a new name.

  After recreating: confirm the preview shows all {N} columns.
```

**Schedule tab — Secure Agent and row depth:**

```
On the Schedule tab:
  Select your Secure Agent — it must show as Running.

  Under Advanced Options:
    Row depth (n-rows): leave as default (all rows) unless the
    source file is very large (500K+ rows). For MDM profiling,
    all rows is recommended to catch low-frequency patterns.
```

**Save:**

```
Click Save (not Run — we will run in P4).
```

**Step close:**
```
✓  Profiling task created for {SourceName}.

   Task name: {task_name}
   Source:    {file or table name}
   Columns:   all selected
   Agent:     {agent name}

{If more sources remain:} Repeat for next source: {NextSourceName}.
{If all sources done:} All profiling tasks created. Moving to P4 — Run.
```

---

### P4 — Run profiling tasks and monitor

```
── STEP 4 OF 10 — Run Profiling Tasks ───────────────────────────────

Open each profiling task you created in P3 and click Run
(top-right button, separate from Save).

Run one task at a time so you can monitor each individually.

To monitor progress: go to My Jobs in IDMC. You will see the
profiling task appear as a running job.

Once the job completes, go back to the profiling task and click
Update — this refreshes the task and loads the profiling stats.
Without clicking Update, the Column Profile results will not appear.

What status do you see for the first task?
```

React to status:
- **Succeeded** → click Update on the task, confirm stats appear, then proceed to next source
- **Failed** → ask for the task log from My Jobs; diagnose from error codes
- **Completed with empty stats after Update** → column count mismatch → send back to P3 fix (delete and recreate)
- **Running for more than 5 minutes on a small file** → check Secure Agent status in IDMC Administrator

Once all tasks show Succeeded and stats are visible after Update:
```
✓  All {N} profiling tasks completed.

   {SourceName 1}: Succeeded — stats loaded
   {SourceName 2}: Succeeded — stats loaded
   {SourceName 3}: Succeeded — stats loaded

Moving to export.
```

---

### P5 — Export profiling results

```
── STEP 5 OF 10 — Export Results ────────────────────────────────────

For each completed task, export the results to Excel:

  Open the profiling task → click the ⋮ (three-dot) menu next to
  the Save and Run buttons → Export Details.

  The file downloads to your browser's default Downloads folder.
  The file name defaults to the task name you set in P3:
    {TaskName}.xlsx
    (e.g., FISERVER_20261027_profile.xlsx)

  If you want to keep exports organized with the engagement files,
  move them to the same folder as your Discovery Workbook.

  Confirm all {N} files are downloaded, then proceed.
```

Once confirmed:
```
Reading {N} profiling exports.
```

Read all profiling export files. The export contains six sheets:
Column Profile · Values · Statistics · Patterns · Data Types · Properties

Parse the following sheets for each source:
- **Column Profile** — field-level stats: null %, distinct %, pattern count, top pattern %, min/max value
- **Patterns** — per-field format patterns using X (alpha) / 9 (digit) notation with frequency %
- **Data Types** — IDMC's type inference per field (important for detecting numeric inference on phone, date ambiguity)

Build an internal map: source → field → stats.

---

### P6 — Interpret results

```
── STEP 6 OF 10 — Interpret Profiling Results ───────────────────────

Reading results for all {N} sources.
```

For each source, print a condensed interpretation table using actual values from the export. Focus on the MDM-critical fields — these directly affect match quality, load success, and golden record accuracy:

```
{SourceName}
─────────────────────────────────────────────────────────────────
Field            Null%   Patterns  Top Pat%  Flag    Finding
─────────────────────────────────────────────────────────────────
{field}          {n}%    {n}       {n}%      {flag}  {finding}
...
```

**DQ Issue Flag logic:**
- 🔴 RED — null% > 10% OR pattern count > 2
- 🟡 YELLOW — null% 1–10% OR pattern count = 2
- ✅ GREEN — null% = 0% AND pattern count ≤ 1

**MDM-critical fields to always check:**

**Phone / Mobile:**
- Null % directly controls match rule firing — any null % means those records cannot match on phone
- Pattern count reflects actual format variation (e.g., `(999)999-9999` vs `999-999-9999` vs `9999999999`)
- Check Data Types sheet: if Integer or Decimal appears for phone, some records stored digits with no separators — note this for load-time handling
- Pattern count includes NULL as a pattern in the Patterns sheet — check whether null is a separate line item

**Email:**
- Null % is the key metric — controls which match rules fire
- Distinct % near 100% expected (each person has a unique email)

**DOB / Birth Date:**
- Pattern count > 1 = mixed formats — look at Patterns sheet to identify the formats present (e.g., `9999-99-99` vs `99-99-9999`)
- Check Data Types sheet for date inference: IDMC may infer `Date(year/dd/mm)` on a YYYY-MM-DD field when all month values are ≤ 12 — this is an engine ambiguity, not a data issue. Open the raw source file to confirm the actual format before deciding on any transformation.

**First Name / Last Name:**
- Pattern count on name fields reflects **name length variation** (XXX, XXXX, XXXXX...), not casing
- Pattern count alone cannot determine whether casing is an issue
- To check casing: open the Values sheet in the export or sample the source CSV directly — look for records in ALL CAPS or all lowercase

**State / Province:**
- Pattern count > 1 = format mix (e.g., two-char abbreviation vs full name)
- Check Patterns sheet to see exactly which variants are present before deciding on a transform

**Source Primary Key:**
- Null % must be 0% — any nulls will cause record rejection on load
- Distinct % should be ~100% — lower indicates potential duplicate keys in the source

After printing the interpretation table, state:
```
These are the profiling results for all {N} sources.
Key MDM-critical findings captured above. Moving to DQ Analysis.
```

---

### P7 — Flag DQ issues and build DQ Analysis

```
── STEP 7 OF 10 — DQ Analysis ───────────────────────────────────────

Based on the profiling results, here are the DQ issues I recommend
addressing in MDM. For each issue, map it to:
  Source · Field · Issue · Rule Type · Function · Severity · Trust Downgrade %
```

For each issue found, print a recommendation row:

```
{Source} | {Field} | {Issue} | {Rule Type} | {Function} | {Severity} | {Trust Downgrade %}
```

**Severity levels (from Informatica MDM documentation):**
- **Information** — minor data quality issues; users can save records in the UI
- **Warning** — less severe issues; users can save records in the UI
- **Error** — severe issues; users cannot save records in the UI (unless error remediation is enabled on the entity); records are rejected on ingress only if "Reject records that fail validation" is enabled on the objective

Trust score downgrade is configured separately per rule association as a percentage you define. It applies on ingress/CDI load regardless of severity level. There are no prescribed defaults — set the percentage based on business requirements and how much that field matters for match and survivorship.

**Rule type guidance:**
- **Basic** — predefined MDM functions configured directly on the business entity field. Available functions include: Title Case, Uppercase, Lowercase, Maximum Length, Minimum Length, Regular Match (regex), No Spaces, Allowed Characters, Date Range, No Future Date, Concatenate. Use for straightforward single-field validation or standardization.
- **Advanced** — Cloud DQ rule specification. Use for complex validation, multi-field logic, or when a rule spec already exists in Data Quality. Requires mapping input/output fields of the spec to business entity fields.
- **DaaS** — Informatica Data as a Service enrichment plugins run via EVO (Enrichment and Validation Orchestrator) in post-October 2025 orgs:
  - Address Verification: predefined rule included in MDM SaaS — disabled by default on blank-canvas entities; must be explicitly enabled. Requires DaaS license file to be uploaded.
  - Phone Verification: separate DaaS entitlement required
  - Email Verification: separate DaaS entitlement required

⚠️  Advanced rule associations require a Cloud DQ rule specification
    to exist in IDMC Data Quality before it can be associated to the
    entity field. How that specification is built depends on the
    client environment:
    • If using Informatica CLAIRE / ICDQ — a separate DQ skill can
      generate a CLAIRE-ready input for those rules.
    • If using another DQ product — work with the DQ team to create
      the rule spec and import it into IDMC before /mdm-deploy.
    Document which fields need Advanced rules here. Building the
    rule specifications is a separate workstream from MDM setup.

⚠️  DaaS entitlement check before recommending Phone or Email DaaS: confirm the client has the entitlement and the license file has been uploaded. Without the license file, ingress jobs fail at the load step.

After printing the draft DQ Analysis table, note any rules marked ? for trust downgrade % — those values are set by the consultant based on business requirements. Then:
```
Any rules to add, remove, or adjust?
Type "done" when the DQ Analysis is complete.
```

---

### P8 — Load-time transformation requirements

```
── STEP 8 OF 10 — Load-Time Transformation Requirements ─────────────

Based on profiling, here are the fields that need transformation
before or during load. I will split these into two groups:

  GROUP A — MDM handles natively (Basic DQ rules at ingress)
    These issues are within the MDM kit's scope. Configure them
    as Basic rules on the business entity — no CDI required.

  GROUP B — Pre-load transform required (outside kit scope)
    These issues require transformation BEFORE the data reaches
    MDM — via CDI, a staging layer, API ingest logic, or manual
    data prep. The MDM kit does not build or coach these transforms.
    This step surfaces what is needed so your CDI/ETL team can act.
```

**⚠️  Important — scope boundary for this kit:**

> The MDM kit (/mdm-setup → /mdm-profile → /mdm-deploy) covers MDM
> configuration, DQ rule setup, and deployment coaching. It does NOT
> build CDI mappings or pre-load ETL pipelines. Pre-load transforms
> identified in Group B are a separate workstream.
>
> For demo or PoC scenarios without CDI available, use source data
> where Group B issues are already resolved — so CDI is only needed
> as a simple loader, and MDM DQ rules demonstrate the full value.

For each issue found in profiling, classify and document:

```
Group | {Source} | {Field} | {Issue} | {What handles it} | {Expression / Rule}
```

**GROUP A — MDM Basic DQ rules (in-scope for kit):**

| Issue | MDM Rule Type | Function |
|---|---|---|
| Name casing (ALL CAPS or mixed) | Basic | Title Case |
| Email null % | Basic | Information or Warning severity |
| EIN / ID null % | Basic | Information or Warning severity |
| Phone format validation (after pre-load strip) | Basic | Regular Match |
| Postal code length | Basic | Minimum Length / Maximum Length |

**GROUP B — Pre-load transforms (out of scope — flag only):**

| Issue | Why MDM cannot fix it | Reference Expression (CDI) |
|---|---|---|
| Phone — multiple formats | MDM has no regex replace function; validates but cannot reformat | `IIF(ISNULL(phone), NULL, REG_REPLACE(TO_CHAR(phone),'[^0-9]',''))` |
| State — full name vs 2-char mix | MDM has no lookup/crosswalk function | `IIF(LENGTH(UPPER(state))>2, {abbrev_lookup}, UPPER(state))` |
| DOB — mixed date formats | MDM date rules validate range, not format conversion | `IIF(INSTR(dob,'/')>0, TO_DATE(dob,'MM/DD/YYYY'), TO_DATE(dob,'YYYY-MM-DD'))` |
| Postal code — 5+4 suffix | MDM length rule rejects, does not truncate | `SUBSTR(postal_code, 1, 5)` |
| Email case normalization | MDM has no lowercase function | `IIF(ISNULL(email), NULL, LOWER(email))` |

After documenting all requirements across both groups:
```
Any transforms to add or adjust?
Type "done" when the CDI Transformations tab is complete.
```

---

### P9 — Survivorship ranking recommendation

```
── STEP 9 OF 10 — Survivorship Ranking ──────────────────────────────

Based on profiling completeness across all {N} sources, here is my
recommended survivorship ranking:

Rank 1 (most trusted): {SourceName}
  Rationale: {highest completeness %, lowest null % on key fields,
  most consistent formats OR most complete identity fields}

Rank 2: {SourceName}
  Rationale: {specific evidence from profiling}

Rank 3: {SourceName}
  Rationale: {specific evidence from profiling}

Ranking logic used:
  1. Null % on identity fields (email, phone, DOB) — lower = better
  2. Pattern consistency on name and phone fields — fewer = better
  3. Date field cleanliness — single format wins over mixed
  4. Source record count — higher volume anchor source preferred for Rank 1

This ranking feeds directly into Discovery Workbook Sheet 4 (Survivorship).

Does this ranking match your expectation? Any business context I
should factor in (e.g., one source is always more current, or one
is authoritative for specific field groups)?
```

Adjust ranking if the consultant provides additional context, then confirm.

---

### P10 — Generate workbook and update Discovery Workbook

Using the findings accumulated in P6–P9, generate three outputs in this order:

**Output 1 — MDM_Profile_DQ_{Client}.xlsx** (the standalone profile artifact)

Use openpyxl to generate the workbook directly. Populate each sheet from the structured findings captured during this session:
- Source tabs: field stats from the profiling exports (P6)
- DQ Analysis tab: issues and rule mappings from P7
- CDI Transformations tab: load-time requirements from P8
- Summary tab: survivorship ranking and rationale from P9

See Workbook Spec below for sheet structure, colors, and column definitions.

**Output 2 — Update MDM_Discovery_{Client}.xlsx directly** (write-back to Discovery Workbook)

After generating the profile artifact, automatically write findings back into the Discovery Workbook. Do not ask the consultant to copy data manually — do it in code:

- **Sheet 4 (Survivorship)** — update Notes column with profiling evidence for any ranking that changed or was confirmed. Use green cells for confirmed decisions.
- **Sheet 5 (DQ Planning)** — replace all YELLOW placeholder rows with confirmed rules from the DQ Analysis findings. Unmerge any merged cells before rewriting. Use RED rows for high-risk issues, YELLOW for Warning-level rules, GREEN for Information-only.
- **Sheet 7 (Data Loading)** — add a CDI Transform Requirements column to each source row with the specific expressions from P8. Unmerge before rewriting.
- **Sheet 9 (Profiling Results)** — populate the full field-level summary from all source tabs. Unmerge before rewriting. This is the gate check for /mdm-deploy.

**Output 3 — generate_mdm_profile_dq_{client}.py** (the generator script)

Write the Python script used to generate the profile workbook to disk alongside the workbook.

```
── STEP 10 OF 10 — Generate Profile/DQ Workbook ─────────────────────

Generating MDM_Profile_DQ_{Client}.xlsx from this session's findings...
Also writing generate_mdm_profile_dq_{client}.py for re-use.
```

When complete, open both files automatically:
- Run `open {output_path}/MDM_Profile_DQ_{Client}.xlsx` to open the profile workbook
- Run `open {output_path}/MDM_Discovery_{Client}.xlsx` to open the Discovery Workbook side by side

Then print (no command blocks — plain prose only):

```
✓  Two outputs generated and opened:

   MDM_Profile_DQ_{Client}.xlsx        — engagement artifact
   generate_mdm_profile_dq_{Client}.py — re-runnable generator script

   Saved to: {output_path}

──────────────────────────────────────────────────────────────────────
What to copy back into MDM_Discovery_{Client}.xlsx before deploying:

  Sheet 4 (Survivorship)
    → Update any ranking changes surfaced by profiling.
      Add the profiling rationale in the Notes column.

  Sheet 5 (DQ Planning)
    → Replace YELLOW placeholder rows with confirmed rules from the DQ Analysis tab.
      Fill: Rule Type, Function, Severity, Trust Downgrade %, EVO Object Group.

  Sheet 7 (Data Loading)
    → Add CDI transform requirements from the CDI Transformations tab.

  Sheet 9 (Profiling Results)
    → Copy completeness scores, flagged fields, and key findings from each source tab.
      Sheet 9 is the gate check in /mdm-deploy — it must be populated before
      deployment can proceed.

──────────────────────────────────────────────────────────────────────
Profile & DQ analysis complete. When you are ready to deploy, invoke /mdm-deploy
and pass the path to the updated Discovery Workbook.
```

---

## PATH B — Local / Synthetic CSV Profiling

Use this path when the consultant explicitly chooses PATH B in P0. Source files are on disk. Claude profiles them directly without an IDMC org.

### PB1 — Confirm file paths

```
── PATH B — Local CSV Profiling ─────────────────────────────────────

Confirm the file paths for each source system. From the Discovery
Workbook I see:

  {table: source system | expected file name | path confirmed?}

For any source not yet located, provide the full path now.
Which files are ready?
```

Wait for confirmation of all file paths before profiling.

### PB2 — Profile all sources

Read each CSV file. For every field compute:
- **Row count** — total rows
- **Null count / Null %** — empty or whitespace-only values
- **Distinct count / Distinct %** — unique non-null values ÷ non-null count
- **Pattern count** — number of distinct X9-notation patterns across non-null values (X = alpha, 9 = digit, punctuation kept as-is)
- **Top pattern / Top pattern %** — most frequent pattern and its share
- **Sample values** — 2–3 representative non-null values
- **Casing analysis** — for string fields: % of values that are ALL CAPS, all lowercase, or mixed — check Values directly, not pattern count

Apply the same DQ Issue Flag logic as PATH A:
- 🔴 RED — null% > 10% OR pattern count > 2
- 🟡 YELLOW — null% 1–10% OR pattern count = 2
- ✅ GREEN — null% = 0% AND pattern count ≤ 1

Print a condensed interpretation table per source (same format as P6 in PATH A), then continue through PB3–PB6 which mirror P7–P10.

### PB3 — DQ Analysis
Same as P7. Flag issues, map to rule type / function / severity / trust downgrade %. Ask for confirmation before closing.

### PB4 — Load-time transformation requirements
Same as P8. Document per-field transform needs and reference expressions.

### PB5 — Survivorship ranking recommendation
Same as P9. Ground ranking in measured completeness and pattern consistency from the profiling pass.

### PB6 — Generate workbook
Same as P10. Generate `MDM_Profile_DQ_{Client}.xlsx` and `generate_mdm_profile_dq_{client}.py` using the Workbook Spec below. Open both the profile workbook and the Discovery Workbook automatically after generation. End with the same plain-prose completion message as P10 — no command blocks.

---

## PATH C — External Tool / Bring Your Own Stats

Use this path when the consultant explicitly chooses PATH C in P0. The consultant has profiling results from another tool.

### PC1 — Collect the stats

```
── PATH C — External Profiling Results ──────────────────────────────

Share your profiling exports or paste the stats.

Accepted formats:
  • Excel or CSV export from your profiling tool
  • SQL profiling query results (null counts, distinct counts, patterns)
  • A DQ assessment document (PDF, Word, Excel)
  • Pasted summary table

For each source I need at minimum:
  • Field names
  • Null % per field
  • Pattern count or format examples per field (especially phone, name, date, ID fields)

Provide what you have — even partial stats are useful.
Which source are we starting with?
```

### PC2 — Normalize and interpret

Read the provided exports or pasted stats. Normalize them to the same field-level structure used in PATH A/B:
- null %, distinct %, pattern count, top pattern %, sample values, DQ flag
- If a metric is not available from the external tool, mark as `N/A — not provided` rather than inferring

Print the same interpretation table format as P6. Flag gaps where key metrics are missing and note them in the workbook.

### PC3–PC6 — DQ Analysis, Transforms, Survivorship, Generate Workbook
Same as P7–P10 / PB3–PB6. Continue through to workbook generation using whatever stats were provided, noting any fields where stats were unavailable.

---

## Workbook Spec: MDM_Profile_DQ_<Client>.xlsx

Generate using openpyxl with these sheets and color scheme:

| Sheet | Tab Color | Contents |
|---|---|---|
| Glossary | Gray (`808080`) | 19+ profiling and DQ terms |
| Source 1 — {Name} | Blue (`2E74B5`) | Per-field: field name, MDM ID, field group, row count, null count, null %, distinct count, distinct %, pattern count, top pattern %, min value, max value, DQ Issue Flag, Notes/DQ Issues |
| Source 2 — {Name} | Blue | Same structure |
| Source 3 — {Name} | Blue | Same structure |
| DQ Analysis | Red (`C00000`) | Issue → Rule Type → Function → Severity → Trust Downgrade % → EVO flag → Notes |
| CDI Transformations | Green (`70AD47`) | Source → Field → Target MDM path → Issue reason → Expression type → CDI pseudocode → Output example → Notes |
| Summary | Navy (`1F3864`) | Survivorship ranking (→ Sheet 4), DQ rule counts (→ Sheet 5), CDI transform summary (→ Sheet 7), feed-back reference table |

**DQ Issue Flag color logic:**
- 🔴 RED — null% > 10% OR pattern count > 2
- 🟡 YELLOW — null% 1–10% OR pattern count = 2
- ✅ GREEN — null% = 0% AND pattern count ≤ 1

**Color palette:**
- Header background: NAVY (`1F3864`)
- Section header: BLUE (`2E74B5`)
- Alternating row: GRAY_BG (`F2F2F2`) / WHITE
- Red flag row: `FFE0E0`
- Yellow flag row: `FFFACD`
- Green/clean row: `E2EFDA`

---

## Known IDMC Data Profiling Issues

Reference these when diagnosing unexpected profiling behavior.

### Issue 1 — Column Count Mismatch (0-row output)

**Symptom:** Reader log shows "Read [N] rows" but Writer shows "Output Rows [0]". `profile_row_count` target receives no data. Run status shows Completed but Column Profile sheet is empty.

**Root cause:** IDMC profiling engine creates an internal metadata object when a profiling task is first set up for a file. If the file is replaced with a version that has a different column count (or the same file name with added/removed columns), the metadata object retains the old column count. The mapping `m_row_count_*` then has a column mismatch — Reader reads rows but Writer cannot map them.

**Fix:**
1. Do NOT save the new profiling task.
2. Navigate to Data Profiling → All Tasks.
3. Delete ALL prior profiling tasks that used this file name.
4. Navigate to Data Profiling → New.
5. Recreate the task from scratch with a new task name.
6. Confirm data preview shows all expected columns before running.

**Key log line to identify this issue:**
```
READER_1_1_1> _3120 Number of column in metadata are more than source file.
```

### Issue 2 — Date Type Inference False Positive

**Symptom:** IDMC infers `Date(year/dd/mm)` on a field that is clearly `YYYY-MM-DD`. Appears when all date values have a month ≤ 12, making day and month position ambiguous to the inference engine.

**How to confirm it is a false positive:**
Open the raw CSV. If dates look like `1975-07-22` and the month value is ≤ 12, the inference is wrong — IDMC cannot distinguish `YYYY-MM-DD` from `YYYY-DD-MM` when month ≤ 12.

**Action:** Document the false positive in the Notes column. Do NOT add a date transformation rule for this field unless the raw data actually has mixed formats.

### Issue 3 — Phone Field Inferred as Integer or Decimal

**Symptom:** IDMC infers Integer or Decimal data type for a phone field whose values are all digits (no dashes, parens, or spaces).

**Action:** The underlying data is string — the type inference is wrong. In CDI, wrap with `TO_CHAR(phone)` before applying `REG_REPLACE`. Add a note in CDI Transformations: "Phone inferred as numeric by IDMC profiler — TO_CHAR wraps before REG_REPLACE."

### Issue 4 — Agent Version Warning (PowerCenter 10.2.0)

**Symptom:** Session log shows Integration Service version `10.2.0 HotFix2`. This is the internal engine version used by the IDMC profiling sub-task runner — it is normal and does not indicate an outdated agent. The Secure Agent itself may be on a current release.

**Action:** None — informational only.

---

## Micro-Step Coaching Rules

1. **Orient** — one sentence on what the step does and why it matters
2. **Navigate** — tell the consultant exactly where to go, then ask what they see
3. **Act** — one action at a time; wait for response before giving the next
4. **React** — if they describe something unexpected, diagnose before continuing
5. **Verify** — confirm the outcome before closing the step
6. **Signoff** — brief summary + carry-forward note

Keep every prompt to 3–5 lines. The consultant should be typing back after every 1–2 actions.

If the consultant asks a question mid-step, answer it and bring them back with:
```
Back to Step {N}: {one-line reminder of where we were}. {Next action}?
```

---

## Common Questions

**"Should I profile production data or a sample?"**
Profile a representative sample large enough to catch low-frequency patterns. For initial demo/PoC: 100–1,000 rows of real or synthetic data is sufficient. For pre-production: profile 10,000+ rows to catch patterns that appear in < 1% of records.

**"What is Standard profiling vs. the other options?"**
Standard captures column-level stats, data types, null/distinct counts, and patterns. The other options add rule-based profiling (requires existing Cloud DQ rule specs) or value frequency analysis. Standard is correct for an initial MDM assessment — rule-based profiling comes after you know which rules to write.

**"Our source is a live database, not a flat file. Does this change anything?"**
No — the workflow is the same. Create a JDBC or native connection in IDMC Administrator → Connections. In the profiling task, select Connection (not Upload), choose the connection, then select the schema and table. The rest of the steps are identical.

**"The profiling ran but the Column Profile sheet is empty."**
This is the column count mismatch issue. See Known Issue 1 above — delete the task and recreate.

**"Do I need to profile before every deployment?"**
Yes, for any production or pre-production deployment. The Discovery Workbook Sheet 9 (Profiling Results) is a gate check in `/mdm-deploy` — it will not proceed if Sheet 9 is empty. For quick demos with known, clean data you can bypass the gate by filling Sheet 9 manually, but profiling is best practice.
