<!-- Written by scripts/write_reference.py. Do not edit by hand. -->

# The database

27 tables. NEXUS works with SQLite (the default: one file, nothing to install) and PostgreSQL (for the live site). The tables are created and brought up to date by themselves at every start; the steps are in `backend/alembic/versions/`, the newest is `0009_alerts`.

The most important rule is visible in the tables themselves: what NEXUS **finds** and what the team has **accepted** are kept apart. The analysis reads only accepted data.

## People

### `user`

A person who can sign in, with role and password hash.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `officer_id` | text | unique, may be empty |
| `name` | text |  |
| `email` | text | unique |
| `password_hash` | text | may be empty |
| `must_change_password` | yes/no |  |
| `role` | text |  |
| `is_active` | yes/no |  |
| `approved_at` | time (UTC) | may be empty |
| `last_login_at` | time (UTC) | may be empty |
| `created_at` | time (UTC) |  |
| `alerts_seen_id` | number | may be empty |
| `alerts_off` | json | may be empty |

### `user_session`

A signed-in browser. Only the SHA-256 of its key is stored.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `user_id` | number | → `user` |
| `token_hash` | text | unique |
| `created_at` | time (UTC) |  |
| `expires_at` | time (UTC) |  |

### `case_member`

Who is on the team of a case, as lead or member.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `user_id` | number | → `user` |
| `role` | text |  |
| `added_by` | number | → `user`, may be empty |
| `added_at` | time (UTC) |  |

### `audit_log`

Who did what, and when.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `user_id` | number | → `user`, may be empty |
| `action` | text |  |
| `resource_type` | text | may be empty |
| `resource_id` | text | may be empty |
| `timestamp` | time (UTC) |  |
| `metadata` | json | may be empty |

## A case and its files

### `case`

