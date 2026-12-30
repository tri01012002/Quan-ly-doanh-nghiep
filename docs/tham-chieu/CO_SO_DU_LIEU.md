# Cấu trúc cơ sở dữ liệu

> Tệp này do `python scripts/make_reference_docs.py` tạo từ mã nguồn. Không sửa tay: chạy lại lệnh sau khi đổi mã.

162 bảng. PostgreSQL khi chạy thật, SQLite khi phát triển. Mọi thay đổi cấu trúc đi qua Alembic (`alembic/versions/`).

Quy ước: khóa chính `id` là UUID; `organization_id` tách dữ liệu từng doanh nghiệp; `branch_id` là cơ sở; tiền là số nguyên đồng (`*_vnd`); thời điểm lưu giờ UTC. `*` = bắt buộc, `→` = khóa ngoại.

## access

### access_roles

A role the owner made on top of a base role, or the owner's name and description for a built-in one (same key).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `key`* varchar(32), `name`* varchar(100), `description` varchar(300), `base_role`* varchar(32), `defaults_from`* varchar(32), `business_model` varchar(16), `is_active`* boolean, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `updated_at`* datetime

### data_scopes

Whose records a role or one account reaches, where it differs from the default. ``action`` "" is viewing.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `subject_type`* varchar(8), `subject_id`* varchar(36), `resource`* varchar(32), `action`* varchar(16), `scope`* varchar(16), `branch_ids` text

### membership_branches

The branches of an account that works in several (``memberships.org_scope`` "branches").

`membership_id`* varchar(36) → memberships, `branch_id`* varchar(36) → branches

### permission_changes

One line of the permission log. Only ever added to; no foreign keys, so it outlives what it describes.

`id`* varchar(36), `organization_id`* varchar(36), `at`* datetime, `actor_user_id` varchar(36), `actor_name` varchar(200), `kind`* varchar(16), `role` varchar(32), `role_name` varchar(100), `user_id` varchar(36), `user_name` varchar(200), `target`* varchar(64), `label`* varchar(300), `before` varchar(300), `after` varchar(300), `reason` varchar(500), `status`* varchar(16)

### staff_team_members

`team_id`* varchar(36) → staff_teams, `employee_id`* varchar(36) → employees

### staff_teams

A group of staff in a branch with its leader (nhóm Massage, ca tối…).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `name`* varchar(100), `lead_employee_id` varchar(36) → employees, `is_active`* boolean, `created_at`* datetime

### user_permissions

An exception for one account: a permission given or taken away, whatever its role says.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `permission`* varchar(64), `allowed`* boolean, `reason`* varchar(500), `created_by_user_id` varchar(36) → users, `created_at`* datetime

## accounting

### accounting_connections

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `provider`* varchar(16), `enabled`* boolean, `start_day`* date, `simulate_outage`* boolean, `field_map_json` text, `sync_lock_until` datetime, `last_run_at` datetime, `updated_at`* datetime

### accounting_ledger

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `entity`* varchar(16), `external_key`* varchar(80), `remote_id`* varchar(40), `revision`* integer, `payload_json`* text, `lines_json` text, `history_json`* text, `created_at`* datetime, `updated_at`* datetime

### accounting_sync_attempts

`id`* varchar(36), `item_id`* varchar(36) → accounting_sync_items, `attempt`* integer, `at`* datetime, `ok`* boolean, `error_code` varchar(48), `message` varchar(500)

### accounting_sync_items

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `entity`* varchar(16), `source_id`* varchar(36), `source_ref`* varchar(64), `source_day` date, `revision`* integer, `payload_json`* text, `payload_hash`* varchar(64), `status`* varchar(16), `attempts`* integer, `next_attempt_at` datetime, `last_error_code` varchar(48), `last_error` varchar(500), `remote_id` varchar(40), `created_at`* datetime, `sent_at` datetime

### invoice_send_attempts

`id`* varchar(36), `invoice_id`* varchar(36) → invoices, `attempt`* integer, `at`* datetime, `user_id` varchar(36) → users, `gateway`* varchar(16), `outcome`* varchar(16), `error_code` varchar(48), `message` varchar(500), `authority_code` varchar(64)

### tax_period_events

Who did what to the figures, when and why, refusals included (an edit tried on approved figures).

`id`* varchar(36), `tax_period_id`* varchar(36) → tax_periods, `seq`* integer, `action`* varchar(24), `user_id` varchar(36) → users, `reason` varchar(500), `at`* datetime

### tax_periods

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `period`* varchar(7), `status`* varchar(16), `figures_json` text, `prepared_by_user_id` varchar(36) → users, `prepared_at` datetime, `checked_by_user_id` varchar(36) → users, `checked_at` datetime, `approved_by_user_id` varchar(36) → users, `approved_at` datetime, `updated_at`* datetime

## ai

### ai_calls

One person of a round. ``token`` is the secret part of the address the call centre reports the pressed key to.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `campaign_id`* varchar(36) → ai_campaigns, `customer_id`* varchar(36) → customers, `booking_id` varchar(36) → bookings, `dedupe_key`* varchar(80), `token`* varchar(64), `status`* varchar(16), `reason` varchar(300), `attempts`* integer, `next_try_at` datetime, `dialed_at` datetime, `provider_call_id` varchar(128), `key_pressed` varchar(8), `result` varchar(16), `finished_at` datetime, `created_at`* datetime

### ai_campaigns

A round of calls the system makes: whom, what is said, when. Runs only after a manager has started it.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `name`* varchar(200), `purpose`* varchar(24), `message`* text, `daily`* boolean, `start_hour`* integer, `end_hour`* integer, `max_attempts`* integer, `status`* varchar(16), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `started_by_user_id` varchar(36) → users, `started_at` datetime

### ai_settings

The spa's own AI key and what it may be used for. No row: the server's .env decides.

`organization_id`* varchar(36) → organizations, `api_key` text, `model`* varchar(64), `uses`* varchar(200), `daily_limit`* integer, `used_on` date, `used_count`* integer, `call_account_id` varchar(36) → call_accounts, `caller_number` varchar(32), `staff_number` varchar(32), `voice`* varchar(48), `updated_at`* datetime

### owner_tasks

Work the owner (or a manager) hands to someone from the brief, and whether it was done.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `title`* varchar(300), `detail` varchar(1000), `link` varchar(200), `assigned_user_id`* varchar(36) → users, `due_on`* date, `created_by_user_id`* varchar(36) → users, `created_at`* datetime, `done_at` datetime, `done_note` varchar(1000)

## assignment

### category_leads

A user who leads one service category, in one branch or (branch_id None) all of them.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `category`* varchar(32), `user_id`* varchar(36) → users, `branch_id` varchar(36) → branches, `created_at`* datetime

### staff_notifications

One message in a staff member's bell. Kept NOTIFICATION_RETENTION_DAYS.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `booking_id` varchar(36) → bookings, `kind`* varchar(32), `title`* varchar(200), `body` text, `link` varchar(200), `created_at`* datetime, `read_at` datetime

## audit

### config_changes

One create/update/delete of a configuration record.

`id`* varchar(36), `organization_id`* varchar(36), `branch_id` varchar(36), `user_id` varchar(36), `actor_name` varchar(200), `entity_type`* varchar(32), `entity_id`* varchar(36), `entity_label`* varchar(300), `action`* varchar(16), `changes_json`* text, `created_at`* datetime

## booking

### booking_events

Append-only history of what happened to a booking and who did it.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `booking_id`* varchar(36) → bookings, `actor_user_id` varchar(36) → users, `event_type`* varchar(32), `details_json`* text, `created_at`* datetime

### booking_reservations

A time interval a booking occupies on one employee, customer or resource.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `booking_id`* varchar(36) → bookings, `kind`* varchar(16), `key`* varchar(36), `start_at`* datetime, `end_at`* datetime

