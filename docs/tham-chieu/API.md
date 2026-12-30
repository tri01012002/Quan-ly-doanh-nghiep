# Tài liệu API

> Tệp này do `python scripts/make_reference_docs.py` tạo từ mã nguồn. Không sửa tay: chạy lại lệnh sau khi đổi mã.

583 thao tác trên 491 đường dẫn.

- Địa chỉ gốc: `https://<tên miền>/api/v1`. Dữ liệu vào và ra là JSON (UTF-8), thời gian ISO 8601 có múi giờ, tiền là số nguyên đồng.
- Đăng nhập: `POST /api/v1/auth/login` trả `access_token`; các lệnh sau gửi `Authorization: Bearer <token>`. Tài khoản bật hai lớp phải gọi thêm `POST /api/v1/auth/login/code`.
- Chi nhánh đang xem gửi trong tham số `branch_id`; máy chủ tự kiểm quyền và phạm vi chi nhánh ở từng lệnh.
- Lỗi: `{"error": {"code", "message", "details"}}`. 401 chưa đăng nhập, 403 không có quyền, 404 không có hoặc không được thấy, 409 trái trạng thái hiện tại, 422 dữ liệu vào sai (thiếu trường: `{"detail": [...]}`), 429 quá nhiều lần.
- Bản tương tác (tham số, kiểu dữ liệu từng lệnh): mở `/docs` trên máy phát triển. Máy chạy thật tắt `/docs` để không lộ bản đồ API.
- Cột 🔒: phải đăng nhập. Cột Dữ liệu vào: `*` là bắt buộc. Mô tả lấy nguyên từ mã nên bằng tiếng Anh.

## accounting

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/accounting/connection` | 🔒 | Get Connection |  |
| PUT | `/api/v1/accounting/connection` | 🔒 | Put Connection | gửi: `enabled`, `start_day`, `simulate_outage` |
| GET | `/api/v1/accounting/ledger` | 🔒 | Get Ledger | tham số: `entity`, `q` |
| GET | `/api/v1/accounting/ledger/{remote_id}` | 🔒 | Trace |  |
| POST | `/api/v1/accounting/ledger/{remote_id}/sandbox-edit` | 🔒 | Sandbox Edit | gửi: `field`*, `value` |
| PUT | `/api/v1/accounting/mapping` | 🔒 | Put Mapping | gửi: `mapping`* |
| POST | `/api/v1/accounting/mapping/reset` | 🔒 | Reset Mapping |  |
| GET | `/api/v1/accounting/preview` | 🔒 | Preview | tham số: `entity`*, `source_id` |
| GET | `/api/v1/accounting/queue` | 🔒 | Get Queue | tham số: `status`, `entity` |
| GET | `/api/v1/accounting/queue/{item_id}` | 🔒 | Get Item |  |
| POST | `/api/v1/accounting/queue/{item_id}/resend` | 🔒 | Resend |  |
| GET | `/api/v1/accounting/reconciliation` | 🔒 | Reconciliation | tham số: `start`*, `end`* |
| GET | `/api/v1/accounting/reconciliation/export` | 🔒 | Reconciliation Export | tham số: `start`*, `end`* |
| POST | `/api/v1/accounting/sync` | 🔒 | Sync Now |  |

## ai

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/ai/accounting/category` | 🔒 | Category | gửi: `text`* |
| POST | `/api/v1/ai/accounting/einvoice` | 🔒 | A supplier's e-invoice (XML as the request body) into the fields of an expense. Not kept, nothing recorded. |  |
| GET | `/api/v1/ai/accounting/review` | 🔒 | What in the month's books needs a look, worst first. | tham số: `month` |
| POST | `/api/v1/ai/accounting/statement` | 🔒 | A bank statement (CSV or XLSX as the request body) matched with the transfers waiting. Not kept, nothing confirmed. |  |
| POST | `/api/v1/ai/accounting/statement/confirm` | 🔒 | Confirm Statement | gửi: `payment_ids`* |
| GET | `/api/v1/ai/brief` | 🔒 | Brief |  |
| GET | `/api/v1/ai/calls` | 🔒 | Ai Calls Overview |  |
| POST | `/api/v1/ai/calls` | 🔒 | A draft: it calls nobody until a manager starts it. | gửi: `branch_id`*, `name`*, `purpose`*, `message`*, `daily`, `start_hour`, `end_hour`, `max_attempts` |
| POST | `/api/v1/ai/calls/rehearse` | 🔒 | The dialogue as text, for the browser to read aloud. Calls nobody. | gửi: `branch_id`*, `purpose`*, `message`* |
| GET | `/api/v1/ai/calls/{campaign_id}` | 🔒 | Campaign |  |
| PUT | `/api/v1/ai/calls/{campaign_id}` | 🔒 | Save Campaign | gửi: `branch_id`*, `name`*, `purpose`*, `message`*, `daily`, `start_hour`, `end_hour`, `max_attempts` |
| GET | `/api/v1/ai/calls/{campaign_id}/preview` | 🔒 | How many people it would call now, who is left out and why, and the text of the first call. |  |
| POST | `/api/v1/ai/calls/{campaign_id}/status` | 🔒 | ``running``, ``paused`` or ``done``. | gửi: `status`* |
| GET | `/api/v1/ai/sales/customers/{customer_id}` | 🔒 | The card to read before dialling: the customer, what to say, prices and free times. | tham số: `kind` |
| GET | `/api/v1/ai/sales/queue` | 🔒 | Whom to call first today, and why (own customers only, for whoever sees only those). |  |
| POST | `/api/v1/ai/sales/read-note` | 🔒 | What a typed note seems to say (result, when to call again). Saves nothing. | gửi: `text`* |
| GET | `/api/v1/ai/settings` | 🔒 | What is on and what each use sends out. The key itself is never returned. |  |
| PATCH | `/api/v1/ai/settings` | 🔒 | Update Settings | gửi: `api_key`, `model`, `uses`, `daily_limit`, `call_account_id`, `caller_number`, `staff_number`, `voice` |
| POST | `/api/v1/ai/settings/test` | 🔒 | One tiny request to see that the key works. Sends nothing of the spa. |  |
| GET | `/api/v1/ai/tasks` | 🔒 | Work given to me from the brief, and what I gave to others. |  |
| POST | `/api/v1/ai/tasks` | 🔒 | Assign | gửi: `title`*, `detail`, `link`, `assigned_user_id`*, `due_on`* |
| GET | `/api/v1/ai/tasks/people` | 🔒 | Task People |  |
| POST | `/api/v1/ai/tasks/{task_id}/done` | 🔒 | Finish | gửi: `note` |

## app

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/app/me` | 🔒 | Me |  |
| PATCH | `/api/v1/app/me` | 🔒 | Update Me | gửi: `full_name`, `email`, `health_consent` |
| GET | `/api/v1/app/me/availability` | 🔒 | Availability | tham số: `branch_id`*, `service_id`*, `day`* |
| GET | `/api/v1/app/me/bookings` | 🔒 | My Bookings |  |
| POST | `/api/v1/app/me/bookings` | 🔒 | Book | gửi: `branch_id`*, `service_id`*, `start_at`*, `employee_id`, `note`, `idempotency_key`* |
| POST | `/api/v1/app/me/bookings/{booking_id}/cancel` | 🔒 | Cancel | gửi: `reason` |
| POST | `/api/v1/app/me/bookings/{booking_id}/reschedule` | 🔒 | Reschedule | gửi: `start_at`*, `employee_id` |
| POST | `/api/v1/app/me/close` | 🔒 | Withdraw consent and close the app account. |  |
| POST | `/api/v1/app/me/logout-all` | 🔒 | Logout All |  |
| GET | `/api/v1/app/me/packages` | 🔒 | My Packages |  |
| GET | `/api/v1/app/me/treatments` | 🔒 | Own treatment plans: steps, progress, payments, follow-up visits. Needs the health-information consent. |  |
| POST | `/api/v1/app/signup` | 🔒 | With the token from the code check: confirm the name and agree to the terms. | gửi: `full_name`*, `consent`*, `health_consent` |
| GET | `/api/v1/app/spa/{organization_id}` |  | Spa Info |  |
| GET | `/api/v1/app/spa/{organization_id}/catalog` |  | Spa Catalog |  |
| POST | `/api/v1/app/spa/{organization_id}/otp` |  | Send a sign-in code by SMS. | gửi: `phone`* |
| POST | `/api/v1/app/spa/{organization_id}/otp/verify` |  | Verify Code | gửi: `phone`*, `code`* |

## assistant

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/assistant` | 🔒 | Past questions and what can be asked; ``page``: the screen the person is on, for questions about it. | tham số: `page` |
| POST | `/api/v1/assistant` | 🔒 | An answer with its sources, or a refusal saying who to ask. | gửi: `question`* |

## attendance

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/attendance/check-in` | 🔒 | Check In | gửi: `employee_id`, `method`, `at`, `note` |
| POST | `/api/v1/attendance/check-out` | 🔒 | Check Out | gửi: `employee_id`, `method`, `at`, `note` |
| GET | `/api/v1/attendance/devices-status` | 🔒 | Devices Status |  |
| GET | `/api/v1/attendance/mine` | 🔒 | My Attendance | tham số: `start_day`*, `end_day`* |
| GET | `/api/v1/attendance/my-month` | 🔒 | My Month | tham số: `month`* |
| GET | `/api/v1/attendance/network` | 🔒 | Is the caller on the network of their branch? Judged by the address this server sees. |  |
| GET | `/api/v1/attendance/networks` | 🔒 | Get Networks | tham số: `branch_id`* |
| PUT | `/api/v1/attendance/networks` | 🔒 | Set Networks | gửi: `branch_id`*, `addresses`* |
| GET | `/api/v1/attendance/punches` | 🔒 | List Punches | tham số: `branch_id`*, `day`*, `device_id` |
| GET | `/api/v1/attendance/summary` | 🔒 | Late arrivals, early leaves, absences and missing check-outs per employee. | tham số: `branch_id`*, `start_day`*, `end_day`* |

## attendance-device-users

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| DELETE | `/api/v1/attendance-device-users/{user_id}` | 🔒 | Delete User |  |

## attendance-devices

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/attendance-devices` | 🔒 | List Devices |  |
| POST | `/api/v1/attendance-devices` | 🔒 | Create Device | gửi: `branch_id`*, `serial_number`*, `display_name`*, `allowed_ips` |
| PATCH | `/api/v1/attendance-devices/{device_id}` | 🔒 | Update Device | gửi: `display_name`, `allowed_ips`, `is_active` |
| POST | `/api/v1/attendance-devices/{device_id}/import` | 🔒 | Body: the raw attlog.dat file copied off the device (any content type). |  |
| GET | `/api/v1/attendance-devices/{device_id}/users` | 🔒 | User numbers linked to employees, and numbers seen in punches that nobody is linked to yet. |  |
| PUT | `/api/v1/attendance-devices/{device_id}/users` | 🔒 | Set User | gửi: `pin`*, `employee_id`* |

