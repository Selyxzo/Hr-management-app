# HR Workspace

A full-stack human resources operations platform for managing employee records, recruitment, leave requests, offboarding, mail intake, and approval workflows.

The application uses Django REST Framework and PostgreSQL on the backend, React and TanStack Query on the frontend, Celery and Redis for background processing, and Django Channels for live updates.

---

## Features

### Employee management

- Create and edit employee records
- Maintain department, position, employment type, manager, hire date, and status
- Reactivate inactive employees
- Open employee details in a management drawer
- Attach and view employee CV files directly from the employee profile
- View current-year leave balances and skills extracted from the linked hired candidate
- Create leave requests or start offboarding directly from an employee profile
- Submit AI-assisted leave or offboarding text from the profile to the inbox for HR review
- Paginated employee directory
- Manage offboarding processes for employees

### Account profile

- View and update your own name and sign-in email
- Change your password after verifying the current password
- Keep account roles restricted to HR administration

### Recruitment

- Manage job positions, candidates, and applications
- Assign candidates to open positions
- Update application stages
- Approve a candidate as hired
- Create or reuse the employee record and job position during hire approval
- Edit and delete unprotected candidates, applications, and positions
- Paginated recruitment collections

### Leave management

- Submit leave requests
- Allocate 20 annual leave working days per calendar year to active employees
- Prorate annual leave for new hires based on their hire date
- Track allocated, used, and available annual leave days
- Expire unused annual leave at calendar year end without carryover
- Calculate weekday-based request duration
- Validate overlapping dates and available balances
- Approve or reject requests
- Deduct leave balances on approval
- Restore balances when approved leave is cancelled
- Archive finalized leave requests without changing their status, approval history, or balance
- Restore archived requests from the HR archived-requests filter
- Configure manual, hybrid, or automatic leave approval policies

### Offboarding

- Start an offboarding process for an active employee
- Generate a default checklist automatically
- Track notice date, last working day, and task progress
- Complete individual tasks
- Complete or cancel an offboarding process
- Synchronize employee status when offboarding is completed
- Paginated offboarding records

### Inbox and request intake

- Import Gmail messages
- Import Microsoft Outlook messages when Microsoft credentials are configured
- Paste text requests manually
- Match manual leave and offboarding text against active employee records using registered email or exact full name; ambiguous matches require review
- Extract leave details from manually submitted requests
- Upload PDF, DOCX, and TXT files manually
- Select a workflow hint or allow automatic classification
- Run AI extraction in the background
- Review low-confidence or ambiguous requests manually
- Require HR confirmation for AI-assisted requests submitted from employee profiles
- Filter inbox messages by processing status and classification, or search sender, subject, and message content
- Archive, restore, or permanently delete inbox records
- Select and perform bulk archive, restore, or delete operations
- Prevent permanently deleted emails from returning during Gmail synchronization

### Live updates

- WebSocket connection for live application changes
- Automatic React Query invalidation for affected sections
- Automatic reconnect with backoff
- Connection status indicator in the sidebar

---

## Real-world fit and limitations

This application is best suited to a **small HR team in a single organization** coordinating employee records, recruitment, leave, offboarding, and shared mail intake. It is a workflow-focused HR tool, not a complete HRIS: payroll, benefits administration, time tracking, and jurisdiction-specific employment rules are outside its current scope.

- **Recruitment:** Email or manual intake can create candidate and application records. HR still confirms a hire; that action creates or reuses the employee record and closes the position. Hiring does not provision a user account or onboarding checklist.
- **Leave:** Annual entitlement is 20 weekdays per calendar year, prorated for new hires. Duration counts weekdays, not local public holidays, and the policy does not adjust for part-time schedules or country-specific rules. The daily balance task requires Celery Beat to be running.
- **Offboarding:** The process and checklist track HR work, and completion updates the employee status. The app does not revoke login, email, or other system access.
- **Accounts and access:** Employee records may be linked to user accounts, but creating an employee does not create an account. Manager visibility is limited to direct reports. User provisioning and linking are separate administrative work.
- **Email modes:** Recruitment and offboarding offer Manual or Automatic processing. Automatic processing creates records only when confidence and validation checks pass; otherwise the item waits for HR review.
- **Integrations and AI:** Gmail synchronization is scheduled through Celery Beat; Outlook synchronization is initiated manually. Message and attachment text, including CV content, may be sent to Anthropic for extraction. Confirm your organization’s privacy, retention, and provider requirements before processing real applicant or employee data.
- **Deployment:** The supplied Docker Compose and settings are for local development, not production. Defaults include debug/development settings and credentials, and the Compose file exposes service ports. Before using real records, configure production secrets and secure settings, HTTPS, restricted network access, backups with restore testing, monitoring, and an appropriate access, retention, and compliance review.

---

## Technology stack

### Backend