### bookings

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `service_id`* varchar(36) → services, `employee_id`* varchar(36) → employees, `start_at`* datetime, `end_at`* datetime, `block_end_at`* datetime, `status`* varchar(16), `hold_expires_at` datetime, `channel`* varchar(16), `sales_employee_id` varchar(36) → employees, `assistant_employee_id` varchar(36) → employees, `price_vnd`* bigint, `charged_vnd` bigint, `idempotency_key`* varchar(128), `request_fingerprint`* varchar(64), `version`* integer, `note` text, `work_note` text, `result_note` text, `cancel_reason` varchar(500), `needs_assignment`* boolean, `accepted_at` datetime, `created_by_user_id` varchar(36) → users, `conversation_id` varchar(36) → conversations, `created_at`* datetime, `updated_at`* datetime

## calls

### call_accounts

One call centre project / hotline set, and the secrets to verify its webhooks and fetch recordings.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `provider`* varchar(16), `display_name`* varchar(200), `webhook_key`* varchar(64), `signing_secret` text, `api_key_sid` varchar(128), `api_key_secret` text, `recording_url_prefix` varchar(300), `recording_retention_days`* integer, `scoring_enabled`* boolean, `is_active`* boolean, `created_at`* datetime

### call_agents

An agent id on the call centre (Stringee user id, extension, SIP account) → the employee.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `account_id`* varchar(36) → call_accounts, `agent_ref`* varchar(128), `employee_id`* varchar(36) → employees, `created_at`* datetime

### call_scripts

What a good call does, as weighted criteria the AI checks each transcript against.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `criteria_json`* text, `min_talk_seconds`* integer, `created_at`* datetime

### calls

One phone call from the call centre's record, matched to the employee and the customer.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `account_id`* varchar(36) → call_accounts, `provider_call_id`* varchar(128), `direction` varchar(16), `customer_phone` varchar(32), `hotline` varchar(32), `agent_ref` varchar(128), `employee_id` varchar(36) → employees, `customer_id` varchar(36) → customers, `started_at` datetime, `answered_at` datetime, `ended_at` datetime, `talk_seconds`* integer, `outcome` varchar(16), `end_cause` varchar(200), `consent_warning` varchar(32), `recording_url` varchar(500), `recording_status`* varchar(16), `recording_path` varchar(300), `recording_attempts`* integer, `transcript` text, `transcript_status`* varchar(16), `transcript_attempts`* integer, `flags_json` text, `score_status`* varchar(16), `score_pct` integer, `score_json` text, `score_model` varchar(64), `scored_at` datetime, `summary` text, `summary_source` varchar(16), `summary_by_user_id` varchar(36) → users, `processing_note` varchar(300), `created_at`* datetime

## care

### assignment_rules

Which new customers go to whom. Rules are tried by ``priority``; the first one that matches is used.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `name`* varchar(200), `priority`* integer, `branch_id` varchar(36) → branches, `source` varchar(32), `interest_words` varchar(500), `method`* varchar(16), `user_ids`* text, `position`* integer, `is_active`* boolean, `created_at`* datetime

### call_guides

What staff say on the phone: the script of each stage, tips per service group, frequent questions, answers to objections, and the recording notice. Staff see approved ones only; editing one takes the approval away.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `kind`* varchar(16), `stage` varchar(16), `category` varchar(32), `language`* varchar(8), `title`* varchar(300), `body`* text, `sort_order`* integer, `is_active`* boolean, `approved_by_user_id` varchar(36) → users, `approved_at` datetime, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `updated_at`* datetime

### care_settings

Automatic care, one row per spa. Everything is off until the owner switches it on: these are business rules the spa approves, not defaults of the software.

`organization_id`* varchar(36) → organizations, `auto_assign`* boolean, `auto_tasks`* boolean, `alerts`* boolean, `reassign`* boolean, `first_contact_minutes`* integer, `escalate_after_minutes`* integer, `retry_hours`* integer, `max_attempts`* integer, `no_reply_days`* integer, `after_visit_days`* integer, `at_risk_days`* integer, `scoring_json` text, `scoring_approved_by_user_id` varchar(36) → users, `scoring_approved_at` datetime, `started_at` datetime

### care_tasks

