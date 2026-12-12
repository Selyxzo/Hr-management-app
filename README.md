# HeiMa HR Management System

A Django REST Framework backend for HR operations, including employee and
recruitment APIs. The recruitment email pipeline connects a Gmail mailbox,
queues message processing with Celery, and uses Gemini to classify emails and
extract candidate information.

> **Scope:** this repository contains the Django API and a React/Vite frontend.
> Both are configured for local development and are not production-ready.

## Architecture

```text
HR client
   │ REST API (JWT)
   ▼
Django / DRF ───── PostgreSQL
   │
   ├── Gmail OAuth + Gmail API (read-only)
   │       └── imports emails and supported attachments
   │
   └── Redis broker ◄──── Celery Beat (polls every 5 minutes)
              │
              └────────── Celery worker
                              ├── extracts PDF, DOCX, and TXT text
                              ├── calls Gemini for structured analysis
                              └── saves results through recruitment models
```

## Frontend

The React application lives in `frontend/`. It uses React Router, TanStack
Query, Zustand, and English/Romanian translations. Its HR workspace includes
the employee directory, recruitment pipeline and email review, leave requests,
offboarding checklists, and Gmail integration settings. Email retry and workflow
actions follow API hypermedia links; Gmail can be disconnected and replaced
without deleting previously imported recruiting records.

Start the backend using Docker Compose, then run the frontend in a separate
terminal:

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

The frontend is served at `http://localhost:5173`; configure
`VITE_API_BASE_URL` in `frontend/.env.local` if the API uses another address.
See `frontend/src/features/` for the feature-based component structure.

### Services

| Service | Purpose |
| --- | --- |
| `web` | Django development server, REST API, and automatic migrations at startup |
| `db` | PostgreSQL 17 database, persisted in the `postgres_data` Docker volume |
| `redis` | Celery broker and result backend |
| `celery` | Asynchronous Gmail synchronization and recruitment email processing |
| `celery-beat` | Enqueues Gmail synchronization every five minutes |

### Django apps

- `accounts`: email-based user accounts, roles, and JWT authentication.
- `employees`: employee management API.
- `recruitment`: job positions, candidates, applications, activity, attachments,
  and recruitment email records.
- `integrations`: Gmail OAuth, encrypted credential storage, and synchronization.
- `ai_processing`: CV text extraction and Gemini processing tasks.
- `leave_management`: leave types, requests, approval history, balances, and
  role-scoped leave APIs.
- `offboarding`: resignation processes, generated checklist tasks, and HR APIs.

Recruitment records remain in the existing recruitment models. The Gmail and
AI apps do not create duplicate candidate, email, or application records.

## Requirements

- Docker Desktop with Docker Compose, or Python 3.13 and the dependencies in
  `requirements.txt` for local development.
- A Google Cloud project with the Gmail API enabled and an OAuth **Web
  application** client.
- A Gemini API key.
- An active HR-manager account to use protected API endpoints.

## Configuration

Create a `.env` file at the project root. Do not commit it; `.env` is listed in
`.gitignore`.

The project expects these variables:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Django signing key; set a unique, private value |
| `DEBUG` | Django debug mode; use `True` only for local development |
| `DB_NAME` | PostgreSQL database name |
| `DB_USER` | PostgreSQL username |
| `DB_PASSWORD` | PostgreSQL password |
| `DB_HOST` | Database host; Compose overrides this to `db` |
| `DB_PORT` | Database port; Compose overrides this to `5432` |
| `GEMINI_API_KEY` | Gemini API credential |
| `GEMINI_MODEL` | Optional model name; defaults to `gemini-2.5-flash` |
| `GMAIL_CLIENT_ID` | OAuth client ID from Google Cloud |
| `GMAIL_CLIENT_SECRET` | OAuth client secret from Google Cloud |
| `GMAIL_REDIRECT_URI` | OAuth callback URL (see below) |
| `GMAIL_ENCRYPTION_KEY` | Fernet key used to encrypt saved Gmail credentials |

Generate a Fernet key using the installed project dependencies:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the encryption key stable and backed up securely. If it is lost, the
stored Gmail OAuth credentials cannot be decrypted.

