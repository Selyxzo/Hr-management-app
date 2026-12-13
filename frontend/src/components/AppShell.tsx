import { NavLink, Outlet, useLocation, useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import {
  LayoutDashboard,
  Users,
  BriefcaseBusiness,
  CalendarDays,
  LogOut,
  Settings,
  Inbox,
  PanelLeftClose,
  UserRoundCheck,
  Search,
  Bell,
  ChevronDown,
  UploadCloud,
} from 'lucide-react';

import { useAuth } from '../features/auth/store';
import i18n from '../i18n';
import { useLiveUpdates } from '../lib/useLiveUpdates';
import { PersonProfileProvider } from './PersonProfile';
import { RecruitmentMessageProvider } from './RelatedMessages';

const links = [
  { to: '/app/dashboard', key: 'dashboard', Icon: LayoutDashboard },
  { to: '/app/employees', key: 'employees', Icon: Users, hr: true },
  { to: '/app/recruitment', key: 'recruitment', Icon: BriefcaseBusiness, hr: true },
  { to: '/app/leave', key: 'leave', Icon: CalendarDays },
  { to: '/app/offboarding', key: 'offboarding', Icon: UserRoundCheck, hr: true },
  { to: '/app/inbox', key: 'inbox', Icon: Inbox, hr: true },
  { to: '/app/uploads', key: 'uploads', Icon: UploadCloud, hr: true },
  { to: '/app/settings', key: 'settings', Icon: Settings, hr: true },
];

export function AppShell() {
  const { t } = useTranslation();
  const user = useAuth((state) => state.user);
  const clear = useAuth((state) => state.clear);
  const navigate = useNavigate();
  const location = useLocation();
  const live = useLiveUpdates();
  const initials =
    `${user?.first_name?.[0] || 'H'}${user?.last_name?.[0] || 'R'}`;

  return (
    <RecruitmentMessageProvider>
    <PersonProfileProvider>
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">H</span>
          <span>HR Workspace</span>
          <button className="collapse" aria-label={t('collapseNavigation')}>
            <PanelLeftClose size={17} />
          </button>
        </div>
        <div className="org-label">{t('peopleOperations').toUpperCase()}</div>
        <nav>
          {links
            .filter((link) => !link.hr || user?.role === 'HR_MANAGER')
            .map(({ to, key, Icon }) => (
              <NavLink
                key={key}
                to={to}
                className={({ isActive }) =>
                  `nav-link ${isActive ? 'selected' : ''}`
                }
              >
                <Icon size={18} />
                <span>{t(key)}</span>
              </NavLink>
            ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-help">
            <div className={live.connected ? 'help-dot' : 'help-dot disconnected'} />
            <div>
              <b>{live.connected ? t('allSystemsNormal') : t('reconnectingLiveData')}</b>
              <small>{live.connected ? t('liveUpdatesActive') : t('liveConnectionPaused')}</small>
            </div>
          </div>
          <button
            className="user-mini"
            onClick={() => {
              clear();
              navigate('/login');
            }}
          >
            <span className="avatar">{initials}</span>
            <span className="user-copy">
              <b>{user?.first_name} {user?.last_name}</b>
              <small>{user?.role?.replaceAll('_', ' ')}</small>
            </span>
            <LogOut size={16} />
          </button>
        </div>
      </aside>
      <main className="workspace">
        <div className="topbar">
          <div className="crumb">
            <span>{t('workspace')}</span>
            <span>/</span>
            <b>
              {t(
                location.pathname === '/app/profile'
                  ? 'myProfile'
                  : links.find((link) =>
                      location.pathname === link.to ||
                      location.pathname.startsWith(`${link.to}/`)
                    )?.key || 'dashboard'
              )}
            </b>
          </div>
          <div className="top-actions">
            <label className="top-search">
              <Search size={16} />
              <input placeholder={`${t('search')}…`} aria-label={t('search')} />
              <kbd>⌘ K</kbd>
            </label>
            <button className="icon-button" aria-label={t('notifications')}>
              <Bell size={18} />
              <i />
            </button>
            <button
              className="language"
              onClick={() => {
                const lng = i18n.language === 'en' ? 'ro' : 'en';
                void i18n.changeLanguage(lng);
                localStorage.setItem('heima-language', lng);
                document.documentElement.lang = lng;
              }}
            >
              {i18n.language.toUpperCase()} <ChevronDown size={14} />
            </button>
            <button
              type="button"
              className="avatar top-avatar"
              aria-label={t('openProfile')}
              title={t('myProfile')}
              onClick={() => navigate('/app/profile')}
            >
              {initials}
            </button>
          </div>
        </div>
        <div className="content"><Outlet /></div>
        <footer>HR Workspace</footer>
      </main>
    </div>
    </PersonProfileProvider>
    </RecruitmentMessageProvider>
  );
}