One thing to do for one customer by a time. Made by staff or by the system (``dedupe_key`` keeps an automatic task from being made twice).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id` varchar(36) → branches, `customer_id`* varchar(36) → customers, `booking_id` varchar(36) → bookings, `assigned_user_id` varchar(36) → users, `kind`* varchar(16), `title`* varchar(300), `due_at`* datetime, `status`* varchar(16), `attempt`* integer, `dedupe_key` varchar(120), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `alerted_at` datetime, `escalated_at` datetime, `done_at` datetime, `done_by_user_id` varchar(36) → users, `result` varchar(16), `result_note` varchar(1000)

## catalog

### resources

A room, bed, dental chair or machine that only one booking can use at a time.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `name`* varchar(200), `resource_type`* varchar(64), `is_active`* boolean, `created_at`* datetime

### service_resource_requirements

A service needs one free resource of each listed type.

`id`* varchar(36), `service_id`* varchar(36) → services, `resource_type`* varchar(64)

### services

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(32), `name`* varchar(200), `category`* varchar(32), `description` text, `duration_minutes`* integer, `buffer_minutes`* integer, `price_vnd`* bigint, `price_varies`* boolean, `price_note` varchar(200), `vat_rate` varchar(8), `commission_group` varchar(64), `is_active`* boolean, `created_at`* datetime

## commission

### booking_staff

Who took part in a service, in which role and for which part (Excel KT-004…KT-008).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `booking_id`* varchar(36) → bookings, `employee_id`* varchar(36) → employees, `role`* varchar(16), `share_bp`* integer, `created_at`* datetime

### commission_adjustments

A correction to one person's commission in a month (plus or minus), with its reason. Only while the month is open; a closed month is corrected by reopening it or by an adjustment in a later month.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `month`* varchar(7), `employee_id`* varchar(36) → employees, `role` varchar(16), `amount_vnd`* bigint, `reason`* varchar(500), `created_by_user_id` varchar(36) → users, `created_at`* datetime

### commission_lines

What one employee earned on one booking in a closed month, with the rate used.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `period_id`* varchar(36) → commission_periods, `booking_id`* varchar(36) → bookings, `employee_id`* varchar(36) → employees, `role`* varchar(16), `base_vnd`* bigint, `rule_scope` varchar(16), `kind` varchar(16), `rate_bp` integer, `amount_vnd` bigint, `commission_vnd`* bigint, `share_bp`* integer, `refund_payment_id` varchar(36) → payments, `basis` varchar(16), `revenue_vnd` bigint, `cost_vnd` bigint, `paid_vnd` bigint

### commission_payouts

Commission of an approved month paid to one person (all of it or a part). Cancelled payouts stay, marked.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `period_id`* varchar(36) → commission_periods, `month`* varchar(7), `employee_id`* varchar(36) → employees, `amount_vnd`* bigint, `method`* varchar(16), `paid_on`* date, `reference` varchar(100), `note` varchar(500), `payroll_adjustment_id` varchar(36), `paid_by_user_id` varchar(36) → users, `created_at`* datetime, `voided_at` datetime, `voided_by_user_id` varchar(36) → users, `void_reason` varchar(500)

### commission_periods

A closed month for one branch: its commission lines are frozen and no longer follow rate changes.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `month`* varchar(7), `total_vnd`* bigint, `line_count`* integer, `closed_by_user_id` varchar(36) → users, `closed_at`* datetime, `status`* varchar(16), `approved_by_user_id` varchar(36) → users, `approved_at` datetime, `approval_note` varchar(500)

### commission_rules

One rate: a percentage of the amount charged, or a fixed amount per service done or sold.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `role`* varchar(16), `service_id` varchar(36) → services, `employee_id` varchar(36) → employees, `branch_id` varchar(36) → branches, `service_group` varchar(64), `staff_status` varchar(16), `department` varchar(32), `scope_key`* varchar(200), `kind`* varchar(16), `rate_bp` integer, `amount_vnd` bigint, `tiers` text, `base`* varchar(16), `effective_from`* date, `created_at`* datetime, `updated_at`* datetime

## conversation

### channel_accounts

A connected Facebook Page, Zalo OA, ZNS sender or website widget.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `channel`* varchar(16), `external_id`* varchar(128), `display_name`* varchar(200), `access_token` text, `config_json`* text, `ai_enabled`* boolean, `is_active`* boolean, `created_at`* datetime

### conversations

One chat thread with one person on one channel account.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `channel_account_id`* varchar(36) → channel_accounts, `channel`* varchar(16), `external_user_id`* varchar(128), `display_name` varchar(200), `customer_id` varchar(36) → customers, `mode`* varchar(8), `status`* varchar(8), `needs_human`* boolean, `handoff_reason` varchar(64), `assigned_user_id` varchar(36) → users, `state_json`* text, `lease_until` datetime, `lease_token` varchar(36), `web_token_hash` varchar(64), `message_seq`* integer, `last_inbound_at` datetime, `last_message_at` datetime, `created_at`* datetime

### knowledge_articles

FAQ, policies and service descriptions the assistant may quote. Prices never live here.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `title`* varchar(300), `body`* text, `tags`* varchar(500), `is_active`* boolean, `effective_from` date, `effective_to` date, `version`* integer, `audience`* varchar(16), `roles`* varchar(200), `updated_at`* datetime

### messages

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `conversation_id`* varchar(36) → conversations, `seq`* integer, `direction`* varchar(4), `sender_type`* varchar(8), `sender_user_id` varchar(36) → users, `text`* text, `external_id` varchar(128), `processed_at` datetime, `delivery_status`* varchar(16), `meta_json`* text, `created_at`* datetime

### outbound_messages

Durable outbox: everything sent to a channel goes through here and is retried on failure.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `channel_account_id`* varchar(36) → channel_accounts, `channel`* varchar(16), `recipient`* varchar(128), `kind`* varchar(32), `payload_json`* text, `message_id` varchar(36) → messages, `booking_id` varchar(36) → bookings, `idempotency_key`* varchar(160), `status`* varchar(8), `attempts`* integer, `next_attempt_at`* datetime, `last_error` varchar(500), `external_id` varchar(128), `sent_at` datetime, `created_at`* datetime

## crm

### customer_activities

Care history: notes, calls, and automatic entries for status / owner / tier changes.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `customer_id`* varchar(36) → customers, `user_id` varchar(36) → users, `actor_name` varchar(200), `kind`* varchar(16), `body`* text, `created_at`* datetime, `edited_at` datetime

### customer_merge_requests

Two records of one person: someone asks, a manager approves, then the duplicate's history moves to the record kept and the duplicate is hidden (never deleted). ``snapshot_json``: both records as they were.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `keep_id`* varchar(36) → customers, `merge_id`* varchar(36) → customers, `reason`* varchar(500), `status`* varchar(16), `requested_by_user_id` varchar(36) → users, `requested_at`* datetime, `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` varchar(500), `moved_json` text, `snapshot_json` text

### customer_notes

A contact or remark on the customer's timeline: a call, a message, a visit, a note, a stage change.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `customer_id`* varchar(36) → customers, `kind`* varchar(16), `body`* text, `author_user_id` varchar(36) → users, `created_at`* datetime

### customers

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `full_name`* varchar(200), `phone`* varchar(32), `email` varchar(254), `gender` varchar(16), `address` varchar(300), `date_of_birth` date, `source`* varchar(32), `marketing_consent`* boolean, `consent_updated_at` datetime, `do_not_contact`* boolean, `notes` text, `lead_status`* varchar(16), `tier`* varchar(16), `interest` varchar(200), `assigned_user_id` varchar(36) → users, `branch_id` varchar(36) → branches, `next_follow_up_on` date, `last_activity_at` datetime, `code` varchar(16), `collaborator_id` varchar(36) → employees, `referrer_employee_id` varchar(36) → employees, `deleted_at` datetime, `deleted_by_user_id` varchar(36) → users, `delete_reason` varchar(500), `merged_into_id` varchar(36) → customers, `created_at`* datetime, `country` varchar(2), `language` varchar(5), `timezone` varchar(64), `campaign` varchar(120), `lead_stage`* varchar(16), `follow_up_at` datetime, `lost_reason` varchar(300), `last_contacted_at` datetime, `health_consent_at` datetime, `campaign_id` varchar(36)

### record_files

A photo or document on a service record (before / after, X-ray, consent form). On disk under DRIVE_DIR.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `record_id`* varchar(36) → service_records, `name`* varchar(200), `content_type`* varchar(100), `size_bytes`* bigint, `sha256`* varchar(64), `uploaded_by_user_id` varchar(36) → users, `created_at`* datetime

### service_records

What was found and done at one visit. Health data: encrypted at rest, read by clinical staff only, kept only with the customer's consent, editable by its author for EDIT_HOURS then fixed (corrections are new records).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `booking_id` varchar(36) → bookings, `category`* varchar(16), `record_day`* date, `title`* varchar(200), `findings` text, `treatment` text, `advice` text, `chart` text, `employee_id` varchar(36) → employees, `author_user_id`* varchar(36) → users, `created_at`* datetime, `updated_at` datetime

## customer_app

### customer_app_accounts

A customer who signed in to the app and agreed to the data-processing terms.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `customer_id`* varchar(36) → customers, `consent_version`* integer, `consent_at`* datetime, `health_consent_at` datetime, `token_version`* integer, `last_login_at` datetime, `closed_at` datetime, `created_at`* datetime

### customer_app_settings

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `enabled`* boolean, `cancel_cutoff_hours`* integer, `max_upcoming_bookings`* integer, `updated_at`* datetime

### customer_otps

A sign-in code sent by SMS. Only a hash is kept; it works once, for a few minutes, a few tries.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `phone`* varchar(32), `code_hash`* varchar(64), `ip` varchar(64), `created_at`* datetime, `expires_at`* datetime, `attempts`* integer, `used_at` datetime

## daily_report

### daily_reports

One day's report for the whole spa: the figures, the text sent, and whether AI wrote the comment.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `day`* date, `facts_json`* text, `text`* text, `comment_source`* varchar(16), `comment_note` varchar(300), `created_at`* datetime

### report_link_codes

Short-lived code a user sends to the Zalo OA to receive the report there.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `code`* varchar(12), `expires_at`* datetime, `used_at` datetime

### report_recipients

A staff member's own Zalo account, linked by sending a one-time code to the spa's Zalo OA.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `channel_account_id`* varchar(36) → channel_accounts, `external_user_id`* varchar(128), `is_active`* boolean, `created_at`* datetime

## devices

### attendance_device_punches

One punch as the device sent it, kept even when it changed nothing (the result says why).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `device_id`* varchar(36) → attendance_devices, `pin`* varchar(32), `punched_at`* datetime, `status_code` integer, `verify_code` integer, `source`* varchar(8), `employee_id` varchar(36) → employees, `result`* varchar(16), `attendance_id` varchar(36) → attendance, `note` text, `received_at`* datetime

### attendance_device_users

A user number (PIN) enrolled on the device → the employee.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `device_id`* varchar(36) → attendance_devices, `pin`* varchar(32), `employee_id`* varchar(36) → employees, `created_at`* datetime

### attendance_devices

A time clock at a branch, known by its serial number (SN), sending punches to /iclock/cdata.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `serial_number`* varchar(64), `display_name`* varchar(200), `allowed_ips` varchar(500), `is_active`* boolean, `last_seen_at` datetime, `last_seen_ip` varchar(64), `rejected_count`* integer, `last_rejected_ip` varchar(64), `attlog_stamp` varchar(32), `created_at`* datetime

## feedback

### booking_ratings

The customer's score for one service and the person who did it. Scores of 3 or less ask a manager to call the customer back; ``followed_up_*`` records that someone did.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `request_id`* varchar(36) → feedback_requests, `booking_id`* varchar(36) → bookings, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `service_id`* varchar(36) → services, `rating` integer, `comment` text, `rated_at` datetime, `needs_follow_up`* boolean, `followed_up_at` datetime, `followed_up_by_user_id` varchar(36) → users, `follow_up_note` text

### feedback_requests

The link a customer gets a few hours after their visit. ``token`` is the secret in the link: whoever has it can rate this visit, once, until ``expires_at``. ``skip_reason`` is set when no message went out (customer asked not to be contacted, ZNS template or public address not set).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `visit_day`* date, `token`* varchar(64), `skip_reason` varchar(64), `created_at`* datetime, `expires_at`* datetime, `opened_at` datetime, `submitted_at` datetime

## finance

### cash_closings

Counting the drawer at the end of a shift or day. Covers every payment since the previous closing; ``kept_cash_vnd`` stays in the drawer as the next opening cash, the rest is handed over.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `closed_at`* datetime, `closed_by_user_id`* varchar(36) → users, `period_start` datetime, `opening_cash_vnd`* bigint, `cash_in_vnd`* bigint, `cash_out_vnd`* bigint, `cash_expenses_vnd`* bigint, `expected_cash_vnd`* bigint, `counted_cash_vnd`* bigint, `kept_cash_vnd`* bigint, `transfer_vnd`* bigint, `card_vnd`* bigint, `ewallet_vnd`* bigint, `payment_count`* integer, `unconfirmed_count`* integer, `note` varchar(500)

### document_counters

Last number used for a document type in a year: receipts PT2026-00001, refunds PC2026-00001.

`organization_id`* varchar(36) → organizations, `doc_type`* varchar(16), `year`* integer, `last_number`* integer

### payments

Money received from (``payment``) or given back to (``refund``) a customer, with its receipt number. Optionally against a plan (deposit, installment) or a booking. Transfers, cards and e-wallets are ``confirmed`` once someone has seen them on the bank statement.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `plan_id` varchar(36) → treatment_plans, `booking_id` varchar(36) → bookings, `kind`* varchar(16), `purpose`* varchar(16), `method`* varchar(16), `amount_vnd`* bigint, `receipt_no`* varchar(32), `reference` varchar(100), `note` varchar(500), `received_at`* datetime, `received_by_user_id`* varchar(36) → users, `confirmed_at` datetime, `confirmed_by_user_id` varchar(36) → users, `cash_closing_id` varchar(36) → cash_closings, `voided_at` datetime, `voided_by_user_id` varchar(36) → users, `void_reason` varchar(500)

### plan_installments

Agreed payment schedule of a plan (deposit, then monthly). The amounts add up to the plan value; what is due by a day and not paid is overdue.

`id`* varchar(36), `plan_id`* varchar(36) → treatment_plans, `due_day`* date, `amount_vnd`* bigint, `note` varchar(200)

### refund_requests

Giving money back needs two people: someone asks (front desk, accountant, manager) with a reason, someone else approves (owner, manager, chief accountant; the owner may approve their own). Approval makes the refund receipt (Payment kind ``refund``); until then nothing changes in balances or the drawer.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `plan_id` varchar(36) → treatment_plans, `method`* varchar(16), `amount_vnd`* bigint, `reason`* varchar(500), `reference` varchar(100), `status`* varchar(16), `requested_at`* datetime, `requested_by_user_id`* varchar(36) → users, `decided_at` datetime, `decided_by_user_id` varchar(36) → users, `decision_note` varchar(500), `payment_id` varchar(36) → payments, `booking_id` varchar(36) → bookings

### sales_entries

One line of the sales book (doanh số) of a plan line: plus on the day it is sold, plus or minus on the day its price changes, minus on the day it is cancelled. Written by spa.services.sales_book, never changed afterwards: the entries of a line add up to what it is sold for now, and past months keep their figures.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `plan_id`* varchar(36) → treatment_plans, `item_id`* varchar(36) → treatment_plan_items, `kind`* varchar(16), `amount_vnd`* bigint, `recorded_at`* datetime, `quantity` integer, `unit_price_vnd` bigint

### treatment_plan_items

One line of a plan: a service, which teeth, how many, at what price. Marked ``done`` when the work is performed: from then on it is owed. ``booking_id`` links the appointment it was done in, so that booking is not charged a second time (and its commission follows the plan price).

`id`* varchar(36), `plan_id`* varchar(36) → treatment_plans, `service_id`* varchar(36) → services, `description` varchar(200), `tooth` varchar(64), `quantity`* integer, `unit_price_vnd`* bigint, `discount_vnd`* bigint, `status`* varchar(16), `sort_order`* integer, `added_by_user_id` varchar(36) → users, `done_at` datetime, `done_by_user_id` varchar(36) → users, `employee_id` varchar(36) → employees, `booking_id` varchar(36) → bookings, `booking_charge_before_vnd` bigint, `work_note` text, `result_note` text, `started_at` datetime

### treatment_plan_versions

A copy of a quote as the customer saw it: made when it is sent, or when it is accepted at the desk without having been sent. ``snapshot`` (JSON) has the title, lines with their prices and the total.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `plan_id`* varchar(36) → treatment_plans, `version`* integer, `reason`* varchar(16), `total_vnd`* bigint, `valid_until` date, `snapshot`* text, `created_at`* datetime, `created_by_user_id` varchar(36) → users

### treatment_plans

A quote for a course of treatment (braces, implants, several fillings). ``draft`` is the quote; ``accepted`` when the customer agrees: then they can pay against it and items get done; ``completed`` when no item is left planned. Its value is the sum of its items that are not cancelled.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `title`* varchar(200), `doctor_employee_id` varchar(36) → employees, `status`* varchar(16), `note` text, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `accepted_at` datetime, `closed_at` datetime, `cancel_reason` varchar(500), `version`* integer, `sent_at` datetime, `sent_by_user_id` varchar(36) → users, `valid_until` date, `accepted_version` integer, `package_id` varchar(36), `expires_on` date, `assistant_employee_id` varchar(36), `sales_by_stage`* boolean

## governance

### assistant_queries

A question to the internal assistant, what it answered from, or why it refused.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `question`* varchar(1000), `topic` varchar(32), `status`* varchar(16), `answer`* text, `sources_json`* text, `used_ai`* boolean, `created_at`* datetime

### companies

A legal company (and its brand) that runs one or more branches. ``Branch.company_id`` points here.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `name`* varchar(200), `brand` varchar(200), `tax_code` varchar(20), `address` varchar(500), `phone` varchar(32), `email` varchar(254), `website` varchar(300), `is_active`* boolean, `created_at`* datetime

### data_access_logs

Who opened a customer, a treatment record or a file, or took data out, and when. Written once per person, item and 10 minutes. Kept ACCESS_LOG_DAYS.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id` varchar(36) → users, `action`* varchar(32), `entity_id` varchar(64), `label` varchar(300), `rows` integer, `ip` varchar(64), `created_at`* datetime