## auth

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/auth/login` |  | Step one. Locked for LOGIN_LOCK_MINUTES (429 too_many_attempts) after repeated failures. | gửi: `email`*, `password`* |
| POST | `/api/v1/auth/login/code` | 🔒 | Step two: send the mfa_token as the bearer token, and the app's 6-digit code (or a backup code). | gửi: `code`* |
| POST | `/api/v1/auth/logout-all` | 🔒 | End every session of your account, this one included. |  |
| GET | `/api/v1/auth/me` | 🔒 | Me |  |
| POST | `/api/v1/auth/mfa/backup-codes` | 🔒 | New backup codes (the old ones stop working). | gửi: `code`* |
| POST | `/api/v1/auth/mfa/disable` | 🔒 | Turn it off (not allowed for roles that must use it). | gửi: `password`*, `code`* |
| POST | `/api/v1/auth/mfa/enable` | 🔒 | Turn two-step login on with one code from the app. Returns 8 backup codes, shown only this once. | gửi: `code`* |
| POST | `/api/v1/auth/mfa/setup` | 🔒 | A new secret and QR code to scan with an authenticator app; confirm with /auth/mfa/enable. |  |
| POST | `/api/v1/auth/password` | 🔒 | Change your own password (min 10 characters, not a common one). Other devices are signed out; the returned token keeps this one signed in. | gửi: `current_password`*, `new_password`* |
| GET | `/api/v1/auth/phone-code` | 🔒 | A QR code of this system's own address, to open it on a phone. It holds the address only, nothing to sign in with. | tham số: `address`* |
| GET | `/api/v1/auth/security` | 🔒 | Own account: two-step login on or required, backup codes left, last password change. |  |
| POST | `/api/v1/auth/unlock` | 🔒 | The screen locked itself: the same person's password opens it again. Wrong ones count towards the sign-in lock. | gửi: `password`* |

## automation-log

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/automation-log` | 🔒 | Automation Log | tham số: `key`, `status` |
| POST | `/api/v1/automation-log/messages/{message_id}/retry` | 🔒 | Retry Message |  |

## automations

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/automations` | 🔒 | List Automations |  |
| PATCH | `/api/v1/automations/{key}` | 🔒 | Update Automation | gửi: `enabled`, `reason`, `config` |
| POST | `/api/v1/automations/{key}/run` | 🔒 | Run Automation |  |

## availability

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/availability` | 🔒 | Free start times for a service on a day, with the employees who can take each one. | tham số: `branch_id`*, `service_id`*, `day`*, `employee_id`, `customer_id`, `exclude_booking_id` |
| GET | `/api/v1/availability/hours` | 🔒 | The day in one-hour boxes for each person trained for the service: free, or why not (booking dialog). | tham số: `branch_id`*, `service_id`*, `day`*, `customer_id`, `helper_id` |