A case: number, title, status, priority, and where it stands.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_number` | text | unique |
| `title` | text |  |
| `description` | text | may be empty |
| `status` | text |  |
| `priority` | text |  |
| `is_synthetic` | yes/no |  |
| `created_by` | number | → `user`, may be empty |
| `created_at` | time (UTC) |  |
| `updated_at` | time (UTC) |  |
| `workflow_state` | text |  |
| `last_analysis_at` | time (UTC) | may be empty |

### `document`

An evidence file: name, size, SHA-256, who uploaded it, and how the reading went.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `filename` | text |  |
| `file_type` | text |  |
| `language` | text | may be empty |
| `file_size` | number | may be empty |
| `uploaded_at` | time (UTC) |  |
| `processing_status` | text |  |
| `mime_type` | text | may be empty |
| `storage_path` | text | may be empty |
| `sha256` | text | may be empty |
| `uploaded_by` | number | → `user`, may be empty |
| `processing_started_at` | time (UTC) | may be empty |
| `processing_seconds` | number | may be empty |
| `processed_at` | time (UTC) | may be empty |
| `processing_error` | text | may be empty |
| `page_count` | number | may be empty |
| `language_confidence` | number | may be empty |
| `translation_status` | text | may be empty |
| `processing_method` | text | may be empty |
| `read_as` | text | may be empty |
| `column_choice` | json | may be empty |

### `document_extraction`

The text of a file, and how it was read.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `document_id` | number | → `document`, unique |
| `source_type` | text |  |
| `raw_text` | text | may be empty |
| `pages` | json | may be empty |
| `rows` | json | may be empty |
| `stats` | json | may be empty |
| `created_at` | time (UTC) |  |
| `updated_at` | time (UTC) |  |
| `original_text` | text | may be empty |
| `normalized_text` | text | may be empty |
| `language` | text | may be empty |
| `language_confidence` | number | may be empty |
| `claims` | json | may be empty |

### `document_processing_job`

The waiting line of files to be read.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `document_id` | number | → `document`, unique |
| `case_id` | number | → `case` |
| `status` | text |  |
| `attempts` | number |  |
| `error` | text | may be empty |
| `created_at` | time (UTC) |  |
| `started_at` | time (UTC) | may be empty |
| `finished_at` | time (UTC) | may be empty |

### `case_processing_job`

One run of "read all files of this case".

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `job_id` | text | unique |
| `case_id` | number | → `case` |
| `status` | text |  |
| `current_stage` | text | may be empty |
| `total_documents` | number |  |
| `processed_documents` | number |  |
| `failed_documents` | number |  |
| `extracted_counts` | json | may be empty |
| `error` | text | may be empty |
| `created_by` | number | → `user`, may be empty |
| `created_at` | time (UTC) |  |
| `started_at` | time (UTC) | may be empty |
| `finished_at` | time (UTC) | may be empty |

### `case_snapshot`

A saved version of a case, to compare with later.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `sequence` | number |  |
| `label` | text | may be empty |
| `graph_version` | text |  |
| `payload` | json |  |
| `entity_count` | number |  |
| `relationship_count` | number |  |
| `evidence_count` | number |  |
| `created_by` | number | → `user`, may be empty |
| `created_at` | time (UTC) |  |

### `case_report`

A PDF report: number, who made it, and its SHA-256.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `number` | number |  |
| `created_by` | number | → `user`, may be empty |
| `created_at` | time (UTC) |  |
| `pages` | number | may be empty |
| `file_size` | number | may be empty |
| `sha256` | text | may be empty |
| `graph_version` | text | may be empty |
| `storage_path` | text | may be empty |

## Found, and waiting for a decision

### `entity_candidate`

Something found in a file that waits for a decision, or was decided.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `document_id` | number | → `document` |
| `entity_type` | text |  |
| `candidate_name` | text |  |
| `aliases` | json | may be empty |
| `confidence` | number | may be empty |
| `source_location` | json | may be empty |
| `details` | json | may be empty |
| `source_snippet` | text | may be empty |
| `extraction_method` | text |  |
| `status` | text |  |
| `accepted_entity_id` | number | → `entity`, may be empty |
| `decision_by` | number | → `user`, may be empty |
| `decided_at` | time (UTC) | may be empty |
| `decision_note` | text | may be empty |
| `created_at` | time (UTC) |  |

### `relationship_candidate`

The same for a link.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `document_id` | number | → `document` |
| `source_candidate_id` | number | → `entity_candidate` |
| `target_candidate_id` | number | → `entity_candidate` |
| `relationship_type` | text |  |
| `confidence` | number | may be empty |
| `details` | json | may be empty |
| `source_location` | json | may be empty |
| `source_snippet` | text | may be empty |
| `extraction_method` | text |  |
| `status` | text |  |
| `decision_by` | number | → `user`, may be empty |
| `decided_at` | time (UTC) | may be empty |
| `decision_note` | text | may be empty |
| `created_at` | time (UTC) |  |

### `entity_match_suggestion`

"Is this the same person as ...?", and the answer.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `candidate_id` | number | → `entity_candidate` |
| `rank` | number |  |
| `existing_entity_id` | number | → `entity` |
| `similarity` | number |  |
| `reasons` | json | may be empty |
| `status` | text |  |
| `decision_by` | number | → `user`, may be empty |
| `decided_at` | time (UTC) | may be empty |
| `created_at` | time (UTC) |  |

## Accepted by the team

### `entity`

An accepted person, phone, vehicle, account, place or organisation.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `entity_type` | text |  |
| `canonical_name` | text |  |
| `metadata` | json | may be empty |
| `created_at` | time (UTC) |  |

### `relationship`

An accepted link between two of them, with its direction.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `source_entity_id` | number | → `entity` |
| `target_entity_id` | number | → `entity` |
| `relationship_type` | text |  |
| `confidence` | number | may be empty |
| `metadata` | json | may be empty |
| `created_at` | time (UTC) |  |

### `evidence`

The place in a file that an accepted item or link comes from.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `document_id` | number | → `document`, may be empty |
| `evidence_type` | text |  |
| `description` | text | may be empty |
| `source_reference` | text | may be empty |
| `confidence` | number | may be empty |
| `created_at` | time (UTC) |  |

### `evidence_claim`

A statement such as "X was at Y at 18:30", for finding contradictions.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `evidence_id` | number | → `evidence` |
| `subject_entity_id` | number | → `entity`, may be empty |
| `predicate` | text |  |
| `object_entity_id` | number | → `entity`, may be empty |
| `object_value` | text | may be empty |
| `event_time` | time (UTC) | may be empty |
| `location_id` | number | → `location`, may be empty |
| `normalized_value` | text | may be empty |
| `confidence` | number | may be empty |
| `source_reference` | text | may be empty |
| `original_text` | text | may be empty |
| `language` | text | may be empty |
| `created_at` | time (UTC) |  |

### `timeline_event`

Something with a date.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `entity_id` | number | → `entity`, may be empty |
| `event_type` | text |  |
| `timestamp` | time (UTC) | may be empty |
| `location_id` | number | → `location`, may be empty |
| `description` | text | may be empty |
| `evidence_id` | number | → `evidence`, may be empty |

### `location`

A place, with coordinates when a file gives them.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `name` | text |  |
| `latitude` | number | may be empty |
| `longitude` | number | may be empty |
| `metadata` | json | may be empty |

## Results of the analysis

### `case_analysis_run`

One run of the analysis: who, when, and on which state of the data.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `analysis_id` | text | unique |
| `case_id` | number | → `case` |
| `version` | number |  |
| `status` | text |  |
| `graph_version` | text | may be empty |
| `input_document_versions` | json | may be empty |
| `findings_count` | number | may be empty |
| `duration_ms` | number | may be empty |
| `created_by` | number | → `user`, may be empty |
| `created_at` | time (UTC) |  |

### `graph_finding`

A result of the analysis, stamped with the state of the data it belongs to.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `finding_type` | text |  |
| `title` | text |  |
| `summary` | text | may be empty |
| `explanation` | json | may be empty |
| `details` | json | may be empty |
| `involved_entity_ids` | json | may be empty |
| `supporting_relationship_ids` | json | may be empty |
| `supporting_evidence_ids` | json | may be empty |
| `related_case_ids` | json | may be empty |
| `analysis_method` | text |  |
| `graph_version` | text |  |
| `status` | text |  |
| `reviewed_by` | number | → `user`, may be empty |
| `reviewed_at` | time (UTC) | may be empty |
| `review_note` | text | may be empty |
| `created_at` | time (UTC) |  |
| `updated_at` | time (UTC) |  |

### `investigation_hypothesis`

A possible explanation with its score, by the analysis or written by an investigator.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `title` | text |  |
| `description` | text | may be empty |
| `hypothesis_type` | text |  |
| `involved_entity_ids` | json | may be empty |
| `supporting_relationship_ids` | json | may be empty |
| `supporting_evidence_ids` | json | may be empty |
| `contradicting_evidence_ids` | json | may be empty |
| `supporting_finding_ids` | json | may be empty |
| `contradiction_ids` | json | may be empty |
| `analytical_score` | number |  |
| `confidence_band` | text |  |
| `score_components` | json | may be empty |
| `explanation` | json | may be empty |
| `analysis_method` | text |  |
| `graph_version` | text | may be empty |
| `status` | text |  |
| `reviewed_by` | number | → `user`, may be empty |
| `reviewed_at` | time (UTC) | may be empty |
| `review_note` | text | may be empty |
| `created_at` | time (UTC) |  |
| `updated_at` | time (UTC) |  |

## Only for the demonstration cases

### `hypothesis`

Hypotheses written down for the demonstration cases.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `title` | text |  |
| `description` | text | may be empty |
| `score` | number | may be empty |
| `status` | text |  |
| `created_at` | time (UTC) |  |

### `contradiction`

Contradictions written down for the demonstration cases.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `title` | text |  |
| `description` | text | may be empty |
| `severity` | text |  |
| `status` | text |  |
| `created_at` | time (UTC) |  |

### `investigation_gap`

Gaps written down for the demonstration cases.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `title` | text |  |
| `description` | text | may be empty |
| `priority` | text |  |
| `status` | text |  |
| `created_at` | time (UTC) |  |

### `simulation`

From an earlier version. Only filled for the demonstration cases, and no longer shown.

| Column | Type | |
|---|---|---|
| `id` | number | key |
| `case_id` | number | → `case` |
| `name` | text |  |
| `description` | text | may be empty |
| `created_by` | number | → `user`, may be empty |
| `created_at` | time (UTC) |  |