### discount_requests

A discount above the free limit on a quote line: asked by staff and decided by a manager, or given by a manager directly (recorded as approved). Approving it is what changes the line.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `plan_id`* varchar(36) → treatment_plans, `item_id`* varchar(36) → treatment_plan_items, `gross_vnd`* bigint, `discount_vnd`* bigint, `reason`* varchar(500), `status`* varchar(16), `requested_by_user_id` varchar(36) → users, `requested_at`* datetime, `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` varchar(500)

### kpi_targets

A monthly target for one metric of the dashboard, for the whole system, a branch, a department or a person. Only approved targets are compared with the results; a new figure is a new row, so the history stays.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `month`* varchar(7), `metric`* varchar(32), `branch_id` varchar(36) → branches, `department` varchar(32), `employee_id` varchar(36) → employees, `target_value`* bigint, `note` varchar(500), `status`* varchar(16), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` varchar(500)

### metric_approvals

The owner approved the metric formulas as they were written (``definitions_hash``). When the formulas in the code change, the hash no longer matches and the dashboard says they wait for approval.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `definitions_hash`* varchar(64), `version`* integer, `note` varchar(500), `approved_by_user_id` varchar(36) → users, `approved_at`* datetime

### security_alerts

Something unusual that the owner has to look at; closed with a note saying what it was.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `kind`* varchar(32), `user_id` varchar(36) → users, `dedupe_key`* varchar(200), `detail`* varchar(500), `created_at`* datetime, `resolved_at` datetime, `resolved_by_user_id` varchar(36) → users, `resolution` varchar(500)

### security_settings

What counts as unusual access to customer data (one row per spa; without a row the defaults apply).

`organization_id`* varchar(36) → organizations, `alerts_enabled`* boolean, `max_customers_per_hour`* integer, `max_export_rows`* integer, `max_failed_logins`* integer, `work_start_hour`* integer, `work_end_hour`* integer, `hide_phones`* boolean, `watermark`* boolean, `block_copy`* boolean, `lock_minutes`* integer

## hr

### attendance

One check-in/check-out pair. Late/early minutes are computed against the shift.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `employee_id`* varchar(36) → employees, `shift_id` varchar(36) → shifts, `check_in_at`* datetime, `check_out_at` datetime, `method`* varchar(16), `late_minutes`* integer, `early_leave_minutes`* integer, `recorded_by_user_id` varchar(36) → users, `note` text

### certifications

Practising licences and certificates (dental licence, laser, tattoo...).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `employee_id`* varchar(36) → employees, `name`* varchar(200), `number` varchar(100), `issued_on` date, `expires_on` date

### employee_branches

A branch somebody works at in turns, beside their own (``employees.branch_id``).

`employee_id`* varchar(36) → employees, `branch_id`* varchar(36) → branches

### employee_skills

Which services an employee is qualified to perform (skill matrix).

`id`* varchar(36), `employee_id`* varchar(36) → employees, `service_id`* varchar(36) → services, `level`* integer

### employees

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `user_id` varchar(36) → users, `code`* varchar(32), `full_name`* varchar(200), `phone` varchar(32), `department`* varchar(32), `job_title` varchar(100), `hired_on` date, `probation_until` date, `annual_leave_days`* integer, `business_models` varchar(64), `is_active`* boolean, `created_at`* datetime

### leave_events

History of a leave request: who did what, with the request before and after. Never edited or deleted.

`id`* varchar(36), `request_id`* varchar(36) → leave_requests, `seq`* integer, `action`* varchar(16), `user_id` varchar(36) → users, `actor_name` varchar(200), `changes_json` text, `note` text, `created_at`* datetime

### leave_files

A paper attached to a leave request (hospital note). On disk under a random name, read only through the API.

`id`* varchar(36), `request_id`* varchar(36) → leave_requests, `filename`* varchar(200), `content_type`* varchar(100), `size_bytes`* integer, `storage_key`* varchar(200), `uploaded_by_user_id` varchar(36) → users, `uploaded_at`* datetime

### leave_policies

The spa's rules on leave. ``independent_approval``: whoever entered or corrected a request does not approve it.

`organization_id`* varchar(36) → organizations, `independent_approval`* boolean, `updated_by_user_id` varchar(36) → users, `updated_at`* datetime

### leave_requests

Days off, or half of one day (``day_part``: the half taken off), in the branch's calendar.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `leave_type`* varchar(16), `start_day`* date, `end_day`* date, `days`* float, `day_part` varchar(2), `reason` text, `status`* varchar(16), `requested_by_user_id` varchar(36) → users, `created_at`* datetime, `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` text, `edited_by_user_id` varchar(36), `updated_at` datetime

### shifts

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `start_at`* datetime, `end_at`* datetime, `status`* varchar(16), `note` varchar(500), `leave_request_id` varchar(36), `created_at`* datetime

### timesheet_adjustments

One employee's day corrected by hand in the timesheet; payroll counts it like the timesheet does.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `day`* date, `code`* varchar(16), `reason`* varchar(500), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `updated_at`* datetime

## inventory

### expenses

Phiếu chi: money paid out. Cash comes out of the front-desk drawer and is counted at closing. Category "supplier" pays what is owed for goods or lab work (not a new cost: the cost is the goods).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `voucher_no`* varchar(32), `category`* varchar(16), `description`* varchar(500), `amount_vnd`* bigint, `method`* varchar(16), `paid_at`* datetime, `period`* varchar(7), `supplier_id` varchar(36) → suppliers, `recurring_id` varchar(36) → recurring_expenses, `reference` varchar(100), `vat_vnd`* bigint, `recorded_by_user_id`* varchar(36) → users, `cash_closing_id` varchar(36) → cash_closings, `voided_at` datetime, `voided_by_user_id` varchar(36) → users, `void_reason` varchar(500)

### goods_receipts

Phiếu nhập kho: goods delivered by a supplier, with the supplier's invoice number. Its total is owed to the supplier until paid (an expense in the "supplier" category).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `supplier_id`* varchar(36) → suppliers, `receipt_no`* varchar(32), `invoice_no` varchar(64), `received_at`* datetime, `received_by_user_id`* varchar(36) → users, `total_vnd`* bigint, `vat_vnd`* bigint, `note` varchar(500), `voided_at` datetime, `voided_by_user_id` varchar(36) → users, `void_reason` varchar(500)

### lab_orders

Work sent to a dental lab (crown, bridge, denture, aligner) for a patient: when it is due back, what it costs. The cost is owed to the lab once the work comes back.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `supplier_id`* varchar(36) → suppliers, `customer_id`* varchar(36) → customers, `plan_item_id` varchar(36) → treatment_plan_items, `doctor_employee_id` varchar(36) → employees, `description`* varchar(200), `tooth` varchar(64), `shade` varchar(32), `cost_vnd`* bigint, `status`* varchar(16), `sent_at`* datetime, `due_day`* date, `received_at` datetime, `fitted_at` datetime, `remake_of_id` varchar(36) → lab_orders, `remake_reason` varchar(500), `note` varchar(500), `created_by_user_id` varchar(36) → users

### materials

Something kept in stock: composite, anaesthetic, gloves, implant fixtures. ``track_lots``: every unit is received with a lot / serial number and the system records which patient got which one.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(32), `name`* varchar(200), `unit`* varchar(32), `category`* varchar(16), `track_lots`* boolean, `min_stock_milli`* bigint, `last_cost_vnd`* bigint, `is_active`* boolean, `created_at`* datetime

### recurring_expenses

A cost that comes back every month (rent, internet, software): listed as "to pay" until recorded.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `name`* varchar(200), `category`* varchar(16), `amount_vnd`* bigint, `day_of_month`* integer, `method`* varchar(16), `supplier_id` varchar(36) → suppliers, `is_active`* boolean

### service_materials

Standard usage (định mức): one unit of the service uses this much of the material. Taken from stock automatically when the service is done.

`service_id`* varchar(36) → services, `material_id`* varchar(36) → materials, `quantity_milli`* bigint

### stock_lots

One delivered batch of a material at one branch: lot / serial number, expiry, cost, what is left.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `material_id`* varchar(36) → materials, `goods_receipt_id` varchar(36) → goods_receipts, `lot_no` varchar(64), `expiry_day` date, `unit_cost_vnd`* bigint, `quantity_milli`* bigint, `left_milli`* bigint, `received_at`* datetime

### stock_movements

Every change of stock, signed: received (+), used (−), returned (+, a use undone), adjusted by a count (±), voided receipt (−). ``cost_vnd`` is the value moved (positive), for the cost of services.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `material_id`* varchar(36) → materials, `lot_id` varchar(36) → stock_lots, `kind`* varchar(16), `quantity_milli`* bigint, `cost_vnd`* bigint, `at`* datetime, `user_id` varchar(36) → users, `booking_id` varchar(36) → bookings, `plan_item_id` varchar(36) → treatment_plan_items, `customer_id` varchar(36) → customers, `service_id` varchar(36) → services, `reason` varchar(32), `note` varchar(500)

### suppliers

Who the clinic buys from: material dealers, dental labs, anyone else paid regularly.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `name`* varchar(200), `kind`* varchar(16), `phone` varchar(32), `tax_code` varchar(20), `address` varchar(500), `note` varchar(500), `is_active`* boolean, `created_at`* datetime

## invoice

### invoice_lines

One line. ``booking_id`` / ``plan_item_id`` mark the work it bills, so nothing is billed twice.

`id`* varchar(36), `invoice_id`* varchar(36) → invoices, `position`* integer, `service_id` varchar(36) → services, `code` varchar(32), `name`* varchar(500), `unit`* varchar(32), `quantity`* integer, `list_amount_vnd`* bigint, `amount_vnd`* bigint, `vat_rate`* varchar(8), `unit_price_vnd`* bigint, `discount_vnd`* bigint, `net_vnd`* bigint, `tax_vnd`* bigint, `booking_id` varchar(36) → bookings, `plan_item_id` varchar(36) → treatment_plan_items, `work_day` date

### invoice_series

Running invoice numbers: one sequence per symbol (template + year + letters), from 1 each year.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `template`* varchar(1), `symbol`* varchar(6), `last_number`* integer

### invoice_settings

The seller as printed on every invoice, the defaults and the signing certificate (one per company).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `legal_name`* varchar(400), `tax_code`* varchar(14), `address`* varchar(400), `phone` varchar(32), `email` varchar(200), `bank_account` varchar(64), `bank_name` varchar(200), `series_letters`* varchar(2), `prices_include_vat`* boolean, `vat_dental`* varchar(8), `vat_spa`* varchar(8), `vat_aesthetic`* varchar(8), `vat_other`* varchar(8), `cit_rate`* integer, `start_day`* date, `gateway`* varchar(16), `certificate_p12` text, `certificate_password` text, `certificate_subject` varchar(500), `certificate_serial` varchar(80), `certificate_issuer` varchar(500), `certificate_not_after` datetime, `certificate_is_test`* boolean, `api_url` varchar(300), `api_token` text, `auto_issue`* varchar(16), `auto_summary`* boolean, `auto_summary_time`* varchar(5), `auto_lock_until` datetime, `updated_at`* datetime

### invoices

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `kind`* varchar(16), `status`* varchar(16), `related_invoice_id` varchar(36) → invoices, `correction_reason` varchar(500), `agreement_note` varchar(500), `summary_day` date, `template`* varchar(1), `symbol` varchar(6), `number` integer, `issue_day` date, `customer_id` varchar(36) → customers, `buyer_name` varchar(200), `buyer_company` varchar(400), `buyer_tax_code` varchar(14), `buyer_id_number` varchar(12), `buyer_address` varchar(400), `buyer_email` varchar(200), `buyer_phone` varchar(32), `payment_method`* varchar(32), `note` varchar(500), `subtotal_vnd`* bigint, `vat_vnd`* bigint, `total_vnd`* bigint, `xml` text, `gateway` varchar(16), `is_test`* boolean, `authority_code` varchar(64), `gateway_message` varchar(500), `gateway_error_code` varchar(48), `lookup_code`* varchar(16), `is_auto`* boolean, `next_send_at` datetime, `created_by_user_id`* varchar(36) → users, `created_at`* datetime, `signed_by_user_id` varchar(36) → users, `signed_at` datetime, `sent_at` datetime, `coded_at` datetime

## marketing

### content_events

History of a piece of content: who changed or decided what. ``snapshot`` keeps the text before a change.

`id`* varchar(36), `content_id`* varchar(36) → content_items, `user_id` varchar(36) → users, `action`* varchar(32), `note` varchar(1000), `snapshot` text, `created_at`* datetime

### content_items

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(32), `campaign_id` varchar(36) → marketing_campaigns, `branch_id` varchar(36) → branches, `title`* varchar(300), `kind`* varchar(16), `platforms`* varchar(200), `status`* varchar(16), `idea` text, `script` text, `body` text, `visual_brief` text, `files` text, `file_format` varchar(200), `ai_tools` varchar(300), `licence_note` varchar(500), `is_medical`* boolean, `shows_patient`* boolean, `patient_consent_ref` varchar(300), `owner_user_id` varchar(36) → users, `due_on` date, `publish_on` date, `reviewed_by_user_id` varchar(36) → users, `reviewed_at` datetime, `approved_by_user_id` varchar(36) → users, `approved_at` datetime, `published_at` datetime, `published_url` varchar(500), `reusable`* boolean, `version`* integer, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `updated_at`* datetime

### content_metrics

Results of one published piece on one platform and day, typed in from the platform's own statistics.

`id`* varchar(36), `content_id`* varchar(36) → content_items, `platform`* varchar(16), `day`* date, `reach`* bigint, `impressions`* bigint, `interactions`* bigint, `video_views`* bigint, `visits`* bigint, `cost_vnd`* bigint, `entered_by_user_id` varchar(36) → users, `entered_at`* datetime

### content_steps

One stage of making a piece of content: who does it, by when, and what came out of it.

`id`* varchar(36), `content_id`* varchar(36) → content_items, `step`* varchar(16), `owner_user_id` varchar(36) → users, `due_on` date, `output` varchar(1000), `done_at` datetime, `done_by_user_id` varchar(36) → users

### landing_pages

A public page of the brand (/l/&lt;slug>) with a form: what a visitor sends becomes a customer in the CRM.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `slug`* varchar(80), `title`* varchar(200), `brand` varchar(200), `intro` text, `body` text, `theme`* varchar(16), `branch_id` varchar(36) → branches, `company_id` varchar(36) → companies, `campaign_id` varchar(36) → marketing_campaigns, `service_ids`* text, `show_prices`* boolean, `show_team`* boolean, `legal_text` text, `privacy_text`* text, `button_label`* varchar(60), `thank_you`* varchar(500), `is_published`* boolean, `created_by_user_id` varchar(36) → users, `created_at`* datetime

### landing_visits

How many times a page was opened and its form sent, per day (no cookies, no visitor data).

`id`* varchar(36), `page_id`* varchar(36) → landing_pages, `day`* date, `source`* varchar(64), `views`* integer, `leads`* integer

### lead_submissions

A form sent from a landing page: what they wrote, where they came from, and which customer it became.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `page_id`* varchar(36) → landing_pages, `campaign_id` varchar(36) → marketing_campaigns, `customer_id`* varchar(36) → customers, `is_new_customer`* boolean, `message` text, `utm_source` varchar(100), `utm_medium` varchar(100), `utm_campaign` varchar(100), `consent_text`* text, `created_at`* datetime

### marketing_campaigns

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(32), `name`* varchar(200), `company_id` varchar(36) → companies, `branch_id` varchar(36) → branches, `objective` text, `audience` text, `positioning` text, `message` text, `platforms`* varchar(200), `start_day`* date, `end_day`* date, `budget_vnd`* bigint, `resources` text, `target_leads` integer, `target_bookings` integer, `target_revenue_vnd` bigint, `owner_user_id` varchar(36) → users, `status`* varchar(16), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` varchar(500)