- Python
- Django 6
- Django REST Framework
- Django Channels
- Daphne ASGI server
- Celery
- PostgreSQL
- Redis
- JWT authentication
- Anthropic AI processing
- Google Gmail API
- Microsoft Graph integration

### Frontend

- React
- TypeScript
- Vite
- React Router
- TanStack Query
- Zustand
- i18next
- Lucide icons

---

## Automated workflows

The following operations can complete without manual HR action according to the configured approval policies.

### Leave requests

- Calculate request duration
- Check active employee status
- Detect date overlaps
- Validate leave balances
- Send requests to manual, hybrid, or automatic approval
- Auto-approve valid requests in Automatic mode
- Auto-approve requests within the configured day limit in Hybrid mode
- Deduct leave balances after approval
- Restore balances after cancellation

### Recruitment

- Extract candidate information from emails and CV attachments
- Match applications to open positions
- Create candidate and application records when the configured email mode and validation checks allow it
- Assign AI summary and match score information
- Send low-confidence or ambiguous applications to HR review

### Offboarding

- Classify resignation emails
- Resolve an employee by email, name, or message content
- Create an offboarding process when the configured email mode and validation checks allow it
- Create the default offboarding checklist
- Send low-confidence or unresolved offboarding emails to review

### Email and file intake

- Synchronize Gmail every five minutes when Celery Beat is running
- Synchronize Outlook manually when credentials are configured
- Deduplicate imported messages
- Extract text from PDF, DOCX, and TXT attachments
- Queue AI processing through Celery
- Create workflow records for valid extracted requests

### Administration

- Paginate collections
- Refresh live data through WebSockets
- Archive and restore inbox records
- Enforce delete safeguards for linked records
- Skip permanently deleted Gmail messages on future synchronization

---

## Workflows requiring human intervention

### Leave

- Approve or reject pending requests
- Add decision comments
- Override or change policy mode
- Cancel approved leave

### Recruitment

- Review low-confidence applications
- Confirm candidate and position details
- Assign or change an application position
- Move an application through interview stages
- Reject candidates
- Confirm hire details and approve employee creation

### Offboarding

- Review uncertain resignation requests
- Confirm the employee and last working day
- Complete checklist tasks
- Complete or cancel the full process

### Employee records

- Edit personal and employment information
- Change department or position
- Reactivate or deactivate employees
- Start or complete offboarding through the Offboarding section

### Inbox and integrations

- Authorize Gmail or Microsoft 365
- Review needs-review or failed messages
- Retry processing
- Resolve manual text and file submissions
- Confirm irreversible deletion of unlinked records

---

## Potential future automations

- Create login accounts and onboarding checklists after approved hiring
- Automatically assign managers
- Deactivate access and linked accounts on offboarding completion
- Reactivate accounts only through an explicit cancellation or rehire workflow
- Pending leave review reminders
- Leave-start and leave-end reminders
- Balance-expiry notifications
- Interview scheduling and reminders
- Candidate follow-up sequences
- Automatic stale-application notifications
- Department-based offboarding task assignment
- Scheduled account-access removal
- Email duplicate detection across providers
- Configurable inbox retention and archive rules
- Additional providers such as IMAP and custom mail connectors

---

## Approval policies

Leave, recruitment, and offboarding policies are configured independently in Settings.

Hybrid approval applies only to leave. Existing recruitment or offboarding settings saved as `HYBRID` are migrated to `AUTOMATIC`, preserving their current behavior.

### Manual review

Leave requests remain pending for HR approval. Email-derived recruitment and offboarding items are routed for review before the workflow is created.

### Hybrid

- Leave: auto-approval is limited to the configured number of weekdays.

### Automatic

Valid leave requests can be auto-approved after policy checks. Recruitment and offboarding emails can create workflow records only when confidence, employee matching, and validation checks pass. Automatic mode does not hire a candidate or complete an offboarding process.

AI scoring is advisory; HR remains responsible for confirming hires, completing offboarding checklists, and other sensitive or irreversible decisions.

---

## Project structure

```text
hr_app/
├── accounts/                 User and authentication models
├── ai_processing/            Email and CV AI processing
├── common/                   Shared API, WebSocket, and middleware code
├── config/                   Django and ASGI configuration
├── employees/                Employee directory and status workflows
├── frontend/                 React application
├── integrations/             Gmail, Outlook, and synchronization code
├── leave_management/         Leave types, requests, balances, approvals
├── offboarding/              Offboarding processes and checklists
├── recruitment/              Positions, candidates, applications, inbox
├── compose.yaml              Docker Compose services
├── requirements.txt          Python dependencies
└── README.md
```

---

## Requirements

- Docker Desktop or Docker Engine
- Docker Compose
- Node.js for local frontend development
- Python 3.13 or newer for local backend development
- PostgreSQL and Redis when running without Docker
- An Anthropic API key for AI processing
- Optional Gmail OAuth credentials
- Optional Microsoft OAuth credentials

