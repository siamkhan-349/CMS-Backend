# Coaching Management — Django Database Blueprint

Derived from mock data in `src/lib/mockData/`. Target: PostgreSQL, Django ORM + DRF.

## App Split

| App | Responsibility | Source files |
|---|---|---|
| `accounts` | Users / auth (admins, coaching users) | `coach_admins.json`, `coaching_users.json` |
| `core` | Platform config, sms balance, modules/subscription, filter options, payment methods | `system_config.json`, `sms_balance.json`, `modules.json`, `subscriptions.json`, `filter_options.json`, `payment_methods.json` |
| `academics` | Class, batch, subject, routine | `subject.json`, `routines.json` |
| `students` | Students + guardians, student-subject fees | `students.json` |
| `staff` | Teachers, employees, leaves | `teachers.json`, `employees.json`, `leaves.json` |
| `attendance` | Student + staff attendance | `attendance.json`, `staffAttendance.json` |
| `exams` | Result headers/entries, OMR exams/marks/templates | `results.json`, `exam.json`, `omr_templates.json` |
| `finance` | Payments, payroll | `payments.json`, `salary.json` |
| `sms` | Templates, messages | `sms_templates.json`, `sms_messages.json` |
| `events` | Events/news | `events.json` |

## Global Conventions

- **ID strategy**: mock files use prefixed string IDs (`tch_001`, `stu_001`, `cls_011`, `bat_001`, `pay_001`, ...). Keep them for API compatibility, except for students: a student is addressed by its numeric PK everywhere the app names one, and `Student` has no `public_id` column at all.
  - Every other model gets an auto `BigAutoField` PK **plus** a `public_id = CharField(max_length=64, unique=True, db_index=True)` that stores the mock string id verbatim.
  - All mock FK references (`classId`, `batchId`, `teacherId`, `employeeId`, `templateId`, `examId`) are resolved by `public_id` during seeding, then stored as real FKs. `studentId` is resolved against the students `seed_students` created, remembering the mock row against the student it made.
- **Enums**: all `status`/`type`/`mode` string fields use Django `TextChoices`.
- **Money**: use `DecimalField(max_digits=12, decimal_places=2)`.
- **Dates**: mock stores `YYYY-MM-DD` → `DateField`; `createdAt/updatedAt`/timestamps → `DateTimeField(auto_now_add=True)` / `auto_now=True`. Preserve `createdAt`/`updatedAt` values from seed data by allowing direct set (bypass `auto_now` during seeding, or copy into separate fields).
- **JSON**: only genuinely dynamic structures stay as `JSONField` (answer keys, answers, sms variables, module dependencies).
- **Soft config singletons** (`system_config`, `sms_balance`): single-row tables (`id` constrained).
- **Add app-independent mixins** (`TimeStampedModel`, `StatusModel`) in `core`.

---

## 1. `accounts`

### Model: `User` (Django custom user, `AbstractBaseUser` + `PermissionsMixin`)
Source: `coaching_users.json`, `coach_admins.json`

| Field | Type | Notes |
|---|---|---|
| username | CharField | unique, login |
| password | CharField | hashed |
| name | CharField(255) | |
| role | CharField | choices: `superadmin`, `admin`, `teacher`, `accountant`, `parent` |
| phone | CharField(20) | blank |
| status | CharField | choices: active/inactive |
| last_login | DateTimeField null | |
| profile_id (polymorphic) | GenericForeignKey → Teacher / Employee / StudentGuardian | `coaching_users.profileId` |
| children | M2M `User`, blank | parent ↔ student users (`children[]`) |
| public_id | CharField unique | `cu_/ca_` ids |
| created_at / updated_at | DateTimeField | |

Seeder: `coach_admins.json` → role `admin`; `coaching_users.json` → roles per `role` field.

---

## 2. `core`

### `SystemConfig` (singleton)
Source: `system_config.json`
- `platform_name`, `support_email`, `default_seat_limit` (PositiveInteger), `invite_only` (bool), `maintenance_mode` (bool), `institute_type` (choices: coaching/school/college/others), `updated_at`.

### `SmsBalance` (singleton)
Source: `sms_balance.json`
- `total` (Decimal), `used` (Decimal).

### `Module`
Source: `modules.json`
- `key` unique, `name`, `description`, `category`, `base_price` (Decimal), `discount_percent` (Decimal), `is_mandatory` (bool), `status`, `dependencies` (JSON list of keys).

### `Subscription` (singleton-ish, keep list-capable)
Source: `subscriptions.json`
- `status`, `enabled_modules` (JSON list of module keys), `updated_at`.

### `FilterOption`
Source: `filter_options.json`
- `category` (choices: class/batch/exam/...), `label`, `value`, `is_active`, `created_at`, `updated_at`.
- Unique: `(category, value)`.
- **Class** and **Batch** are *not* real tables in the mock — they exist only as `filter_options` rows with ids `cls_/bat_`. Options:
  1. Use `FilterOption` rows directly and FK to them via GenericForeignKey, **or**
  2. Promote **Class** and **Batch** to real tables (`id`, `label`, `batch.class`) and seed from filter rows.