### Google OAuth setup

1. Enable the Gmail API in the Google Cloud project.
2. Configure the OAuth consent screen and add the intended HR users as testers
   if the app remains in testing mode.
3. Create/download a Google OAuth **Web application** client.
4. Add this exact authorized redirect URI to that client:

   ```text
   http://localhost:8000/api/integrations/gmail/callback/
   ```

5. Set the client ID, client secret, redirect URI, and Fernet key in `.env`.
   The configured Gmail scope is read-only.
6. Recreate containers after changing `.env` so the services load updated
   environment values:

   ```bash
   docker compose up -d --force-recreate web celery celery-beat
   ```

Keep OAuth credentials private; never paste them into source code, issues, or
logs.

## Run locally with Docker Compose

From the project root:

```bash
docker compose up --build -d
docker compose ps
```

The web container applies committed Django migrations on startup. Create an
initial administrator/HR account when needed:

```bash
docker compose exec web python manage.py createsuperuser
```

Useful operational commands:

```bash
docker compose logs -f web
docker compose logs -f celery
docker compose logs -f celery-beat
docker compose exec web python manage.py check
docker compose exec web python manage.py test
```

The leave management module includes focused workflow and API tests. The
remaining applications have limited test coverage; production deployment
should be preceded by broader testing.

The API is available at `http://localhost:8000/`. Django admin is at
`http://localhost:8000/admin/`.

## Authentication and API overview

Most account, employee, recruitment, Gmail integration, and leave endpoints
require JWT authentication. Obtain a token with the user's email and password:

```http
POST /api/accounts/token/
Content-Type: application/json

{"email": "hr@example.com", "password": "your-password"}
```

Send the returned access token as `Authorization: Bearer <access-token>`.
Protected management endpoints require the authenticated user's role to be
`HR_MANAGER`.

### Hypermedia and errors

Successful API resources include an `_links` object. Each link has an `href`,
an HTTP `method`, and a representation `type`; links describe available
actions and related resources. Unpaginated collection responses use
`{"items": [...], "_links": {...}}`. Paginated responses keep `results` and
include collection and page-navigation links. Clients should follow these
links for actions and related resources.

API errors use RFC 9457 Problem Details with the `application/problem+json`
media type. Validation errors include an `errors` array with a message and a
JSON Pointer into the submitted request, such as `#/start_date`. The HTTP
status and body `status` member match. See
[RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html).

| Endpoint | Purpose |
| --- | --- |
| `POST /api/accounts/token/` | Obtain JWT access and refresh tokens |
| `GET /api/` | Discover the API entry point and available resource collections |
| `POST /api/accounts/token/refresh/` | Refresh an access token |
| `GET/PATCH /api/accounts/me/` | Read/update the current user |
| `/api/accounts/users/` | HR user management |
| `/api/employees/` | Employee listing/creation and detail/status routes |
| `/api/recruitment/positions/` | Job positions |
| `/api/recruitment/candidates/` | Candidates and candidate notes |
| `/api/recruitment/candidates/{id}/notes/{id}/` | Read a candidate note |
| `/api/recruitment/applications/` | Applications and application status |
| `POST /api/recruitment/applications/` | Create an application with a candidate and optional open position |
| `POST /api/recruitment/applications/{id}/position/` | Assign, change, or clear an application position |
| `GET /api/recruitment/emails/` | Recruitment email inbox |
| `GET /api/integrations/gmail/connect/` | Generate a Google authorization URL |
| `GET /api/integrations/gmail/callback/` | Google OAuth callback; signed state expires after 10 minutes |
| `GET /api/integrations/gmail/status/` | Gmail connection status |
| `POST /api/integrations/gmail/sync/` | Queue an immediate Gmail synchronization |
| `POST /api/integrations/gmail/disconnect/` | Remove the saved Gmail connection; imported HR records are retained |
| `POST /api/recruitment/emails/{id}/process/` | Retry processing an email that is pending, failed, or needs review |
| `POST /api/recruitment/emails/{id}/review/` | Manually create an application, leave request, or offboarding process from a failed or review-needed email, or dismiss it |
| `/api/leave/types/` | List active leave types; HR can create and edit types |
| `/api/leave/requests/` | List visible requests or submit a personal request |
| `/api/leave/requests/{id}/` | Read a request visible to the authenticated user |
| `POST /api/leave/requests/{id}/approve/` | HR or the employee's direct manager approves a pending request |
| `POST /api/leave/requests/{id}/reject/` | HR or the employee's direct manager rejects a pending request |
| `POST /api/leave/requests/{id}/cancel/` | Employee cancels own pending request; HR cancels approved request |
| `GET /api/leave/requests/{id}/approvals/` | Chronological decision and cancellation history |
| `/api/leave/approvals/` | List visible leave approval events |
| `/api/leave/balances/` | Read visible balances; HR can create/update allocations |
| `/api/offboarding/processes/` | List/create HR offboarding processes and their generated checklist |
| `/api/offboarding/processes/{id}/complete/` | Complete after all tasks are done and mark employee inactive |
| `/api/offboarding/tasks/{id}/complete/` | Complete an offboarding checklist task |