### page_comments

A comment on a post of the fanpage, followed until someone answers it on Facebook.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `channel_account_id`* varchar(36) → channel_accounts, `external_id`* varchar(128), `post_id` varchar(128), `author_name` varchar(200), `text`* text, `status`* varchar(16), `assigned_user_id` varchar(36) → users, `customer_id` varchar(36) → customers, `created_at`* datetime, `handled_at` datetime, `handled_by_user_id` varchar(36) → users, `note` varchar(500)

## operations

### automation_rules

Whether one automation runs for this spa, and its settings. No row: the default (on).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `key`* varchar(32), `enabled`* boolean, `config_json`* text, `pause_reason` varchar(300), `changed_by_user_id` varchar(36) → users, `changed_at`* datetime

### automation_runs

One event handled by one automation. ``event_key`` is unique per automation, so the same event delivered twice (a webhook sent again, two workers) is handled once.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `key`* varchar(32), `event_key`* varchar(160), `status`* varchar(16), `detail` varchar(500), `customer_id` varchar(36) → customers, `created_at`* datetime

### backup_runs

Every backup try, kept in the database so a failure shows on the system page and not only in a log file.

`id`* varchar(36), `ok`* boolean, `file` varchar(200), `size_bytes` bigint, `message` varchar(500), `seconds`* integer, `created_at`* datetime