- Recommend option 2 (real FK integrity for routines/results/payments). `students.classId`/`batchId`, `routines.classId`/`batchId`, `results.classId`/`batchId` then become real FKs.

### `PaymentMethod`
Source: `payment_methods.json` (`methods[]`)
- `label`, `type` (cash/bank/bkash/nojokh/mobile), `account_holder`, `account_number`, `instructions`, `enabled` (bool), `sort_order`.

---

## 3. `academics`

### `ClassRoom` (if option 2 chosen)
- `label`, `public_id` (e.g. `cls_011`).
### `Batch`
- `label`, FK → `ClassRoom`.

### `Subject`
Source: `subject.json`
- `category`, `label`, `class_name` or FK→`ClassRoom`, `amount` (Decimal, nullable), `status`, `is_active`.
- Note: `className` copied as string field — tie to class table via FK if adoption = option 2.

### `Routine`
Source: `routines.json`
| Field | Notes |
|---|---|
| class FK → ClassRoom | index |
| batch FK → Batch, nullable | index |
| subject | FK→Subject or CharField (mock stores name) — prefer FK |
| teacher FK → Teacher | index |
| room | CharField |
| day | choices: Sat..Fri |
| start_time / end_time | TimeField |
| status | active/inactive |
| routine_type | e.g. regular/review/extra |
| Unique | `(class, batch, room, day, start_time)` |

---

## 4. `students`

### `Student`
Source: `students.json`

| Field | Type | Notes |
|---|---|---|
| name | CharField | |
| gender | choices: male/female | |
| date_of_birth | DateField null | |
| phone | CharField(20) | |
| address | TextField blank | |
| roll | PositiveInteger null | |
| status | choices: active/inactive/... | index |
| class FK / batch FK | → academics | index |
| institute_name | CharField blank | |
| admission_date | DateField null | |
| subjects | M2M→Subject **through** `StudentSubject` | denormalized `subjects{}` map |
| total_amount / paid_amount / due_amount | Decimal | **denormalized** fee rollup, maintained on payment save |
| Unique | `(class, batch, roll)` | |
| Indexes | `(class, batch)` | |

### `StudentSubject`
Normalizes `students.subjects` map (`subject → amount`).
- `student` FK, `subject` FK, `amount` (Decimal).
- Unique: `(student, subject)`.

### `Guardian`
Normalizes guardian fields (`guardianName`, `guardianPhone`, `guardianPhone2`).
- `student` FK (OneToOne), `name`, `phone`, `phone2`.
- Optional: link `User.profile_id` for guardian login.

---

## 5. `staff`

### `Teacher`
Source: `teachers.json`
- `name`, `phone`, `designation`, `department`, `joining_date`, `salary_type` (fixed/percent), `basic_salary` (Decimal), `status`.
- Optional Linked: `User.profile_id` for teacher login.

### `Employee`
Source: `employees.json`
| Field | Notes |
|---|---|
| name, phone, address, role, department | |
| joining_date | |
| status | |
| salary_type / basic_salary | |
| type | choices: `teacher` / `staff` |
| teacher FK → Teacher | nullable; set when `type=teacher` (mock `teacherId`) |
| Unique | `type=teacher` rows unique on `teacher` FK |

### `Leave`
Source: `leaves.json`
- `teacher` FK → Teacher (index), `type` (leave/casual/sick/special/other), `start_date`/`end_date` (Date), `days` (PositiveInteger), `reason`, `status` (pending/approved/rejected), `salary_deductible` (bool), `note`, `created_at`, `resolved_at`.
- Validate `days` = `end_date - start_date + 1`.

---

## 6. `attendance`

### `StudentAttendance`
Source: `attendance.json` (10 696 rows)
- `student` FK, `class` FK, `batch` FK (nullable), `date` (Date), `status` (present/absent/late/leave/holiday).
- **Unique: `(student, class, batch, date)`** — idempotent upsert.
- Index: `(class, batch, date)` for daily sheet queries.

### `StaffAttendance`
Source: `staffAttendance.json`
- `staff_id` (CharField — mock `staffId`, could be teacher/staff id), `staff_type` (choices), `date`, `status`.
- Resolve `staffId` → Teacher or Employee at seed time if possible; else keep `staff_id` string + index.
- **Unique: `(staff_id, staff_type, date)`**.

---

## 7. `exams`

### `ResultHeader`
Source: `results.json` → `results[]`
- `exam_name`, `exam_date` (Date), `class` FK, `batch` FK, `subject` FK/CharField,
- `full_marks`, `pass_marks`, `mcq_full_marks`, `mcq_pass_marks`, `written_full_marks`, `written_pass_marks`,
- `pass_rule` (e.g. combined/any), `status` (draft/published), `published_at` (DateTime null), timestamps.
- Index: `(class, batch, exam_date)`, `(subject)`.