Leave list endpoints use page-number pagination (`page_size` defaults to 20,
maximum 100). Request filters include `status`, `leave_type`, `employee`,
`start_date`, `end_date`, and `year`. Employee and manager results remain
scoped to the current employee and their direct reports regardless of filters.

## Leave management

The leave module is served under `/api/leave/` and uses the existing
`Employee` and `User` records. Employees can only create requests for
themselves; HR on-behalf submission is not included. New requests are always
`PENDING`, including leave types with `requires_approval=false`; approvals are
never automated. The leave type flag is retained as configuration metadata.

Leave days are calculated inclusively using Monday through Friday. Requests
starting before the current local date, ending before they start, or containing
no weekdays are rejected. Public holidays and part-day schedules are not
implemented. Requests spanning calendar years require a separately allocated
balance for each year they consume.

For balance-deducting leave types, HR must allocate a balance before a request
can be submitted. Pending requests do not reserve days; the balance is checked
again at approval. Approval deducts used days transactionally, rejection
doesn't deduct, and HR cancellation of an approved request restores the days
in the same transaction. The allocation cannot be lowered below the number of
days already used. Leave types that do not deduct from a balance skip these
checks.

### Submit a leave request

```http
POST /api/leave/requests/
Authorization: Bearer <access-token>
Content-Type: application/json

{
  "leave_type": "4e8245a5-06c1-43b4-9ed8-35ae1f21753c",
  "start_date": "2027-01-11",
  "end_date": "2027-01-15",
  "reason": "Personal leave"
}
```

The backend derives the employee from the authenticated account and calculates
`total_days`; `employee`, `status`, `total_days`, `reviewed_by`, and
`reviewed_at` are server-controlled. A successful response is `201 Created`
with a representation similar to:

```json
{
  "id": "6f55d0e7-5e4d-40c1-8c11-b389a6fd8886",
  "employee_id": 42,
  "employee_name": "Alex Employee",
  "leave_type": "4e8245a5-06c1-43b4-9ed8-35ae1f21753c",
  "leave_type_name": "Annual Leave",
  "start_date": "2027-01-11",
  "end_date": "2027-01-15",
  "total_days": 5,
  "reason": "Personal leave",
  "status": "PENDING",
  "reviewed_at": null,
  "reviewed_by": null
}
```

### Review a request

Managers may review requests only for their direct reports. HR managers may
review any employee's request, but no user can approve their own request.
Send an optional comment:

```http
POST /api/leave/requests/<request-id>/approve/
Authorization: Bearer <access-token>
Content-Type: application/json

{"comments": "Approved"}
```

Rejection uses the corresponding `/reject/` route. Each successful review
creates an immutable `LeaveApproval` record. HR cancellation of an approved
request uses `/cancel/`; cancellation is also written to the approval history,
and repeated cancellation cannot restore the balance a second time.
The action response is the updated leave-request representation with the new
status and reviewer fields populated.

### Configure leave types and allocations

HR managers create a leave type with `POST /api/leave/types/`, for example:

