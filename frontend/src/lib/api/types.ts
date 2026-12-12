export type Role = 'HR_MANAGER' | 'MANAGER' | 'EMPLOYEE';
export interface User { id: number; email: string; first_name: string; last_name: string; role: Role; }
export interface Link { href: string; method?: string; type?: string; }
export interface Linked { _links?: Record<string, Link>; }
export interface Collection<T> { items?: T[]; results?: T[]; count?: number; next?: string | null; previous?: string | null; _links?: Record<string, Link>; }
export interface Employee extends Linked { id: number; employee_number: string; first_name: string; last_name: string; email: string; department: string; position: string; employment_type: string; status: string; hire_date: string; }
export interface Application extends Linked { id: string; candidate_name: string; candidate_email: string; position: number | null; position_title: string | null; status: string; ai_summary?: string; ai_match_score?: number | null; applied_at: string; }
export interface CandidateNote extends Linked { id: number; content: string; author_email?: string | null; created_at: string; }
export interface Candidate extends Linked { id: string; first_name: string; last_name: string; email: string; phone?: string | null; source?: string; ai_summary?: string; created_at: string; notes?: CandidateNote[]; }
export interface Position extends Linked { id: number; title: string; department: string; status: string; created_at: string; }
export interface LeaveRequest extends Linked { id: string; employee_name: string; leave_type_name: string; start_date: string; end_date: string; total_days: number; reason?: string; status: string; }
export interface LeaveType extends Linked { id: string; name: string; is_paid: boolean; deducts_from_balance: boolean; }
export interface OffboardingTask extends Linked { id: string; title: string; status: string; }
export interface OffboardingProcess extends Linked { id: string; employee_name: string; notification_date: string; last_working_day: string; status: string; tasks?: OffboardingTask[]; }
export interface RecruitmentEmail extends Linked { id: string; sender: string; recipient?: string; subject: string; body?: string; received_at: string; classification: string; processing_status: string; ai_summary?: string | null; ai_confidence?: number | null; candidate?: string | null; application?: string | null; workflow_type?: string; workflow_record_id?: string; }
export interface ApiProblem { type?: string; title?: string; status?: number; detail?: string; instance?: string; errors?: { detail?: string; pointer?: string }[]; [key: string]: unknown; }
