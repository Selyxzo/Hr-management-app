import { createBrowserRouter, Navigate, Outlet, useLocation } from 'react-router';
import { useAuth } from '../features/auth/store';
import { LoginPage } from '../features/auth/LoginPage';
import { AppShell } from '../components/AppShell';
import { DashboardPage } from '../features/dashboard/DashboardPage';
import { EmployeesPage } from '../features/employees/EmployeesPage';
import { RecruitmentPage } from '../features/recruitment/RecruitmentPage';
import { LeavePage } from '../features/leave/LeavePage';
import { OffboardingPage } from '../features/offboarding/OffboardingPage';
import { InboxPage } from '../features/inbox/InboxPage';
import { SettingsPage } from '../features/settings/SettingsPage';
import { UploadsPage } from '../features/uploads/UploadsPage';
import { ProfilePage } from '../features/profile/ProfilePage';
function RequireAuth() { const access = useAuth((s) => s.access); const location = useLocation(); return access ? <Outlet /> : <Navigate to="/login" replace state={{ from: location.pathname }} />; }
function RequireHr() { const user = useAuth((s) => s.user); return user?.role === 'HR_MANAGER' ? <Outlet /> : <Navigate to="/app" replace />; }
export const router = createBrowserRouter([{ path: '/login', element: <LoginPage /> }, { path: '/app', element: <RequireAuth />, children: [{ element: <AppShell />, children: [{ index: true, element: <Navigate to="dashboard" replace /> }, { path: 'dashboard', element: <DashboardPage /> }, { path: 'leave', element: <LeavePage /> }, { path: 'profile', element: <ProfilePage /> }, { element: <RequireHr />, children: [{ path: 'employees', element: <EmployeesPage /> }, { path: 'recruitment', element: <RecruitmentPage /> }, { path: 'offboarding', element: <OffboardingPage /> }, { path: 'inbox', element: <InboxPage /> }, { path: 'uploads', element: <UploadsPage /> }, { path: 'settings', element: <SettingsPage /> }] }] }] }, { path: '*', element: <Navigate to="/app" replace /> }]);