### channel_metrics

Reach, visits and cost of one source in one month, typed in from the platform's own report (Facebook Ads, TikTok, Google). Leads, bookings and revenue are never typed in: they come from the CRM.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `month`* varchar(7), `source`* varchar(32), `reach`* integer, `visits`* integer, `cost_vnd`* bigint, `updated_by_user_id` varchar(36) → users, `updated_at`* datetime

### customer_invoice_profiles

What this customer wants on every invoice: their company, or no automatic invoice at all.

`customer_id`* varchar(36) → customers, `organization_id`* varchar(36) → organizations, `buyer_name` varchar(200), `buyer_company` varchar(400), `buyer_tax_code` varchar(14), `buyer_address` varchar(400), `buyer_email` varchar(200), `auto_invoice`* boolean, `updated_at`* datetime

### site_article_events

History of a content item: who moved, changed or approved what, and the text of that version.

`id`* varchar(36), `item_id`* varchar(36) → site_articles, `seq`* integer, `version`* integer, `action`* varchar(32), `note` varchar(500), `title` varchar(300), `body` text, `user_id` varchar(36) → users, `created_at`* datetime

### site_articles

One piece of content from idea to publishing. Two people approve; a change after approval is a new version that must be approved again; medical content also needs a doctor. A translation remembers which version of the original it was made from.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(16), `title`* varchar(300), `kind`* varchar(16), `channel` varchar(32), `language`* varchar(5), `brief` text, `kpi` varchar(500), `body`* text, `owner_user_id` varchar(36) → users, `deadline` date, `stage`* varchar(16), `version`* integer, `approved_version` integer, `first_approver_id` varchar(36) → users, `final_approver_id` varchar(36) → users, `is_medical`* boolean, `medical_version` integer, `medical_approver_id` varchar(36) → users, `uses_ai`* boolean, `license_note` text, `file_id` varchar(36) → drive_files, `source_item_id` varchar(36) → site_articles, `source_version` integer, `show_on_site`* boolean, `published_at` datetime, `published_version` integer, `published_title` varchar(300), `published_body` text, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `updated_at`* datetime