## bookings

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/bookings` | 🔒 | List Bookings | tham số: `branch_id`*, `start_day`*, `end_day`*, `employee_id`, `customer_id`, `status` |
| POST | `/api/v1/bookings` | 🔒 | Book (or hold) a slot. Retrying with the same idempotency_key returns the same booking (200). | gửi: `branch_id`*, `customer_id`*, `service_id`*, `start_at`*, `employee_id`, `hold`, `channel`, `sales_employee_id`, `note`, `back_to_back`, `helpers`, `price_vnd`, `idempotency_key`* |
| POST | `/api/v1/bookings/record` | 🔒 | Record a service already done (accountant, front desk: permission "revenue.record"): a completed visit with its price and discount; then PUT /bookings/{id}/staff for the people who took part. | gửi: `branch_id`*, `customer_id`*, `employee_id`*, `service_id`, `done_at`, `price_vnd`, `discount_vnd`, `plan_item_id`, `note`, `idempotency_key`, `staff` |
| GET | `/api/v1/bookings/{booking_id}` | 🔒 | Get Booking |  |
| POST | `/api/v1/bookings/{booking_id}/accept` | 🔒 | Accept |  |
| POST | `/api/v1/bookings/{booking_id}/cancel` | 🔒 | Cancel | gửi: `expected_version`, `reason` |
| POST | `/api/v1/bookings/{booking_id}/charged` | 🔒 | Correct what the customer paid for a completed booking (refused once its commission month is closed). | gửi: `charged_vnd`* |
| POST | `/api/v1/bookings/{booking_id}/check-in` | 🔒 | Check In |  |
| POST | `/api/v1/bookings/{booking_id}/complete` | 🔒 | Service done. Send ``charged_vnd`` when the customer paid something other than the list price. | gửi: danh sách |
| POST | `/api/v1/bookings/{booking_id}/confirm` | 🔒 | Confirm | gửi: `expected_version` |
| GET | `/api/v1/bookings/{booking_id}/history` | 🔒 | Every change to the booking: created, moved (time, person, branch, with the reason), cancelled… |  |
| POST | `/api/v1/bookings/{booking_id}/no-show` | 🔒 | No Show |  |
| POST | `/api/v1/bookings/{booking_id}/people` | 🔒 | Record the assistant and the customer care / collaborator credited on a booking (commission). | gửi: `assistant_employee_id`, `sales_employee_id` |
| POST | `/api/v1/bookings/{booking_id}/price` | 🔒 | Enter the price of a visit still to be done, for a service without a fixed price. | gửi: `price_vnd`* |
| POST | `/api/v1/bookings/{booking_id}/reschedule` | 🔒 | Reschedule | gửi: `expected_version`*, `start_at`*, `employee_id`, `branch_id`, `reason` |
| GET | `/api/v1/bookings/{booking_id}/staff` | 🔒 | Who took part in the service, per role (tư vấn, thực hiện, giới thiệu, phụ tá, CTV), with each part. |  |
| PUT | `/api/v1/bookings/{booking_id}/staff` | 🔒 | Record who took part: several people may share a role (60 / 40, or parts), one person may hold several. | gửi: `staff`* |

## branches

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/branches` | 🔒 | Active branches; ``include_inactive`` adds turned-off ones (owner/manager). | tham số: `include_inactive` |
| POST | `/api/v1/branches` | 🔒 | Create Branch | gửi: `name`*, `timezone`, `address`, `phone`, `business_models`, `opening_hours` |
| GET | `/api/v1/branches/deleted` | 🔒 | Deleted Branches |  |
| PATCH | `/api/v1/branches/{branch_id}` | 🔒 | Edit name, address, hotline (owner or that branch's manager); time zone and on/off (owner). | gửi: `name`, `address`, `phone`, `google_review_url`, `email`, `opening_hours`, `company_id`, `timezone`, `business_models`, `is_active` |
| POST | `/api/v1/branches/{branch_id}/delete` | 🔒 | Delete Branch | gửi: `confirm_name`*, `reason` |
| GET | `/api/v1/branches/{branch_id}/resources` | 🔒 | List Resources |  |
| POST | `/api/v1/branches/{branch_id}/restore` | 🔒 | Restore Branch |  |

## business-models

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/business-models` | 🔒 | Overview | tham số: `days` |
| GET | `/api/v1/business-models/{model}/fields` | 🔒 | Get Fields |  |
| PUT | `/api/v1/business-models/{model}/fields` | 🔒 | Save Fields | gửi: `fields`* |
| POST | `/api/v1/business-models/{model}/fields/reset` | 🔒 | Reset Fields |  |

## calendar

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/calendar/day` | 🔒 | Employees (columns), their shifts and the day's bookings with customer and service names. | tham số: `branch_id`*, `day`* |

## call-accounts

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/call-accounts` | 🔒 | List Accounts |  |
| POST | `/api/v1/call-accounts` | 🔒 | Connect a call centre. The response gives the webhook path to enter in the call centre's settings. | gửi: `branch_id`*, `provider`*, `display_name`*, `signing_secret`, `api_key_sid`, `api_key_secret`, `recording_url_prefix`, `recording_retention_days`, `scoring_enabled` |
| PATCH | `/api/v1/call-accounts/{account_id}` | 🔒 | Update Account | gửi: `display_name`, `signing_secret`, `api_key_sid`, `api_key_secret`, `recording_url_prefix`, `recording_retention_days`, `scoring_enabled`, `is_active` |
| GET | `/api/v1/call-accounts/{account_id}/agents` | 🔒 | Agent ids linked to employees, and agent ids seen on calls that nobody is linked to yet. |  |
| PUT | `/api/v1/call-accounts/{account_id}/agents` | 🔒 | Set Agent | gửi: `agent_ref`*, `employee_id`* |

## call-agents

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| DELETE | `/api/v1/call-agents/{agent_id}` | 🔒 | Delete Agent |  |

## call-guides

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/call-guides` | 🔒 | List Guides | tham số: `manage` |
| POST | `/api/v1/call-guides` | 🔒 | Create Guide | gửi: `kind`, `stage`, `category`, `language`, `title`*, `body`*, `sort_order` |
| POST | `/api/v1/call-guides/starters` | 🔒 | Neutral drafts to edit and approve. |  |
| GET | `/api/v1/call-guides/suggest` | 🔒 | Approved answers whose words match what the customer said. | tham số: `q`*, `language`, `category` |
| DELETE | `/api/v1/call-guides/{guide_id}` | 🔒 | Delete Guide |  |
| PATCH | `/api/v1/call-guides/{guide_id}` | 🔒 | Update Guide | gửi: `kind`, `stage`, `category`, `language`, `title`, `body`, `sort_order`, `is_active` |
| POST | `/api/v1/call-guides/{guide_id}/approve` | 🔒 | Approve Guide |  |

## call-script

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/call-script` | 🔒 | Get Script |  |
| PUT | `/api/v1/call-script` | 🔒 | Update Script | gửi: `criteria`*, `min_talk_seconds`* |

## calls

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/calls` | 🔒 | Managers see every call of the branch; other staff only their own. | tham số: `branch_id`*, `start_day`*, `end_day`*, `employee_id`, `outcome` |
| GET | `/api/v1/calls/setup-status` | 🔒 | Whether speech-to-text and the AI are configured (without them calls are counted but not scored). |  |
| GET | `/api/v1/calls/summary` | 🔒 | Summary | tham số: `branch_id`*, `start_day`*, `end_day`* |
| GET | `/api/v1/calls/{call_id}` | 🔒 | Get Call |  |
| GET | `/api/v1/calls/{call_id}/recording` | 🔒 | Recording |  |
| POST | `/api/v1/calls/{call_id}/rescore` | 🔒 | Rescore |  |
| PUT | `/api/v1/calls/{call_id}/summary` | 🔒 | Save Summary | gửi: `summary`* |
| PUT | `/api/v1/calls/{call_id}/transcript` | 🔒 | Set Transcript | gửi: `transcript`* |

## care

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/care/rules` | 🔒 | List Rules |  |
| POST | `/api/v1/care/rules` | 🔒 | Create Rule | gửi: `name`, `priority`, `branch_id`, `source`, `interest_words`, `method`, `user_ids`, `is_active` |
| DELETE | `/api/v1/care/rules/{rule_id}` | 🔒 | Delete Rule |  |
| PATCH | `/api/v1/care/rules/{rule_id}` | 🔒 | Update Rule | gửi: `name`, `priority`, `branch_id`, `source`, `interest_words`, `method`, `user_ids`, `is_active` |
| GET | `/api/v1/care/settings` | 🔒 | Get Settings |  |
| PATCH | `/api/v1/care/settings` | 🔒 | Owner only: these rules are the spa's own decision. | gửi: `auto_assign`, `auto_tasks`, `alerts`, `reassign`, `first_contact_minutes`, `escalate_after_minutes`, `retry_hours`, `max_attempts`, `no_reply_days`, `after_visit_days`, `at_risk_days`, `scoring` |
| GET | `/api/v1/care/tasks` | 🔒 | Tasks | tham số: `view`, `mine`, `customer_id` |
| POST | `/api/v1/care/tasks` | 🔒 | Create Task | gửi: `customer_id`*, `kind`, `title`*, `due_at`*, `assigned_user_id` |
| PATCH | `/api/v1/care/tasks/{task_id}` | 🔒 | Update Task | gửi: `assigned_user_id`, `due_at`, `cancel_reason` |
| POST | `/api/v1/care/tasks/{task_id}/done` | 🔒 | The result; the next task is made from it (another try, or the call-back the customer asked for). | gửi: `result`*, `note`, `next_at` |

## channel-accounts

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/channel-accounts` | 🔒 | List Accounts |  |
| POST | `/api/v1/channel-accounts` | 🔒 | Connect a Facebook Page, Zalo OA, ZNS sender or web chat widget (web chat gets a public widget key). | gửi: `branch_id`*, `channel`*, `display_name`*, `external_id`, `access_token`, `config`, `ai_enabled` |
| PATCH | `/api/v1/channel-accounts/{account_id}` | 🔒 | Update Account | gửi: `display_name`, `access_token`, `config`, `ai_enabled`, `is_active` |

## chat

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/chat/direct/{user_id}` | 🔒 | Open Direct |  |
| POST | `/api/v1/chat/groups` | 🔒 | Create Group | gửi: `name`*, `user_ids`* |
| DELETE | `/api/v1/chat/messages/{message_id}` | 🔒 | Unsend |  |
| GET | `/api/v1/chat/people` | 🔒 | People |  |
| GET | `/api/v1/chat/rooms` | 🔒 | Rooms |  |
| GET | `/api/v1/chat/rooms/{room_id}` | 🔒 | Get Room |  |
| PATCH | `/api/v1/chat/rooms/{room_id}` | 🔒 | Update Group | gửi: `name`, `add_user_ids`, `remove_user_ids`, `admin_user_ids` |
| POST | `/api/v1/chat/rooms/{room_id}/files` | 🔒 | Send File | tham số: `name`* |
| POST | `/api/v1/chat/rooms/{room_id}/leave` | 🔒 | Leave |  |
| GET | `/api/v1/chat/rooms/{room_id}/messages` | 🔒 | Messages | tham số: `before`, `after`, `limit` |
| POST | `/api/v1/chat/rooms/{room_id}/messages` | 🔒 | Send | gửi: `body`* |
| GET | `/api/v1/chat/unread` | 🔒 | Unread |  |

## collaborators

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/collaborators` | 🔒 | Active collaborators (CTV): code and name. |  |
| POST | `/api/v1/collaborators` | 🔒 | Create Collaborator | gửi: `branch_id`*, `full_name`*, `phone`, `code`, `job_title` |
| GET | `/api/v1/collaborators/overview` | 🔒 | CTV of the branch: code, state, customers, the month's revenue and commission, earned / paid / owed. | tham số: `branch_id`*, `month`* |
| GET | `/api/v1/collaborators/rates` | 🔒 | The CTV rates: for every CTV and each CTV's own, with their versions. |  |
| PUT | `/api/v1/collaborators/rates` | 🔒 | Set a CTV rate (permission collaborators.manage or commissions.configure); logged in the history. | gửi: `kind`*, `employee_id`, `service_id`, `service_group`, `base`, `percent`, `amount_vnd`, `tiers`, `effective_from` |
| DELETE | `/api/v1/collaborators/rates/{rule_id}` | 🔒 | Delete Collaborator Rate |  |
| GET | `/api/v1/collaborators/{employee_id}` | 🔒 | Collaborator |  |
| PATCH | `/api/v1/collaborators/{employee_id}` | 🔒 | Update Collaborator | gửi: `full_name`, `phone`, `code`, `job_title` |
| POST | `/api/v1/collaborators/{employee_id}/active` | 🔒 | Lock (no new customers on their code) or unlock a CTV; locking needs a reason. | gửi: `active`*, `reason` |
| GET | `/api/v1/collaborators/{employee_id}/transactions` | 🔒 | Collaborator Transactions | tham số: `start_day`*, `end_day`* |

## commission-rules

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/commission-rules` | 🔒 | All rates. No service and no employee: the spa-wide default for that role. |  |
| PUT | `/api/v1/commission-rules` | 🔒 | Create or replace the rate for one scope: role, service or commission group, employee, staff status. | gửi: `role`*, `kind`*, `service_id`, `service_group`, `employee_id`, `staff_status`, `department`, `base`, `percent`, `amount_vnd`, `tiers`, `effective_from` |
| DELETE | `/api/v1/commission-rules/{rule_id}` | 🔒 | Delete Rule |  |

## commission-settings

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/commission-settings` | 🔒 | When commission is earned (on payment / when the service is done) and the commission groups in use. |  |
| PUT | `/api/v1/commission-settings` | 🔒 | Put Settings | gửi: `basis`* |

## commissions

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/commissions` | 🔒 | A month's commission (``month`` like 2027-01). Staff other than owner, manager and accountant get only their own lines. | tham số: `branch_id`*, `month`*, `employee_id` |
| POST | `/api/v1/commissions/adjustments` | 🔒 | Correct someone's commission of a month not closed, with the reason ("commissions.adjust"). | gửi: `branch_id`*, `month`*, `employee_id`*, `amount_vnd`*, `role`, `reason`* |
| DELETE | `/api/v1/commissions/adjustments/{adjustment_id}` | 🔒 | Delete Adjustment |  |
| POST | `/api/v1/commissions/approve` | 🔒 | Approve the month the accountant closed ("commissions.approve"; not by whoever closed it). | gửi: `branch_id`*, `month`*, `reason` |
| GET | `/api/v1/commissions/by-month` | 🔒 | By Month | tham số: `branch_id`*, `month`*, `months` |
| GET | `/api/v1/commissions/by-service` | 🔒 | By Service | tham số: `branch_id`*, `month`* |
| POST | `/api/v1/commissions/close` | 🔒 | Freeze a finished month. Refused while any booking in it is still held, confirmed or checked in. | gửi: `branch_id`*, `month`*, `reason` |
| GET | `/api/v1/commissions/export.xlsx` | 🔒 | The month in Excel: summary, allocations, per service, timesheet, corrections, payouts. | tham số: `branch_id`*, `month`* |
| GET | `/api/v1/commissions/history` | 🔒 | What changed in workdays and commission: corrections, closing, approval, payouts, who took part, rates. | tham số: `branch_id`*, `limit` |
| POST | `/api/v1/commissions/payouts` | 🔒 | Pay (part of) someone's approved commission ("commissions.pay"). | gửi: `branch_id`*, `month`*, `employee_id`*, `amount_vnd`*, `method`*, `paid_on`, `reference`, `note` |
| POST | `/api/v1/commissions/payouts/{payout_id}/void` | 🔒 | Void Payout | gửi: `reason` |
| POST | `/api/v1/commissions/reopen` | 🔒 | Owner or chief accountant, with a reason: unfreeze a closed month; it is recalculated from current rates. | gửi: `branch_id`*, `month`*, `reason` |
| POST | `/api/v1/commissions/return` | 🔒 | Send a closed month back to be checked again, with the reason. | gửi: `branch_id`*, `month`*, `reason` |
| GET | `/api/v1/commissions/summary` | 🔒 | Bảng tổng hợp công và hoa hồng of the month, per staff member. | tham số: `branch_id`*, `month`* |

## companies

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/companies` | 🔒 | List Companies |  |
| POST | `/api/v1/companies` | 🔒 | Create Company | gửi: `name`*, `brand`, `tax_code`, `address`, `phone`, `email`, `website` |
| PATCH | `/api/v1/companies/{company_id}` | 🔒 | Update Company | gửi: `name`, `brand`, `tax_code`, `address`, `phone`, `email`, `website`, `is_active` |

## config-changes

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/config-changes` | 🔒 | Newest first. Next page: ``before_id`` = the last row's ``id``. ``changes`` maps field -> [before, after]; passwords and channel tokens show only "(đã đổi)". | tham số: `entity_type`, `entity_id`, `before_id`, `limit` |

## conversations

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/conversations` | 🔒 | List Conversations | tham số: `status`, `needs_human`, `mode`, `channel`, `limit` |
| GET | `/api/v1/conversations/{conversation_id}` | 🔒 | Get Conversation |  |
| POST | `/api/v1/conversations/{conversation_id}/close` | 🔒 | Close |  |
| POST | `/api/v1/conversations/{conversation_id}/hand-back` | 🔒 | Let the assistant answer again (from the customer's next message). |  |
| POST | `/api/v1/conversations/{conversation_id}/link-customer` | 🔒 | Link Customer | gửi: `customer_id`* |
| POST | `/api/v1/conversations/{conversation_id}/reply` | 🔒 | Send a staff reply; the assistant stays silent in this conversation until handed back. | gửi: `text`* |
| POST | `/api/v1/conversations/{conversation_id}/take-over` | 🔒 | Take Over |  |

## crm

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/crm/assignees` | 🔒 | Assignees |  |
| GET | `/api/v1/crm/chart-options` | 🔒 | Chart Options |  |
| GET | `/api/v1/crm/customers` | 🔒 | List Customers | tham số: `q`, `stage`, `assigned`, `source`, `temperature`, `follow_up`, `limit`, `offset` |
| GET | `/api/v1/crm/customers/{customer_id}` | 🔒 | Profile |  |
| GET | `/api/v1/crm/customers/{customer_id}/charts` | 🔒 | Customer Charts |  |
| PATCH | `/api/v1/crm/customers/{customer_id}/lead` | 🔒 | Update Lead | gửi: `stage`, `lost_reason`, `assigned_user_id`, `follow_up_at`, `interest`, `health_consent` |
| POST | `/api/v1/crm/customers/{customer_id}/notes` | 🔒 | Add Note | gửi: `kind`, `body`*, `follow_up_at` |
| GET | `/api/v1/crm/customers/{customer_id}/records` | 🔒 | List Records |  |
| POST | `/api/v1/crm/customers/{customer_id}/records` | 🔒 | Create Record | gửi: `title`*, `record_day`, `booking_id`, `category`, `findings`, `treatment`, `advice`, `chart` |
| GET | `/api/v1/crm/customers/{customer_id}/timeline` | 🔒 | Timeline |  |
| GET | `/api/v1/crm/pipeline` | 🔒 | Pipeline |  |
| GET | `/api/v1/crm/record-files/{file_id}/content` | 🔒 | Record File | tham số: `inline` |
| PATCH | `/api/v1/crm/records/{record_id}` | 🔒 | Update Record | gửi: `title`, `findings`, `treatment`, `advice`, `chart` |
| POST | `/api/v1/crm/records/{record_id}/files` | 🔒 | Add Record File | tham số: `name`* |
| GET | `/api/v1/crm/reports/sources` | 🔒 | Source Report | tham số: `start`*, `end`* |

## customer-app

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/customer-app/qr` | 🔒 | A QR code (SVG data URI) of the app link, to print at the front desk. | gửi: `url`* |
| GET | `/api/v1/customer-app/settings` | 🔒 | Get Settings |  |
| PATCH | `/api/v1/customer-app/settings` | 🔒 | Update Settings | gửi: `enabled`, `cancel_cutoff_hours`, `max_upcoming_bookings` |

## customer-services

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/customer-services` | 🔒 | Listing | tham số: `branch_id`*, `state`, `customer_id`, `q`, `days` |
| POST | `/api/v1/customer-services` | 🔒 | Add | gửi: `customer_id`*, `service_id`*, `branch_id`, `quantity`, `employee_id`, `description`, `work_note` |
| GET | `/api/v1/customer-services/customers` | 🔒 | Customers | tham số: `q` |
| PATCH | `/api/v1/customer-services/visits/{booking_id}` | 🔒 | Visit Notes | gửi: `work_note`, `result_note` |
| PATCH | `/api/v1/customer-services/{item_id}` | 🔒 | Update | gửi: `service_id`, `quantity`, `employee_id`, `description`, `work_note`, `result_note`, `started` |
| POST | `/api/v1/customer-services/{item_id}/cancel` | 🔒 | Cancel |  |
| POST | `/api/v1/customer-services/{item_id}/complete` | 🔒 | Complete | gửi: `work_note`, `result_note` |
| GET | `/api/v1/customer-services/{row_id}/history` | 🔒 | History |  |

## customers

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/customers` | 🔒 | Search by name (with or without accents) or phone number, with optional filters. Only customers the account may see; ``desk`` (booking a visit, taking money): also anybody's customer by the whole phone number, masked. | tham số: `q`, `lead_status`, `tier`, `source`, `assigned`, `branch_id`, `follow_up_due`, `desk`, `limit` |
| POST | `/api/v1/customers` | 🔒 | Create Customer | gửi: `full_name`*, `phone`*, `email`, `gender`, `date_of_birth`, `address`, `code`, `source`, `marketing_consent`, `notes`, `lead_status`, `tier`, `interest`, `assigned_user_id`, `branch_id`, `next_follow_up_on`, `country`, `language`, `timezone` |
| GET | `/api/v1/customers/assignees` | 🔒 | Staff accounts that can look after customers. |  |
| GET | `/api/v1/customers/duplicates` | 🔒 | Pairs of records that look like one person (customers.merge). |  |
| GET | `/api/v1/customers/export` | 🔒 | CSV of the customer list (needs the export permission; same scope and masking as the screen). | tham số: `q`, `lead_status`, `tier`, `source`, `assigned`, `branch_id`, `follow_up_due` |
| GET | `/api/v1/customers/hidden` | 🔒 | Removed (hidden) and merged records, newest first (customers.restore). |  |
| GET | `/api/v1/customers/merge-requests` | 🔒 | Merge Requests | tham số: `status` |
| POST | `/api/v1/customers/merge-requests` | 🔒 | Request Merge | gửi: `keep_id`*, `merge_id`*, `reason` |
| POST | `/api/v1/customers/merge-requests/{request_id}/approve` | 🔒 | Approve Merge | gửi: `note` |
| POST | `/api/v1/customers/merge-requests/{request_id}/reject` | 🔒 | Reject Merge | gửi: `note` |
| GET | `/api/v1/customers/summary` | 🔒 | Customers per status for the current filters, and how many are due a call back. | tham số: `q`, `tier`, `source`, `assigned`, `branch_id` |
| GET | `/api/v1/customers/{customer_id}` | 🔒 | Get Customer |  |
| PATCH | `/api/v1/customers/{customer_id}` | 🔒 | Update Customer | gửi: `full_name`, `phone`, `email`, `gender`, `date_of_birth`, `address`, `code`, `source`, `marketing_consent`, `do_not_contact`, `notes`, `lead_status`, `tier`, `interest`, `assigned_user_id`, `branch_id`, `next_follow_up_on`, `country`, `language`, `timezone` |
| GET | `/api/v1/customers/{customer_id}/activities` | 🔒 | Care history, newest first: notes, calls, status / owner / tier changes. |  |
| POST | `/api/v1/customers/{customer_id}/activities` | 🔒 | Add Activity | gửi: `kind`, `body`*, `lead_status`, `next_follow_up_on` |
| PATCH | `/api/v1/customers/{customer_id}/activities/{activity_id}` | 🔒 | Correct a note one wrote; the earlier text stays in the change log. | gửi: `body`* |
| GET | `/api/v1/customers/{customer_id}/changes` | 🔒 | Edits of this record field by field: who, when, before, after. |  |
| PUT | `/api/v1/customers/{customer_id}/collaborator` | 🔒 | Put the CTV who brought the customer, by their code (CTV001), or remove it (code empty). | gửi: `code` |
| POST | `/api/v1/customers/{customer_id}/delete` | 🔒 | Hide Customer | gửi: `reason` |
| GET | `/api/v1/customers/{customer_id}/duplicates` | 🔒 | Duplicates Of |  |
| POST | `/api/v1/customers/{customer_id}/lead` | 🔒 | A new lead with this customer's phone: noted in their history instead of a second record. | gửi: `full_name`, `source`, `interest`, `note` |
| GET | `/api/v1/customers/{customer_id}/materials` | 🔒 | Customer Materials |  |
| POST | `/api/v1/customers/{customer_id}/phone` | 🔒 | The number behind the stars of a list, one customer at a time; every request is in the access log. | tham số: `use` |
| PUT | `/api/v1/customers/{customer_id}/referrer` | 🔒 | Put the staff member who brought the customer (nhân viên giới thiệu), or remove them (employee_id empty). | gửi: `employee_id` |
| POST | `/api/v1/customers/{customer_id}/restore` | 🔒 | Restore Customer |  |

## daily-report

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/daily-report/history` | 🔒 | Reports made, newest first, with how many Zalo sends went out or failed. | tham số: `limit` |
| POST | `/api/v1/daily-report/link-code` | 🔒 | A code valid 15 minutes: send "BC &lt;code>" from your own Zalo to the spa's Zalo OA to receive the report. |  |
| GET | `/api/v1/daily-report/preview` | 🔒 | A day's figures and report text as they stand now (no AI comment, nothing sent). | tham số: `day`* |
| DELETE | `/api/v1/daily-report/recipients/{recipient_id}` | 🔒 | Remove Recipient |  |
| POST | `/api/v1/daily-report/send-test` | 🔒 | Send today's figures so far to every linked Zalo now, marked as a test (uses the AI if configured). |  |
| GET | `/api/v1/daily-report/settings` | 🔒 | Get Settings |  |
| PATCH | `/api/v1/daily-report/settings` | 🔒 | Turn the report on or off and set the local time it is made and sent ("21:00"). | gửi: `enabled`, `time` |

## dashboard

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/dashboard` | 🔒 | Every figure for the chosen scope, the series (day, week or month) and the tables. | tham số: `group`, `start`*, `end`*, `company_id`, `branch_id`, `department`, `employee_id`, `category`, `source` |
| GET | `/api/v1/dashboard/definitions` | 🔒 | Definitions |  |
| POST | `/api/v1/dashboard/definitions/approve` | 🔒 | The owner approves how the figures are worked out, as written now. | gửi: `note` |
| GET | `/api/v1/dashboard/detail/{metric}` | 🔒 | The rows one figure is made of. | tham số: `start`*, `end`*, `company_id`, `branch_id`, `department`, `employee_id`, `category`, `source` |
| GET | `/api/v1/dashboard/export` | 🔒 | The dashboard (or the telesales report, or one metric's rows) as CSV; needs the export permission and is logged. | tham số: `view`, `start`*, `end`*, `company_id`, `branch_id`, `department`, `employee_id`, `category`, `source` |
| GET | `/api/v1/dashboard/telesales` | 🔒 | Telesales | tham số: `start`*, `end`*, `company_id`, `branch_id`, `department`, `employee_id`, `category`, `source` |

## drive

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/drive` | 🔒 | Browse | tham số: `space`*, `folder_id` |
| POST | `/api/v1/drive/files` | 🔒 | Upload | tham số: `space`*, `name`*, `folder_id` |
| DELETE | `/api/v1/drive/files/{file_id}` | 🔒 | Delete File |  |
| PATCH | `/api/v1/drive/files/{file_id}` | 🔒 | Rename File | gửi: `name`* |
| GET | `/api/v1/drive/files/{file_id}/content` | 🔒 | Download | tham số: `inline` |
| POST | `/api/v1/drive/files/{file_id}/restore` | 🔒 | Restore |  |
| POST | `/api/v1/drive/folders` | 🔒 | Create Folder | gửi: `space`*, `name`*, `parent_id` |
| DELETE | `/api/v1/drive/folders/{folder_id}` | 🔒 | Delete Folder |  |
| PATCH | `/api/v1/drive/folders/{folder_id}` | 🔒 | Rename Folder | gửi: `name`* |
| GET | `/api/v1/drive/folders/{folder_id}/access` | 🔒 | Get Access |  |
| PUT | `/api/v1/drive/folders/{folder_id}/access` | 🔒 | Set Access | gửi: `entries`* |
| GET | `/api/v1/drive/search` | 🔒 | Search | tham số: `q`* |
| GET | `/api/v1/drive/trash` | 🔒 | Trash |  |
| GET | `/api/v1/drive/usage` | 🔒 | Usage |  |

## employees

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/employees` | 🔒 | List Employees | tham số: `branch_id`, `department`, `include_inactive`, `visiting` |
| POST | `/api/v1/employees` | 🔒 | Create Employee | gửi: `branch_id`*, `code`*, `full_name`*, `phone`, `department`*, `job_title`, `hired_on`, `probation_until`, `annual_leave_days`, `business_models`, `also_branch_ids` |
| GET | `/api/v1/employees/certifications/expiring` | 🔒 | Licences expiring within N days (or already expired). | tham số: `within_days` |
| GET | `/api/v1/employees/{employee_id}` | 🔒 | Get Employee |  |
| PATCH | `/api/v1/employees/{employee_id}` | 🔒 | Update Employee | gửi: `branch_id`, `full_name`, `phone`, `department`, `job_title`, `hired_on`, `probation_until`, `annual_leave_days`, `business_models`, `also_branch_ids`, `is_active` |
| GET | `/api/v1/employees/{employee_id}/certifications` | 🔒 | List Certifications |  |
| POST | `/api/v1/employees/{employee_id}/certifications` | 🔒 | Add Certification | gửi: `name`*, `number`, `issued_on`, `expires_on` |
| GET | `/api/v1/employees/{employee_id}/skills` | 🔒 | List Skills |  |
| PUT | `/api/v1/employees/{employee_id}/skills` | 🔒 | Replace which services this employee may perform. | gửi: danh sách |

## expenses

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/expenses` | 🔒 | List Expenses | tham số: `branch_id`*, `start`*, `end`*, `category` |
| POST | `/api/v1/expenses` | 🔒 | Record Expense | gửi: `branch_id`*, `category`*, `description`*, `amount_vnd`*, `method`*, `supplier_id`, `recurring_id`, `period`, `paid_on`, `reference`, `vat_vnd`, `confirm_duplicate` |
| POST | `/api/v1/expenses/{expense_id}/void` | 🔒 | Void Expense | gửi: `reason` |

## feedback

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/feedback/ratings/{rating_id}/follow-up` | 🔒 | Follow Up | gửi: `due_on`*, `note`, `remind` |
| GET | `/api/v1/feedback/summary` | 🔒 | Summary | tham số: `branch_id`*, `start_day`*, `end_day`* |

## finance

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/finance/closings` | 🔒 | Closings | tham số: `branch_id`* |
| GET | `/api/v1/finance/customers/{customer_id}` | 🔒 | Customer Account |  |
| GET | `/api/v1/finance/customers/{customer_id}/refund-options` | 🔒 | What the customer can be refunded for (account, plans, services done), to pick the transaction. | tham số: `branch_id` |
| GET | `/api/v1/finance/customers/{customer_id}/sessions` | 🔒 | Package sessions (and plan lines) the customer can still use, per service. | tham số: `branch_id`*, `service_id` |
| GET | `/api/v1/finance/day` | 🔒 | Day Summary | tham số: `branch_id`*, `day`* |
| GET | `/api/v1/finance/debts` | 🔒 | Debts | tham số: `branch_id`* |
| GET | `/api/v1/finance/discount-requests` | 🔒 | Large discounts: what was asked, why, by whom, and who decided. | tham số: `branch_id`*, `status` |
| POST | `/api/v1/finance/discount-requests/{request_id}/approve` | 🔒 | Approve Discount | gửi: `note` |
| POST | `/api/v1/finance/discount-requests/{request_id}/reject` | 🔒 | Reject Discount | gửi: `note` |
| GET | `/api/v1/finance/drawer` | 🔒 | Drawer | tham số: `branch_id`* |
| POST | `/api/v1/finance/drawer/close` | 🔒 | Close Drawer | gửi: `branch_id`*, `counted_cash_vnd`*, `kept_cash_vnd`, `payment_count`*, `expense_count`, `note` |
| POST | `/api/v1/finance/packages/sell` | 🔒 | Sell a service package to a customer: it becomes an accepted plan, one line per session. | gửi: `branch_id`*, `customer_id`*, `package_id`*, `price_vnd`, `note` |
| POST | `/api/v1/finance/payments` | 🔒 | Record Payment | gửi: `branch_id`*, `customer_id`*, `amount_vnd`*, `method`*, `kind`, `purpose`, `plan_id`, `booking_id`, `reference`, `note`, `allow_duplicate` |
| POST | `/api/v1/finance/payments/{payment_id}/confirm` | 🔒 | Confirm Payment |  |
| GET | `/api/v1/finance/payments/{payment_id}/receipt` | 🔒 | Receipt |  |
| POST | `/api/v1/finance/payments/{payment_id}/void` | 🔒 | Void Payment | gửi: `reason` |
| GET | `/api/v1/finance/period-lock` | 🔒 | Books closed through which day, and every close / reopen. |  |
| PUT | `/api/v1/finance/period-lock` | 🔒 | Owner: close the books through a day (or reopen, with a reason). | gửi: `locked_through`, `reason` |
| PATCH | `/api/v1/finance/plan-items/{item_id}` | 🔒 | Update Item | gửi: `quantity`, `unit_price_vnd`, `discount_vnd`, `tooth`, `description` |
| POST | `/api/v1/finance/plan-items/{item_id}/cancel` | 🔒 | Cancel Item |  |
| POST | `/api/v1/finance/plan-items/{item_id}/discount-request` | 🔒 | Request Discount | gửi: `discount_vnd`*, `reason`* |
| POST | `/api/v1/finance/plan-items/{item_id}/done` | 🔒 | Complete Item | gửi: `booking_id`, `employee_id`, `lots` |
| POST | `/api/v1/finance/plan-items/{item_id}/undo` | 🔒 | Undo Item |  |
| POST | `/api/v1/finance/plans` | 🔒 | Create Plan | gửi: `branch_id`*, `customer_id`*, `title`*, `doctor_employee_id`, `assistant_employee_id`, `sales_by_stage`, `note`, `items`* |
| GET | `/api/v1/finance/plans/{plan_id}` | 🔒 | Get Plan |  |
| PATCH | `/api/v1/finance/plans/{plan_id}` | 🔒 | Update Plan | gửi: `title`, `doctor_employee_id`, `assistant_employee_id`, `sales_by_stage`, `note`, `expires_on` |
| POST | `/api/v1/finance/plans/{plan_id}/accept` | 🔒 | Accept Plan |  |
| POST | `/api/v1/finance/plans/{plan_id}/cancel` | 🔒 | Cancel Plan | gửi: `reason` |
| PUT | `/api/v1/finance/plans/{plan_id}/installments` | 🔒 | Set Installments | gửi: `installments`* |
| POST | `/api/v1/finance/plans/{plan_id}/items` | 🔒 | Add Item | gửi: `service_id`*, `quantity`, `unit_price_vnd`, `discount_vnd`, `tooth`, `description` |
| POST | `/api/v1/finance/plans/{plan_id}/send` | 🔒 | Send Quote | gửi: `valid_until` |
| GET | `/api/v1/finance/plans/{plan_id}/versions/{version}` | 🔒 | Plan Version |  |
| GET | `/api/v1/finance/quotes` | 🔒 | Quotes | tham số: `branch_id`*, `state` |
| GET | `/api/v1/finance/receivables` | 🔒 | Receivables Report | tham số: `start`*, `end`*, `branch_id` |
| GET | `/api/v1/finance/receivables/export` | 🔒 | Receivables Export | tham số: `start`*, `end`*, `branch_id` |
| GET | `/api/v1/finance/refund-requests` | 🔒 | Refund Requests | tham số: `branch_id`*, `status`, `customer_id` |
| POST | `/api/v1/finance/refund-requests` | 🔒 | Request Refund | gửi: `branch_id`*, `customer_id`*, `amount_vnd`*, `method`*, `reason`, `plan_id`, `booking_id`, `reference` |
| POST | `/api/v1/finance/refund-requests/{request_id}/approve` | 🔒 | Approve Refund | gửi: `note` |
| POST | `/api/v1/finance/refund-requests/{request_id}/reject` | 🔒 | Reject Refund | gửi: `note` |

## fixed-costs

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/fixed-costs` | 🔒 | Fixed Costs | tham số: `branch_id`*, `month` |
| POST | `/api/v1/fixed-costs` | 🔒 | Create Fixed Cost | gửi: `branch_id`*, `name`*, `category`*, `amount_vnd`*, `day_of_month`*, `method`, `supplier_id` |
| PATCH | `/api/v1/fixed-costs/{recurring_id}` | 🔒 | Update Fixed Cost | gửi: `name`, `amount_vnd`, `day_of_month`, `method`, `is_active` |

## health

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/health` |  | Health |  |

## invoice-profiles

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/invoice-profiles/{customer_id}` | 🔒 | Get Profile |  |
| PUT | `/api/v1/invoice-profiles/{customer_id}` | 🔒 | Save Profile | gửi: `buyer_name`, `buyer_company`, `buyer_tax_code`, `buyer_address`, `buyer_email`, `auto_invoice` |

## invoice-settings

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/invoice-settings` | 🔒 | Get Settings |  |
| PUT | `/api/v1/invoice-settings` | 🔒 | Save Settings | gửi: `legal_name`, `tax_code`, `address`, `phone`, `email`, `bank_account`, `bank_name`, `series_letters`, `prices_include_vat`, `vat_dental`, `vat_spa`, `vat_aesthetic`, `vat_other`, `cit_rate`, `gateway`, `start_day`, `api_url`, `api_token`, `auto_issue`, `auto_summary`, `auto_summary_time` |
| DELETE | `/api/v1/invoice-settings/certificate` | 🔒 | Remove Certificate |  |
| PUT | `/api/v1/invoice-settings/certificate` | 🔒 | Set Certificate | gửi: `p12_base64`*, `password` |
| POST | `/api/v1/invoice-settings/test-certificate` | 🔒 | Test Certificate |  |

## invoices

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/invoices` | 🔒 | List Invoices | tham số: `branch_id`*, `month`, `status`, `customer_id` |
| POST | `/api/v1/invoices` | 🔒 | Create Invoice | gửi: `buyer_name`, `buyer_company`, `buyer_tax_code`, `buyer_id_number`, `buyer_address`, `buyer_email`, `buyer_phone`, `payment_method`, `note`, `branch_id`*, `customer_id`*, `work_keys`* |
| POST | `/api/v1/invoices/day-summary` | 🔒 | Day Summary | gửi: `branch_id`*, `day`* |
| GET | `/api/v1/invoices/unbilled` | 🔒 | Unbilled | tham số: `branch_id`*, `customer_id`, `day` |
| DELETE | `/api/v1/invoices/{invoice_id}` | 🔒 | Delete Invoice |  |
| GET | `/api/v1/invoices/{invoice_id}` | 🔒 | Get Invoice |  |
| PATCH | `/api/v1/invoices/{invoice_id}` | 🔒 | Update Invoice | gửi: `buyer_name`, `buyer_company`, `buyer_tax_code`, `buyer_id_number`, `buyer_address`, `buyer_email`, `buyer_phone`, `payment_method`, `note`, `remove_lines`, `line_amounts` |
| POST | `/api/v1/invoices/{invoice_id}/adjust` | 🔒 | Adjust | gửi: `reason`*, `agreement_note`, `lines`* |
| POST | `/api/v1/invoices/{invoice_id}/authority` | 🔒 | Authority | gửi: `code`, `rejected_reason` |
| GET | `/api/v1/invoices/{invoice_id}/html` | 🔒 | Invoice Html |  |
| POST | `/api/v1/invoices/{invoice_id}/issue` | 🔒 | Issue |  |
| POST | `/api/v1/invoices/{invoice_id}/replace` | 🔒 | Replace | gửi: `reason`*, `agreement_note` |
| POST | `/api/v1/invoices/{invoice_id}/resend` | 🔒 | Resend |  |
| GET | `/api/v1/invoices/{invoice_id}/verify` | 🔒 | Verify |  |
| GET | `/api/v1/invoices/{invoice_id}/xml` | 🔒 | Invoice Xml |  |

## knowledge-articles

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/knowledge-articles` | 🔒 | List Articles |  |
| POST | `/api/v1/knowledge-articles` | 🔒 | Create Article | gửi: `title`*, `body`*, `tags`, `effective_from`, `effective_to`, `audience`, `roles` |
| PATCH | `/api/v1/knowledge-articles/{article_id}` | 🔒 | Update Article | gửi: `title`, `body`, `tags`, `is_active`, `effective_from`, `effective_to`, `audience`, `roles` |

## kpi

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/kpi` | 🔒 | A manager's target waits for the owner; the owner's own is valid at once. | gửi: `month`*, `metric`*, `target_value`*, `branch_id`, `department`, `employee_id`, `note` |
| GET | `/api/v1/kpi/{month}` | 🔒 | Kpi Month |  |
| DELETE | `/api/v1/kpi/{target_id}` | 🔒 | Withdraw |  |
| POST | `/api/v1/kpi/{target_id}/approve` | 🔒 | Approve | gửi: `note` |
| POST | `/api/v1/kpi/{target_id}/reject` | 🔒 | Reject | gửi: `note` |

## lab-orders

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/lab-orders` | 🔒 | Lab Orders | tham số: `branch_id`*, `open_only`, `customer_id` |
| POST | `/api/v1/lab-orders` | 🔒 | Create Lab Order | gửi: `branch_id`*, `supplier_id`*, `customer_id`*, `description`*, `due_day`*, `cost_vnd`, `tooth`, `shade`, `plan_item_id`, `doctor_employee_id`, `note` |
| POST | `/api/v1/lab-orders/{order_id}/cancel` | 🔒 | Cancel Lab Order |  |
| POST | `/api/v1/lab-orders/{order_id}/fit` | 🔒 | Fit Lab Order |  |
| POST | `/api/v1/lab-orders/{order_id}/receive` | 🔒 | Receive Lab Order | gửi: `cost_vnd` |
| POST | `/api/v1/lab-orders/{order_id}/remake` | 🔒 | Remake Lab Order | gửi: `reason`*, `due_day`*, `cost_vnd` |

## leave

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/leave/balances` | 🔒 | Balances | tham số: `branch_id`*, `year`* |
| GET | `/api/v1/leave/files/{file_id}` | 🔒 | Read File |  |
| GET | `/api/v1/leave/policy` | 🔒 | Policy |  |
| PUT | `/api/v1/leave/policy` | 🔒 | Set Policy | gửi: `independent_approval`* |
| GET | `/api/v1/leave/requests` | 🔒 | List Requests | tham số: `branch_id`*, `year`*, `status` |
| POST | `/api/v1/leave/requests` | 🔒 | Create Request | gửi: `employee_id`, `leave_type`*, `start_day`*, `end_day`*, `reason`, `day_part`, `draft` |
| GET | `/api/v1/leave/requests/{request_id}` | 🔒 | With its history: who entered, corrected, sent, decided it, and what changed. |  |
| PATCH | `/api/v1/leave/requests/{request_id}` | 🔒 | While it is a draft, waiting, or sent back. | gửi: `leave_type`, `start_day`, `end_day`, `day_part`, `reason` |
| POST | `/api/v1/leave/requests/{request_id}/adjust` | 🔒 | An approved leave with other days: cancelled and asked again. | gửi: `leave_type`, `start_day`, `end_day`, `day_part`, `reason`, `note`* |
| POST | `/api/v1/leave/requests/{request_id}/approve` | 🔒 | Approve | gửi: `note` |
| POST | `/api/v1/leave/requests/{request_id}/cancel` | 🔒 | Cancel | gửi: danh sách |
| POST | `/api/v1/leave/requests/{request_id}/files` | 🔒 | The file is the request body; its name is in the query. | tham số: `filename`* |
| POST | `/api/v1/leave/requests/{request_id}/reject` | 🔒 | Reject | gửi: `note` |
| POST | `/api/v1/leave/requests/{request_id}/return` | 🔒 | Back to the employee to correct and send again. | gửi: `note` |
| POST | `/api/v1/leave/requests/{request_id}/send` | 🔒 | Send |  |

## marketing

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/marketing/campaigns` | 🔒 | List Campaigns |  |
| POST | `/api/v1/marketing/campaigns` | 🔒 | Create Campaign | gửi: `name`, `company_id`, `branch_id`, `objective`, `audience`, `positioning`, `message`, `platforms`, `start_day`, `end_day`, `budget_vnd`, `resources`, `target_leads`, `target_bookings`, `target_revenue_vnd`, `owner_user_id` |
| GET | `/api/v1/marketing/campaigns/{campaign_id}` | 🔒 | Get Campaign |  |
| PATCH | `/api/v1/marketing/campaigns/{campaign_id}` | 🔒 | Update Campaign | gửi: `name`, `company_id`, `branch_id`, `objective`, `audience`, `positioning`, `message`, `platforms`, `start_day`, `end_day`, `budget_vnd`, `resources`, `target_leads`, `target_bookings`, `target_revenue_vnd`, `owner_user_id` |
| POST | `/api/v1/marketing/campaigns/{campaign_id}/approve` | 🔒 | Approve Campaign | gửi: `note` |
| POST | `/api/v1/marketing/campaigns/{campaign_id}/reject` | 🔒 | Reject Campaign | gửi: `note` |
| POST | `/api/v1/marketing/campaigns/{campaign_id}/status` | 🔒 | Move Campaign | gửi: `status`* |
| POST | `/api/v1/marketing/campaigns/{campaign_id}/submit` | 🔒 | Submit Campaign |  |
| GET | `/api/v1/marketing/comments` | 🔒 | List Comments | tham số: `state` |
| PATCH | `/api/v1/marketing/comments/{comment_id}` | 🔒 | Update Comment | gửi: `status`, `assigned_user_id`, `customer_id`, `note` |
| GET | `/api/v1/marketing/contents` | 🔒 | List Contents | tham số: `state`, `campaign_id`, `kind`, `platform`, `reusable`, `q`, `start`, `end` |
| POST | `/api/v1/marketing/contents` | 🔒 | Create Content | gửi: `title`, `kind`, `campaign_id`, `branch_id`, `platforms`, `idea`, `script`, `body`, `visual_brief`, `files`, `file_format`, `ai_tools`, `licence_note`, `is_medical`, `shows_patient`, `patient_consent_ref`, `owner_user_id`, `due_on`, `publish_on`, `reusable` |
| GET | `/api/v1/marketing/contents/{content_id}` | 🔒 | Get Content |  |
| PATCH | `/api/v1/marketing/contents/{content_id}` | 🔒 | Update Content | gửi: `title`, `kind`, `campaign_id`, `branch_id`, `platforms`, `idea`, `script`, `body`, `visual_brief`, `files`, `file_format`, `ai_tools`, `licence_note`, `is_medical`, `shows_patient`, `patient_consent_ref`, `owner_user_id`, `due_on`, `publish_on`, `reusable` |
| PUT | `/api/v1/marketing/contents/{content_id}/metrics` | 🔒 | Add Metrics | gửi: `platform`*, `day`*, `reach`, `impressions`, `interactions`, `video_views`, `visits`, `cost_vnd` |
| POST | `/api/v1/marketing/contents/{content_id}/move` | 🔒 | start, submit, pass_review (a doctor, medical content), approve, send_back, publish. | gửi: `action`*, `note`, `url` |
| PUT | `/api/v1/marketing/contents/{content_id}/steps` | 🔒 | Set Step | gửi: `step`*, `owner_user_id`, `due_on`, `output`, `done` |
| PUT | `/api/v1/marketing/metrics` | 🔒 | Save Metric | gửi: `month`*, `source`*, `reach`, `visits`, `cost_vnd` |
| GET | `/api/v1/marketing/options` | 🔒 | Options |  |
| GET | `/api/v1/marketing/pages` | 🔒 | List Pages |  |
| POST | `/api/v1/marketing/pages` | 🔒 | Create Page | gửi: `slug`, `title`, `brand`, `intro`, `body`, `theme`, `branch_id`, `company_id`, `campaign_id`, `service_ids`, `show_prices`, `show_team`, `legal_text`, `privacy_text`, `button_label`, `thank_you` |
| PATCH | `/api/v1/marketing/pages/{page_id}` | 🔒 | Update Page | gửi: `slug`, `title`, `brand`, `intro`, `body`, `theme`, `branch_id`, `company_id`, `campaign_id`, `service_ids`, `show_prices`, `show_team`, `legal_text`, `privacy_text`, `button_label`, `thank_you` |
| GET | `/api/v1/marketing/pages/{page_id}/leads` | 🔒 | Page Leads |  |
| GET | `/api/v1/marketing/pages/{page_id}/preview` | 🔒 | Page Preview |  |
| POST | `/api/v1/marketing/pages/{page_id}/publish` | 🔒 | Publish Page | gửi: `on`* |
| POST | `/api/v1/marketing/pages/{page_id}/request-approval` | 🔒 | Request Page Approval |  |
| GET | `/api/v1/marketing/report` | 🔒 | Marketing Report | tham số: `month`* |
| GET | `/api/v1/marketing/traffic` | 🔒 | Traffic | tham số: `start`*, `end`* |

## materials

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/materials` | 🔒 | Create Material | gửi: `code`*, `name`*, `unit`*, `category`, `track_lots`, `min_stock` |
| PATCH | `/api/v1/materials/{material_id}` | 🔒 | Update Material | gửi: `name`, `unit`, `category`, `track_lots`, `min_stock`, `is_active` |

## me

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/me/photo` | 🔒 | My Photo |  |
| PUT | `/api/v1/me/photo` | 🔒 | Set Photo | gửi: `photo`* |

## my-week

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/my-week` | 🔒 | The signed-in employee's shifts, bookings and leave for the week (managers: anyone's). | tham số: `start_day`*, `employee_id`, `days` |

## notifications

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/notifications` | 🔒 | My Notifications |  |
| POST | `/api/v1/notifications/read` | 🔒 | Read Notifications | gửi: `ids` |

## organization

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/organization` | 🔒 | Get Organization |  |
| PATCH | `/api/v1/organization` | 🔒 | Rename the spa (owner). The AI introduces itself as the assistant of this name. | gửi: `name`* |

## packages

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/packages` | 🔒 | Service packages (gói dịch vụ) in the price list, with their sessions and the saving. | tham số: `include_inactive` |
| POST | `/api/v1/packages` | 🔒 | Create Package | gửi: `code`*, `name`*, `description`, `price_vnd`*, `valid_days`, `items`* |
| PATCH | `/api/v1/packages/{package_id}` | 🔒 | Update Package | gửi: `name`, `description`, `price_vnd`, `valid_days`, `is_active`, `items` |

## payroll

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/payroll` | 🔒 | Statement | tham số: `branch_id`*, `month`* |
| POST | `/api/v1/payroll/adjustments` | 🔒 | Add Adjustment | gửi: `branch_id`*, `month`*, `employee_id`*, `kind`*, `amount_vnd`*, `note`* |
| DELETE | `/api/v1/payroll/adjustments/{adjustment_id}` | 🔒 | Delete Adjustment |  |
| POST | `/api/v1/payroll/close` | 🔒 | Close | gửi: `branch_id`*, `month`* |
| POST | `/api/v1/payroll/expense` | 🔒 | Record Expense | gửi: `branch_id`*, `month`*, `method`, `paid_on`, `confirm_duplicate` |
| GET | `/api/v1/payroll/mine` | 🔒 | My Payslips |  |
| GET | `/api/v1/payroll/pay` | 🔒 | List Pay | tham số: `branch_id`* |
| PUT | `/api/v1/payroll/pay/{employee_id}` | 🔒 | Set Pay | gửi: `pay_type`, `base_salary_vnd`, `hourly_rate_vnd`, `allowance_vnd`, `insurance_salary_vnd`, `tax_mode`, `dependents` |
| POST | `/api/v1/payroll/reopen` | 🔒 | Reopen | gửi: `branch_id`*, `month`* |
| GET | `/api/v1/payroll/settings` | 🔒 | Get Settings |  |
| PUT | `/api/v1/payroll/settings` | 🔒 | Put Settings | gửi: `standard_workdays`, `hours_per_day`, `insurance_cap_vnd`, `unemployment_cap_vnd`, `personal_deduction_vnd`, `dependent_deduction_vnd`, `flat_tax_threshold_vnd`, `holidays` |

## permissions

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/permissions` | 🔒 | Which role has which permission and data scope ("permissions.view"). |  |
| PUT | `/api/v1/permissions` | 🔒 | Grant or withdraw permissions and set scopes per role (owner only). The owner always has everything. | gửi: danh sách |
| GET | `/api/v1/permissions/accounts` | 🔒 | Accounts |  |
| GET | `/api/v1/permissions/accounts/{user_id}` | 🔒 | What the role gives, the exceptions, and what the account may do in the end. |  |
| PUT | `/api/v1/permissions/accounts/{user_id}` | 🔒 | Save Account | gửi: `reason`*, `access_role`, `org_scope`, `scope_ref`, `branch_ids`, `exceptions`, `scopes` |
| GET | `/api/v1/permissions/history` | 🔒 | Newest first. There is no way to change or delete a line. | tham số: `role`, `user_id`, `kind`, `before`, `limit` |
| POST | `/api/v1/permissions/reset` | 🔒 | One role or all of them back to the defaults (owner only). | gửi: danh sách |

## profit

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/profit` | 🔒 | Report | tham số: `branch_id`*, `start`*, `end`* |
| GET | `/api/v1/profit/trend` | 🔒 | Trend | tham số: `branch_id`*, `months` |

## public

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/public/feedback/{token}` |  | Public View |  |
| POST | `/api/v1/public/feedback/{token}` |  | Submit | gửi: `ratings`* |
| POST | `/api/v1/public/landing/{slug}/lead` |  | Send Form | gửi: `full_name`*, `phone`*, `message`, `service_id`, `agree_privacy`, `marketing_consent`, `website`, `utm_source`, `utm_medium`, `utm_campaign` |
| POST | `/api/v1/public/leads/{organization_id}` |  | The website form. The answer is the same for a new customer, a known one and spam: nothing leaks. | gửi: `submission_key`*, `full_name`, `phone`, `email`, `country`, `language`, `interest`, `branch_id`, `message`, `website`, `elapsed_seconds`, `consent`, `marketing_consent`, `utm_source`, `utm_campaign`, `page` |
| GET | `/api/v1/public/webchat/conversations/{conversation_id}/messages` |  | Messages after ``after`` (a message id); poll every few seconds. | tham số: `after` |
| POST | `/api/v1/public/webchat/conversations/{conversation_id}/messages` |  | Send | gửi: `text`*, `client_message_id`* |
| GET | `/api/v1/public/webchat/{widget_key}/config` |  | Title, greeting and colour for the widget; the header always says when an AI replies. | tham số: `lang` |
| POST | `/api/v1/public/webchat/{widget_key}/conversations` |  | Start | gửi: `display_name` |

## push

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/push` | 🔒 | Push Status | tham số: `endpoint` |
| POST | `/api/v1/push/subscriptions` | 🔒 | Push Subscribe | gửi: `endpoint`*, `p256dh`*, `auth`* |
| POST | `/api/v1/push/test` | 🔒 | Send a test notification to every device of the caller, now (to see it works). |  |
| POST | `/api/v1/push/unsubscribe` | 🔒 | Push Unsubscribe | gửi: `endpoint`* |

## recall-rules

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/recall-rules` | 🔒 | List Rules |  |
| POST | `/api/v1/recall-rules` | 🔒 | Create Rule | gửi: `name`*, `interval_days`, `service_ids`*, `suggest_service_id`, `auto_send`, `days_before`, `follow_up_days` |
| PATCH | `/api/v1/recall-rules/{rule_id}` | 🔒 | Update Rule | gửi: `name`, `interval_days`, `service_ids`, `suggest_service_id`, `auto_send`, `days_before`, `follow_up_days`, `is_active` |

## recalls

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/recalls` | 🔒 | Recall List | tham số: `branch_id`*, `view` |
| POST | `/api/v1/recalls/contacts` | 🔒 | Record Contact | gửi: `customer_id`*, `rule_id`*, `method`*, `result`*, `note`, `call_back_day` |
| POST | `/api/v1/recalls/message` | 🔒 | Send Message | gửi: `customer_id`*, `rule_id`* |
| GET | `/api/v1/recalls/results` | 🔒 | Results | tham số: `branch_id`*, `start`*, `end`* |

## records

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/records` | 🔒 | List Records | tham số: `branch_id`, `customer_id`, `status`, `model`, `q` |
| POST | `/api/v1/records` | 🔒 | Create Record | gửi: `customer_id`*, `branch_id`*, `title`, `model`, `booking_id`, `plan_id`, `owner_employee_id`, `fields` |
| DELETE | `/api/v1/records/files/{file_id}` | 🔒 | Remove File | gửi: `reason` |
| GET | `/api/v1/records/files/{file_id}` | 🔒 | The file itself, after the permission and branch checks: there is no other URL to it. |  |
| GET | `/api/v1/records/follow-ups` | 🔒 | Due Follow Ups | tham số: `branch_id`*, `days` |
| PATCH | `/api/v1/records/follow-ups/{follow_up_id}` | 🔒 | Update Follow Up | gửi: `due_on`, `note`, `status`, `remind` |
| GET | `/api/v1/records/schema` | 🔒 | Schema |  |
| GET | `/api/v1/records/{record_id}` | 🔒 | Get Record |  |
| PATCH | `/api/v1/records/{record_id}` | 🔒 | Update Record | gửi: `title`, `status`, `owner_employee_id`, `transfer_note`, `fields` |
| POST | `/api/v1/records/{record_id}/entries` | 🔒 | Add Entry | gửi: `kind`*, `body`, `booking_id` |
| POST | `/api/v1/records/{record_id}/files` | 🔒 | Body: the raw file; Content-Type: its type (image/jpeg, image/png, image/webp, application/pdf). | tham số: `filename`, `category`, `note` |
| POST | `/api/v1/records/{record_id}/follow-ups` | 🔒 | Add Follow Up | gửi: `due_on`*, `note`, `remind` |

## reports

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/reports/ai-assistant` | 🔒 | Chat assistant KPIs: conversations, handoffs by reason, first response time, bookings and revenue. | tham số: `branch_id`*, `start_day`*, `end_day`* |
| GET | `/api/v1/reports/bookings` | 🔒 | Bookings filtered by period, branch, service, person and status together. | tham số: `start_day`*, `end_day`*, `branch_id`, `service_id`, `employee_id`, `status` |
| GET | `/api/v1/reports/bookings/export` | 🔒 | Bookings Export | tham số: `start_day`*, `end_day`*, `branch_id`, `service_id`, `employee_id`, `status` |
| GET | `/api/v1/reports/kpi` | 🔒 | Revenue, completed services, returning customers, sales show-up rate, channels. | tham số: `branch_id`*, `start_day`*, `end_day`* |
| GET | `/api/v1/reports/revenue` | 🔒 | Revenue, discounts and money in per day or month (accounting). | tham số: `start_day`*, `end_day`*, `group`, `branch_id` |
| GET | `/api/v1/reports/revenue/collaborators` | 🔒 | Revenue of the customers each CTV brought. | tham số: `start_day`*, `end_day`*, `branch_id` |
| GET | `/api/v1/reports/revenue/employees` | 🔒 | Each employee's part of the revenue, per role. | tham số: `start_day`*, `end_day`*, `branch_id` |
| GET | `/api/v1/reports/revenue/services` | 🔒 | Revenue per service: how many done, customers, list price, discount, revenue. | tham số: `start_day`*, `end_day`*, `branch_id` |
| GET | `/api/v1/reports/sales-book` | 🔒 | The month as the clinic's own sheet (bảng tổng hợp doanh thu): sales, money in, what is still owed, totals. | tham số: `month`*, `branch_id` |
| GET | `/api/v1/reports/sales-book/export.xlsx` | 🔒 | Sales Book Export | tham số: `month`*, `branch_id` |
| GET | `/api/v1/reports/utilization` | 🔒 | Schedule fill rate per employee and per hour of day (find empty hours to fill). | tham số: `branch_id`*, `start_day`*, `end_day`* |

## resources

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/resources` | 🔒 | Create Resource | gửi: `branch_id`*, `name`*, `resource_type`* |
| POST | `/api/v1/resources/{resource_id}/activate` | 🔒 | Activate Resource |  |
| POST | `/api/v1/resources/{resource_id}/deactivate` | 🔒 | Deactivate Resource |  |

## roles

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/roles` | 🔒 | Create Role | gửi: `name`*, `description`, `base_role`, `copy_from` |
| PATCH | `/api/v1/roles/{key}` | 🔒 | Update Role | gửi: `name`, `description`, `is_active` |

## security

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/security` | 🔒 | Overview |  |
| GET | `/api/v1/security/access` | 🔒 | Access | tham số: `user_id`, `customer_id`, `action`, `days` |
| POST | `/api/v1/security/alerts/{alert_id}/resolve` | 🔒 | Resolve | gửi: `note`* |
| POST | `/api/v1/security/exports` | 🔒 | A file the web app makes by itself from what is on the screen (payroll, timesheet): asked for and written down like the ones the server makes. | gửi: `label`*, `rows` |
| GET | `/api/v1/security/logins` | 🔒 | Sign-ins to the spa's accounts (who, when, from where, result) and accounts locked right now. | tham số: `days`, `failures_only` |
| POST | `/api/v1/security/logins/{user_id}/unlock` | 🔒 | Owner: lift a sign-in lockout early, after checking with the person. |  |
| PATCH | `/api/v1/security/settings` | 🔒 | Update Settings | gửi: `alerts_enabled`, `max_customers_per_hour`, `max_export_rows`, `max_failed_logins`, `work_start_hour`, `work_end_hour`, `hide_phones`, `watermark`, `block_copy`, `lock_minutes` |

## service-materials

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/service-materials` | 🔒 | Service Norms |  |
| PUT | `/api/v1/service-materials/{service_id}` | 🔒 | Set Norms | gửi: `materials`* |
| GET | `/api/v1/service-materials/{service_id}/lots` | 🔒 | Lots For Service | tham số: `branch_id`* |

## services

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/services` | 🔒 | With branch_id: only the services of the business models that branch runs. | tham số: `include_inactive`, `branch_id` |
| POST | `/api/v1/services` | 🔒 | Create Service | gửi: `code`*, `name`*, `category`, `description`, `duration_minutes`*, `buffer_minutes`, `price_vnd`, `price_varies`, `price_note`, `vat_rate`, `resource_types`, `commission_group` |
| PATCH | `/api/v1/services/{service_id}` | 🔒 | Update Service | gửi: `name`, `category`, `description`, `duration_minutes`, `buffer_minutes`, `price_vnd`, `price_varies`, `price_note`, `vat_rate`, `is_active`, `resource_types`, `commission_group` |
| PUT | `/api/v1/services/{service_id}/commission-group` | 🔒 | Put a service in a commission group (its group rates apply), or take it out (none). | gửi: `commission_group` |

## setup

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/setup/bootstrap` |  | First run only: create the organization, first branch and owner account. | gửi: `organization_name`*, `branch_name`*, `timezone`, `owner_email`*, `owner_name`*, `owner_password`* |

## shifts

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/shifts` | 🔒 | List Shifts | tham số: `branch_id`*, `start_day`*, `end_day`*, `employee_id`, `elsewhere` |
| POST | `/api/v1/shifts` | 🔒 | Create one or many shifts (e.g. a whole week). All or nothing. | gửi: `shifts`* |
| POST | `/api/v1/shifts/{shift_id}/cancel` | 🔒 | Cancel Shift |  |

## site-articles

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/site-articles` | 🔒 | List Article | tham số: `stage`, `q` |
| POST | `/api/v1/site-articles` | 🔒 | Create Article | gửi: `title`*, `kind`, `channel`, `brief`, `kpi`, `body`, `owner_user_id`, `deadline`, `is_medical`, `uses_ai`, `license_note`, `file_id`, `show_on_site` |
| GET | `/api/v1/site-articles/{item_id}` | 🔒 | Get Article |  |
| PATCH | `/api/v1/site-articles/{item_id}` | 🔒 | Update Article | gửi: `expected_version`, `title`, `kind`, `channel`, `brief`, `kpi`, `body`, `owner_user_id`, `deadline`, `is_medical`, `uses_ai`, `license_note`, `file_id`, `show_on_site` |
| POST | `/api/v1/site-articles/{item_id}/actions` | 🔒 | Act On Article | gửi: `action`*, `note` |
| POST | `/api/v1/site-articles/{item_id}/translations` | 🔒 | Translate | gửi: `language`* |

## staff-accounts

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/staff-accounts` | 🔒 | List Staff Accounts |  |
| POST | `/api/v1/staff-accounts` | 🔒 | Create a login for a staff member (role, optional branch limit, linked employee). | gửi: `email`*, `full_name`*, `password`*, `role`*, `branch_id`, `employee_id`, `all_branches` |
| PATCH | `/api/v1/staff-accounts/{user_id}` | 🔒 | Change role or branch limit (null = all branches), lock/unlock (active), or set a new password. | gửi: `role`, `branch_id`, `all_branches`, `employee_id`, `active`, `password`, `reset_mfa` |

## stock

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/stock` | 🔒 | Stock | tham số: `branch_id`* |
| POST | `/api/v1/stock/count` | 🔒 | Count Stock | gửi: `branch_id`*, `material_id`*, `counted`*, `note` |
| GET | `/api/v1/stock/lots/{lot_id}` | 🔒 | Trace Lot |  |
| GET | `/api/v1/stock/movements` | 🔒 | Movements | tham số: `branch_id`*, `start`*, `end`*, `material_id` |
| GET | `/api/v1/stock/receipts` | 🔒 | Goods Receipts | tham số: `branch_id`*, `start`*, `end`* |
| POST | `/api/v1/stock/receipts` | 🔒 | Receive Goods | gửi: `branch_id`*, `supplier_id`*, `invoice_no`, `note`, `vat_vnd`, `lines`* |
| POST | `/api/v1/stock/receipts/{receipt_id}/void` | 🔒 | Void Goods Receipt | gửi: `reason` |
| POST | `/api/v1/stock/use` | 🔒 | Use Manually | gửi: `branch_id`*, `material_id`*, `quantity`*, `lot_id`, `customer_id`, `note` |
| POST | `/api/v1/stock/write-off` | 🔒 | Write Off | gửi: `lot_id`*, `quantity`*, `reason`*, `note` |

## suppliers

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/suppliers` | 🔒 | List Suppliers | tham số: `include_inactive` |
| POST | `/api/v1/suppliers` | 🔒 | Create Supplier | gửi: `name`*, `kind`, `phone`, `tax_code`, `address`, `note` |
| PATCH | `/api/v1/suppliers/{supplier_id}` | 🔒 | Update Supplier | gửi: `name`, `kind`, `phone`, `tax_code`, `address`, `note`, `is_active` |
| GET | `/api/v1/suppliers/{supplier_id}/statement` | 🔒 | Supplier Statement |  |

## system

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/system` | 🔒 | System |  |
| POST | `/api/v1/system/backup` | 🔒 | Backup Now |  |

## tax

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/tax/income` | 🔒 | Income | tham số: `year`* |
| GET | `/api/v1/tax/periods/{period}` | 🔒 | Tax Period |  |
| POST | `/api/v1/tax/periods/{period}/approve` | 🔒 | Tax Approve |  |
| POST | `/api/v1/tax/periods/{period}/check` | 🔒 | Tax Check |  |
| POST | `/api/v1/tax/periods/{period}/prepare` | 🔒 | Tax Prepare |  |
| POST | `/api/v1/tax/periods/{period}/reopen` | 🔒 | Tax Reopen | gửi: `reason` |
| GET | `/api/v1/tax/vat` | 🔒 | Vat | tham số: `period`* |

## team-schedule

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/team-schedule` | 🔒 | Everyone's shifts, leave and bookings per day, in the past or to come (owner and managers). | tham số: `branch_id`*, `start_day`*, `days` |

## teams

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/teams` | 🔒 | List Teams | tham số: `branch_id` |
| POST | `/api/v1/teams` | 🔒 | Create Team | gửi: `branch_id`*, `name`* |
| PATCH | `/api/v1/teams/{team_id}` | 🔒 | Update Team | gửi: `name`, `is_active`, `lead_employee_id`, `member_ids` |

## tickets

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/tickets` | 🔒 | List Tickets | tham số: `kind`* |
| POST | `/api/v1/tickets` | 🔒 | Create Ticket | gửi: `kind`*, `title`*, `description`, `module`, `clause`, `severity`, `owner_user_id`, `deadline`, `details` |
| GET | `/api/v1/tickets/{ticket_id}` | 🔒 | Get Ticket |  |
| PATCH | `/api/v1/tickets/{ticket_id}` | 🔒 | Update Ticket | gửi: `title`, `description`, `module`, `clause`, `severity`, `owner_user_id`, `deadline`, `details` |
| POST | `/api/v1/tickets/{ticket_id}/move` | 🔒 | Move Ticket | gửi: `status`*, `note` |

## timesheet

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/timesheet` | 🔒 | Bảng công: each staff member's days (check-ins, leave, holidays, absences, corrections) and totals. | tham số: `branch_id`*, `start_day`*, `end_day`* |
| PUT | `/api/v1/timesheet/day` | 🔒 | Correct a day (code), or give it back to what the system records (no code); the reason is required. | gửi: `branch_id`*, `employee_id`*, `day`*, `code`, `reason`* |
| GET | `/api/v1/timesheet/period` | 🔒 | Workdays over an accounting period (quarter, year, any range up to a year): totals and each month. | tham số: `branch_id`*, `start_day`*, `end_day`* |

## web-leads

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/web-leads` | 🔒 | List Web Leads | tham số: `days`, `status` |
| POST | `/api/v1/web-leads/{lead_id}/not-spam` | 🔒 | Not Spam |  |

## week-requests

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| GET | `/api/v1/week-requests` | 🔒 | List Week Requests | tham số: `branch_id`*, `status` |
| GET | `/api/v1/week-requests/mine` | 🔒 | My Week Request | tham số: `week`* |
| PUT | `/api/v1/week-requests/mine` | 🔒 | Save Week Request | gửi: `week`*, `off`*, `half`, `note` |
| POST | `/api/v1/week-requests/{request_id}/approve` | 🔒 | Approve Week | gửi: `note` |
| POST | `/api/v1/week-requests/{request_id}/reject` | 🔒 | Reject Week | gửi: `note` |

## wifi-attendance

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/wifi-attendance/approve` | 🔒 | Approve | gửi: `ids`* |
| POST | `/api/v1/wifi-attendance/days/{day_id}` | 🔒 | Decide | gửi: `action`*, `check_in`, `check_out`, `note` |
| GET | `/api/v1/wifi-attendance/me` | 🔒 | Mine |  |
| PUT | `/api/v1/wifi-attendance/me/days/{day}` | 🔒 | Explain | gửi: `check_in`*, `check_out`*, `reason`* |
| DELETE | `/api/v1/wifi-attendance/me/phone/{branch_id}` | 🔒 | Unlink |  |
| POST | `/api/v1/wifi-attendance/me/start` | 🔒 | Start | gửi: `branch_id`*, `purpose`*, `consent` |
| GET | `/api/v1/wifi-attendance/staff` | 🔒 | Staff | tham số: `branch_id`*, `day`* |

## work

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| POST | `/api/v1/work/bookings/{booking_id}/assign` | 🔒 | Assign | gửi: `employee_id`*, `expected_version`* |
| GET | `/api/v1/work/bookings/{booking_id}/candidates` | 🔒 | Candidates |  |
| GET | `/api/v1/work/leads` | 🔒 | List Leads |  |
| PUT | `/api/v1/work/leads/{category}` | 🔒 | Set Leads | gửi: `user_ids` |
| GET | `/api/v1/work/me` | 🔒 | Which categories this user assigns (null: all of them; []: none, so no queue screen). |  |
| GET | `/api/v1/work/queue` | 🔒 | Work Queue | tham số: `branch_id`*, `day` |

## work-month

| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |
|---|---|---|---|---|
| PUT | `/api/v1/work-month` | 🔒 | How many workdays make a full month, for one branch and month. | gửi: `branch_id`*, `month`*, `workdays`* |