```json
{
  "name": "Annual Leave",
  "description": "Paid annual leave",
  "is_paid": true,
  "requires_approval": true,
  "deducts_from_balance": true,
  "is_active": true
}
```

HR allocates days through `POST /api/leave/balances/` with `employee_id`,
`leave_type_id`, `year`, and `allocated_days`. `PATCH /api/leave/balances/<balance-id>/`
changes only `allocated_days`. Employees see
their own balances; managers see their own and direct-report balances; HR sees
all balances. The API returns `available_days = allocated_days - used_days`.

Apply migrations when developing locally:

```bash
docker compose exec web python manage.py makemigrations leave_management
docker compose exec web python manage.py migrate
```

### Connecting Gmail

1. Authenticate as an HR manager.
2. Call `GET /api/integrations/gmail/connect/` with the JWT. The response
   contains an `authorization_url`.
3. Open that URL in a browser and approve Gmail read-only access.
4. Google returns to the configured callback. A successful response confirms
   the connected mailbox.
5. Check `GET /api/integrations/gmail/status/`, then either wait for the next
   scheduled poll or call `POST /api/integrations/gmail/sync/`.

The callback does not use a JWT from Google's redirect. It verifies the
time-limited signed OAuth state and confirms the initiating HR manager still
exists and is active.

## HR email processing

1. The synchronization task reads messages from the Gmail inbox and skips
   message IDs already saved in the database.
2. It stores the email in `RecruitmentEmail`, downloads supported attachments,
   and queues `process_recruitment_email`.
3. The worker extracts text from PDF, DOCX, and TXT files, then sends the email,
   extracted text, open positions, and active leave types to Gemini.
4. Recruitment messages can create a candidate and a `NEW` application only
   when the candidate email and an open position validate. AI does not move the
   application to a hiring decision status.
5. Leave requests are linked to an employee only when the message sender
   matches an employee email. The resulting request stays `PENDING`.
6. Resignation messages create an offboarding process with a checklist. The
   employee remains active until HR completes every task and completes the
   process.
7. Low-confidence, incomplete, unmatched, or invalid messages are marked
   `NEEDS_REVIEW`. The email API response includes `workflow_type` and
   `workflow_record_id` when a workflow record was created.

HR can manually resolve `NEEDS_REVIEW` and `FAILED` emails from the frontend
inbox by creating the appropriate application, leave request, or offboarding
process, or by marking the message as reviewed without a workflow. Applications
may remain unassigned and can be attached to an open position later.

AI output is informational. It may create a candidate and an application with
status `NEW`, or create a pending leave request or an offboarding checklist.
It cannot approve leave, complete offboarding, shortlist, reject, or hire. HR
staff remain responsible for decisions.

Current importer limits: only `.pdf`, `.docx`, and `.txt` attachments are saved,
with a 10 MiB per-file size limit. Other extensions and larger files are
skipped. PDF text extraction does not perform OCR, so scanned/image-only CVs
may produce no text. Synchronization scans inbox pages and is intended for a
small development mailbox, not an unrestricted high-volume production inbox.

## Data and security notes

- Gmail OAuth credentials are encrypted before being stored in
  `GmailConnection`; the encryption key is held in `.env`.
- Recruitment emails, extracted CV text, candidate details, and attachment
  files contain sensitive personal data. Local development uses Django's
  `MEDIA_ROOT` and the project bind mount; production should use private,
  access-controlled file storage, retention policies, and appropriate backups.
- Do not expose Redis or PostgreSQL ports publicly in production.
- The Compose configuration uses Django's development server, development
  defaults, and containers running with default users. It requires production
  hardening before deployment: production WSGI/ASGI serving, secure settings,
  managed secrets, restricted networking, non-root containers, logging and
  monitoring, and attachment validation/scanning.
- Gmail OAuth is configured for one stored connection. Multi-mailbox/account
  management, Gmail push notifications, OCR, task monitoring endpoints, and a
  connected frontend are not implemented.

## Persistence

PostgreSQL data is stored in the named `postgres_data` volume. Use
`docker compose down` to stop services without removing database data. Avoid
`docker compose down -v` unless you intend to delete the database volume.