### ticket_events

`id`* varchar(36), `ticket_id`* varchar(36) → tickets, `seq`* integer, `from_status` varchar(16), `to_status` varchar(16), `note` varchar(1000), `user_id` varchar(36) → users, `created_at`* datetime

### tickets

Acceptance and handover paperwork: a defect, a change request, something handed over, an incident, or one module's acceptance. What each kind may do next is in spa.services.tickets.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(16), `kind`* varchar(16), `title`* varchar(300), `description`* text, `module` varchar(100), `clause` varchar(32), `severity` varchar(16), `status`* varchar(16), `owner_user_id` varchar(36) → users, `deadline` date, `details_json`* text, `reopened`* integer, `created_by_user_id` varchar(36) → users, `approved_by_user_id` varchar(36) → users, `approved_at` datetime, `created_at`* datetime, `updated_at`* datetime

### web_leads

A form sent from the website, kept as sent. ``submission_key`` makes pressing Send twice one lead.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id` varchar(36) → branches, `submission_key`* varchar(80), `status`* varchar(16), `customer_id` varchar(36) → customers, `full_name`* varchar(200), `phone`* varchar(32), `email` varchar(254), `country` varchar(2), `language`* varchar(5), `interest` varchar(200), `message` text, `source`* varchar(32), `campaign` varchar(120), `page` varchar(300), `spam_reason` varchar(64), `created_at`* datetime

### web_post_likes

One visitor found one article of the massage website helpful. ``visitor`` is a hash of a random cookie.

`organization_id`* varchar(36) → organizations, `slug`* varchar(160), `visitor`* varchar(64), `created_at`* datetime

## org

### branches

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `name`* varchar(200), `address` varchar(500), `phone` varchar(32), `timezone`* varchar(64), `google_review_url` varchar(500), `business_models`* varchar(64), `is_active`* boolean, `deleted_at` datetime, `delete_reason` varchar(300), `created_at`* datetime, `email` varchar(254), `opening_hours` text, `company_id` varchar(36)

### memberships

A user's role inside one organization, optionally limited to one branch.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `role`* varchar(32), `branch_id` varchar(36) → branches, `status`* varchar(16), `created_at`* datetime, `org_scope`* varchar(16), `scope_ref` varchar(200), `access_role` varchar(32)

### organizations

`id`* varchar(36), `name`* varchar(200), `status`* varchar(16), `daily_report_enabled`* boolean, `daily_report_time`* varchar(5), `books_locked_through` date, `commission_basis`* varchar(8), `created_at`* datetime

### period_lock_events

Every move of the closing date: who closed or reopened which days, and why.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `action`* varchar(8), `locked_through_before` date, `locked_through_after` date, `reason` varchar(500), `user_id` varchar(36) → users, `created_at`* datetime

### role_permissions

An owner's override of one permission for one role (defaults live in spa.services.permissions).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `role`* varchar(32), `permission`* varchar(64), `allowed`* boolean

### schedule_locks

One row per branch; booking writers bump it to serialize conflict checks.

`branch_id`* varchar(36) → branches, `generation`* integer

### users

`id`* varchar(36), `email`* varchar(254), `full_name`* varchar(200), `password_hash`* varchar(255), `is_active`* boolean, `created_at`* datetime, `token_version`* integer, `password_changed_at` datetime, `mfa_secret` text, `mfa_enabled_at` datetime, `mfa_last_step` integer

## package

### service_package_items

How many sessions of one service the package holds.

`id`* varchar(36), `package_id`* varchar(36) → service_packages, `service_id`* varchar(36) → services, `sessions`* integer, `sort_order`* integer

### service_packages

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `code`* varchar(32), `name`* varchar(200), `description` text, `price_vnd`* bigint, `valid_days` integer, `is_active`* boolean, `created_at`* datetime

## payroll

### employee_pay

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `employee_id`* varchar(36) → employees, `pay_type`* varchar(16), `base_salary_vnd`* bigint, `hourly_rate_vnd`* bigint, `allowance_vnd`* bigint, `insurance_salary_vnd`* bigint, `tax_mode`* varchar(16), `dependents`* integer, `updated_at`* datetime

### payroll_adjustments

A one-off line on one month's payslip: a bonus, an extra allowance, a deduction or an advance already paid.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `month`* varchar(7), `kind`* varchar(16), `amount_vnd`* bigint, `note`* varchar(300), `created_by_user_id` varchar(36) → users, `created_at`* datetime

### payroll_periods

A closed month: its payslips are frozen in ``payroll_slips``.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `month`* varchar(7), `total_net_vnd`* bigint, `total_cost_vnd`* bigint, `closed_by_user_id` varchar(36) → users, `closed_at`* datetime, `expense_id` varchar(36)

### payroll_settings

The amounts set by law that change every year or two, so the accountant can update them without a release.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `standard_workdays`* integer, `hours_per_day`* integer, `insurance_cap_vnd`* bigint, `unemployment_cap_vnd`* bigint, `personal_deduction_vnd`* bigint, `dependent_deduction_vnd`* bigint, `flat_tax_threshold_vnd`* bigint, `holidays_json`* text, `updated_at`* datetime

### payroll_slips

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `period_id`* varchar(36) → payroll_periods, `employee_id`* varchar(36) → employees, `net_vnd`* bigint, `data_json`* text

## recall

### recall_contacts

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `rule_id`* varchar(36) → recall_rules, `due_day`* date, `method`* varchar(8), `result`* varchar(16), `note` varchar(500), `call_back_day` date, `outbound_message_id` varchar(36) → outbound_messages, `user_id` varchar(36) → users, `created_at`* datetime

### recall_rule_services

A service whose visit starts (or restarts) the rule's clock.

`rule_id`* varchar(36) → recall_rules, `service_id`* varchar(36) → services

### recall_rules

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `name`* varchar(200), `interval_days`* integer, `suggest_service_id` varchar(36) → services, `auto_send`* boolean, `days_before`* integer, `follow_up_days`* integer, `is_active`* boolean, `created_at`* datetime

## records

### business_model_configs

The spa's own record fields for one business model: built-in fields renamed, hidden, made required or clinical, plus fields it adds. No row: the built-in fields as they are.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `model`* varchar(16), `fields_json`* text, `updated_by_user_id` varchar(36) → users, `updated_at`* datetime

### care_records

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `customer_id`* varchar(36) → customers, `model`* varchar(16), `code`* varchar(32), `title`* varchar(200), `status`* varchar(16), `owner_employee_id` varchar(36) → employees, `booking_id` varchar(36) → bookings, `plan_id` varchar(36) → treatment_plans, `fields_json`* text, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `updated_at`* datetime, `closed_at` datetime

### record_follow_ups

A follow-up visit (tái khám) due on a day. The customer is reminded over ZNS the day before (when the spa set up the template); it can be paused, moved or cancelled by who may edit records.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `record_id`* varchar(36) → care_records, `customer_id`* varchar(36) → customers, `due_on`* date, `note` varchar(500), `status`* varchar(16), `remind`* boolean, `booking_id` varchar(36) → bookings, `created_by_user_id` varchar(36) → users, `created_at`* datetime, `reminded_at` datetime, `done_at` datetime

### service_record_entries

One line of a record's history: a visit, a note, fields changed (with before / after), a clinical decision signed by its author, a status change, a hand-over, a file, a follow-up. Never edited or deleted.

`id`* varchar(36), `record_id`* varchar(36) → care_records, `seq`* integer, `kind`* varchar(16), `body` text, `changes_json` text, `booking_id` varchar(36) → bookings, `user_id` varchar(36) → users, `actor_name` varchar(200), `actor_role` varchar(32), `created_at`* datetime

### service_record_files

A file attached to a record (X-ray, photo before / after, signed consent). Stored on disk under a random name, served only through the API after the permission check; removing it hides it (kept for the history).

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `record_id`* varchar(36) → care_records, `filename`* varchar(200), `content_type`* varchar(100), `size_bytes`* bigint, `sha256`* varchar(64), `storage_key`* varchar(200), `category`* varchar(32), `note` varchar(500), `uploaded_by_user_id` varchar(36) → users, `uploaded_at`* datetime, `removed_at` datetime, `removed_by_user_id` varchar(36) → users, `remove_reason` varchar(500)

## security

### login_attempts

Every sign-in try: counts failures for the lockout and shows the owner who tried what.

`id`* varchar(36), `email`* varchar(254), `ip` varchar(64), `user_agent` varchar(300), `user_id` varchar(36) → users, `outcome`* varchar(16), `created_at`* datetime

### mfa_backup_codes

A one-time code for signing in without the authenticator app (lost phone). Only its hash is kept.

`id`* varchar(36), `user_id`* varchar(36) → users, `code_hash`* varchar(64), `used_at` datetime, `created_at`* datetime

## staff_app

### attendance_networks

The public Internet addresses of a branch. Once entered, staff check in and out only from there.

`branch_id`* varchar(36) → branches, `organization_id`* varchar(36) → organizations, `addresses`* varchar(1000), `updated_by_user_id` varchar(36) → users, `updated_at`* datetime

### employee_photos

`employee_id`* varchar(36) → employees, `organization_id`* varchar(36) → organizations, `data_url`* text, `updated_at`* datetime

### week_requests

The days off and half days an employee asks for in one week; every other day of it is a full working day.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `week`* date, `off_days`* varchar(100), `half_days`* varchar(120), `note` varchar(200), `status`* varchar(16), `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` varchar(500), `updated_at`* datetime

### work_months

How many workdays (công) make a full month in a branch, entered by its manager for that month.

`branch_id`* varchar(36) → branches, `month`* varchar(7), `organization_id`* varchar(36) → organizations, `workdays`* integer, `updated_by_user_id` varchar(36) → users, `updated_at`* datetime

## wifi

### wifi_days

One employee's day by Wi-Fi, at whichever branch they were.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `day`* date, `first_seen_at` datetime, `last_seen_at` datetime, `gap_minutes`* integer, `other_phone`* boolean, `status`* varchar(16), `asked_in_at` datetime, `asked_out_at` datetime, `reason` varchar(300), `half`* boolean, `attendance_id` varchar(36) → attendance, `decided_by_user_id` varchar(36) → users, `decided_at` datetime, `decision_note` varchar(300)

### wifi_phones

An employee's phone at one branch. Its Wi-Fi address stays on the scanner: this system never receives it.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `branch_id`* varchar(36) → branches, `employee_id`* varchar(36) → employees, `consent_at`* datetime, `last_seen_at` datetime

### wifi_sites

The program on the office computer that looks for registered phones on the branch's Wi-Fi.

`branch_id`* varchar(36) → branches, `organization_id`* varchar(36) → organizations, `key_hash`* varchar(64), `url`* varchar(200), `is_active`* boolean, `last_seen_at` datetime, `created_at`* datetime

## workspace

### chat_members

`id`* varchar(36), `room_id`* varchar(36) → chat_rooms, `user_id`* varchar(36) → users, `role`* varchar(16), `joined_at`* datetime, `last_read_at` datetime

### chat_messages

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `room_id`* varchar(36) → chat_rooms, `sender_user_id` varchar(36) → users, `body` text, `file_id` varchar(36), `created_at`* datetime, `deleted_at` datetime

### chat_rooms

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `kind`* varchar(16), `name` varchar(100), `direct_key` varchar(80), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `last_message_at` datetime

### drive_access

Who may open a top shared folder (and everything inside): everyone, a role, or one person; view or edit.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `folder_id`* varchar(36) → drive_folders, `kind`* varchar(16), `value` varchar(36), `level`* varchar(8)

### drive_files

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `scope`* varchar(16), `folder_id` varchar(36) → drive_folders, `root_id` varchar(36), `owner_user_id` varchar(36) → users, `room_id` varchar(36) → chat_rooms, `name`* varchar(200), `content_type`* varchar(100), `size_bytes`* bigint, `sha256`* varchar(64), `uploaded_by_user_id` varchar(36) → users, `created_at`* datetime, `deleted_at` datetime, `deleted_by_user_id` varchar(36) → users

### drive_folders

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `scope`* varchar(16), `parent_id` varchar(36) → drive_folders, `root_id` varchar(36), `owner_user_id` varchar(36) → users, `name`* varchar(200), `created_by_user_id` varchar(36) → users, `created_at`* datetime, `deleted_at` datetime

### push_subscriptions

One browser or phone that asked for push notifications (Web Push), for one staff account.

`id`* varchar(36), `organization_id`* varchar(36) → organizations, `user_id`* varchar(36) → users, `endpoint`* varchar(1000), `p256dh`* varchar(200), `auth`* varchar(100), `user_agent` varchar(300), `created_at`* datetime, `last_sent_at` datetime