### `ResultEntry`
Source: `results.json` → `results[].entries[]`
- `result` FK → ResultHeader, `student` FK, `student_name` (cached display), `mcq_marks` (Decimal), `written_marks` (Decimal), `marks_obtained` (Decimal), `remarks`.
- **Unique: `(result, student)`**.
- Cascades from parent delete.

### `OmrExam`
Source: `exam.json` → `omrExams[]`
- `exam_name`, `exam_date`, `subject`, `type` (mcq/written/combined), `total_questions`, `per_mcq_marks`, `per_mcq_negative_marks`, `total_sets`, `mcq_total`, `written_total`, `total_marks`, `status`,
- `answer_keys` **JSONField** (per set → key map).

### `OmrMark`
Source: `results.json` → `omr_marks[]`
- `exam` FK → OmrExam, `student` FK, `roll`, `student_name`, `question_set`, `answers` **JSONField**, `evaluated_by_omr` (bool), `correct_count`, `wrong_count`, `skipped_count`, `marks_obtained`, `total_marks`, `grade`.
- **Unique: `(exam, student, question_set)`**.
- Index: `(exam, question_set)`.

### `OmrTemplate`
Source: `omr_templates.json`
- `name`, `omr_set`, `mode` (choices), timestamps.

### `OmrTemplateSubject`
Source: `omr_templates.json` → `subjects[]`
- `template` FK, `subject`, `total_questions`, `per_mcq_marks`, `pass_marks`, `negative_mark`, `pass_mode`.
- **Unique: `(template, subject)`**.

---

## 8. `finance`

### `Payment`
Source: `payments.json` (792 rows)
| Field | Notes |
|---|---|
| student FK → Student | index |
| fee_type | choices: admission/monthly/exam/re-registration/other |
| amount, discount, paid, due | Decimal |
| status | choices: paid/pending/partial/cancelled |
| payment_method FK → PaymentMethod | nullable; mock stores label |
| payment_date | Date, index |
| collector_name | CharField |
| receipt_number | CharField, **unique** |
| notes | TextField |
| Index | `(student, payment_date)` |

Side effect: on create/confirm, update `Student.total_amount/paid_amount/due_amount` (or use DB view + cached counters).

### `SalaryRecord`
Source: `salary.json`
| Field | Notes |
|---|---|
| employee FK → Employee | index; mock `employeeId` |
| teacher FK → Teacher | nullable; mock `teacherId` |
| month (1-12), year (int) | |
| basic, allowance, deduction, bonus | Decimal |
| net_salary, gross_salary | Decimal |
| status | choices: pending/paid/... |
| attendance_days, present_days, absent_days, late_days | PositiveInteger |
| payment_date | Date null |
| notes | TextField |
| **Unique `(employee, month, year)`** | one record per employee-month |

---

## 9. `sms`

### `SmsTemplate`
Source: `sms_templates.json`
- `name`, `type` (attendance/payment/receipt/result/others), `body` (Text), `variables` (JSON list — `{{var}}` placeholders).

### `SmsMessage`
Source: `sms_messages.json`
- `template` FK (nullable), `template_name`/`template_type` (cached), `recipient_type`, `recipient_id` (CharField — polymorphic ref), `recipient_name`, `phone`, `message` (Text), `status` (sent/pending/failed), `sent_at`.
- Index: `(recipient_type, recipient_id)`, `(phone)`, `(status, sent_at)`.

---

## 10. `events`

### `Event`
Source: `events.json`
- `title`, `description` (Text), `event_date`, `publish_date`, `type` (news/exam/meeting/notice), `location`, `audience` (students/teachers/all), `status`, timestamps. Numeric pk is the API id; `image_url`/`attachment_url`/`public_id` were removed (0003).
- Index: `(event_date)`, `(status, publish_date)`.

---

## Cross-Cutting Notes

- **Admin**: register all models with list filters on `status`/`class/batch/date`; use `SearchFields` on `public_id`, `name`.
- **DRF**: read endpoints for lists; `SelectRelated` for FKs, indexes justify `FilterBackends` on `class_id`, `batch_id`, `student_id`, `teacher_id`, `date__range`, `status`.
- **Seeding**: script reads mock JSON → resolve `public_id`s → bulk-create; always `update_or_create` keyed on `public_id` for idempotency. Set timestamps explicitly by disabling `auto_now` via a `seeding` flag or `ModelState.internal` trick.
- **Migrations**: one initial migration per app; enable `postgresql` `Bitfield`/`JSONField` defaults not required (native JSONB via `db.models.JSONField`).
- **Big data volumes**: `attendance.json` (10.6k), `payments.json` (792), `routines.json` (209), `salary.json` (105) → unique constraints keep upserts cheap.