---

## Environment configuration

Copy the example environment file:

```bash
cp .env.example .env
```

### Core settings

```env
DB_NAME=ai_hr_management
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432

SECRET_KEY=replace-with-a-long-random-secret
DEBUG=True
```

### AI processing

```env
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=claude-haiku-5-5
```

### Gmail OAuth

```env
GMAIL_CLIENT_ID=your-gmail-client-id
GMAIL_CLIENT_SECRET=your-gmail-client-secret
GMAIL_REDIRECT_URI=http://localhost:8000/api/integrations/gmail/callback/
GMAIL_ENCRYPTION_KEY=generate-a-stable-fernet-key
```

Generate the Gmail encryption key once and keep it stable:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Microsoft Outlook OAuth

Outlook integration remains optional until Microsoft credentials are configured.

```env
MICROSOFT_CLIENT_ID=your-microsoft-client-id
MICROSOFT_CLIENT_SECRET=your-microsoft-client-secret
MICROSOFT_TENANT_ID=common
MICROSOFT_REDIRECT_URI=http://localhost:8000/api/integrations/outlook/callback/
FRONTEND_DASHBOARD_URL=http://localhost:5173/app/dashboard
```

The Microsoft app should be registered with Microsoft identity platform redirect URI matching `MICROSOFT_REDIRECT_URI`. Required delegated permissions are:

- `Mail.Read`
- `User.Read`
- `offline_access`

---

## Run with Docker

Start the database, Redis, backend, Celery worker, and Celery Beat:

```bash
docker compose up --build -d
```

Run database migrations explicitly if needed:

```bash
docker compose exec web python manage.py migrate
```

Create an administrator account:

```bash
docker compose exec web python manage.py createsuperuser
```

Backend services:

- API: `http://localhost:8000`
- Django admin: `http://localhost:8000/admin`
- API root: `http://localhost:8000/api/`

Start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

- `http://localhost:5173`

---

## Run locally without Docker

Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Apply migrations and start Django:

```bash
python manage.py migrate
python manage.py runserver
```

Start Celery from another terminal:

```bash
celery -A config worker -l info
```

Start Celery Beat from another terminal:

```bash
celery -A config beat -l info
```

Start the frontend from another terminal:

```bash
cd frontend
npm install
npm run dev
```

PostgreSQL and Redis must be running and configured through `.env`.

---

## Mail and manual intake

Open **Uploads** in the HR navigation.

### Gmail

1. Configure Gmail OAuth credentials.
2. Connect the Gmail account.
3. Synchronize the mailbox. The first sync imports Inbox messages from the last 30 days; later syncs look for newer messages, with a one-day overlap to avoid missing messages around the sync boundary.
4. Open or retry messages in the inbox.

Archived messages and Inbox messages older than the initial 30-day window are not imported.

### Outlook

1. Register an Azure or Microsoft 365 app.
2. Configure Microsoft OAuth environment values.
3. Connect Outlook from Uploads.
4. Synchronize the mailbox. The first sync imports Inbox messages from the last 30 days; later syncs look for newer messages, with a one-day overlap to avoid missing messages around the sync boundary.

Archived messages and Inbox messages older than the initial 30-day window are not imported. Outlook remains disabled until Microsoft credentials are configured.

### Manual intake

HR can submit:

- Pasted text
- PDF files
- DOCX files
- TXT files

Manual and provider imports enter the same AI extraction and inbox workflow.

---

## Tests

Run Django tests:

```bash
python manage.py test
```

Run a focused module:

```bash
python manage.py test leave_management.tests
python manage.py test recruitment.tests
python manage.py test ai_processing.tests
python manage.py test offboarding.tests
python manage.py test employees.tests
```

Build the frontend:

```bash
cd frontend
npm run build
```

---

## Data safety and deletion

The system uses reversible archive behavior for inbox messages before permanent deletion.

- Gmail and Outlook source messages are not deleted from the provider by inbox archive.
- Permanent inbox deletion requires the record to be archived.
- Permanently deleted provider imports are recorded by external message ID to prevent re-import.
- Hired applications cannot be deleted because employee records remain linked.
- Candidates linked to hired applications cannot be deleted.
- Candidates with only non-hired applications can be deleted; linked non-hired applications are removed.
- Active employees require status or offboarding workflow handling before deletion.
- Leave requests with review history cannot be deleted.
- HR can archive finalized leave requests; archived requests remain available to HR and are hidden from normal lists without changing balances or approval history.
- Pending leave requests stay in the review queue and cannot be archived.
- Positions with applications cannot be deleted.
- Leave types with requests or balances cannot be deleted.
- In-progress offboarding processes cannot be deleted.

---

## Live updates

The frontend connects to:

```text
ws://localhost:8000/ws/hr/
```

It automatically invalidates React Query data after relevant Django model changes.

The sidebar displays connection or reconnection status.
