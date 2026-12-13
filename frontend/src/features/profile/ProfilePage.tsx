import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, UserRound } from 'lucide-react';

import { Button, Loading, PageHeader, Panel, Problem } from '../../components/ui';
import { request } from '../../lib/api/client';
import type { User } from '../../lib/api/types';
import { useAuth } from '../auth/store';
import { useTranslation } from 'react-i18next';

const roleLabelKeys: Record<User['role'], string> = {
  HR_MANAGER: 'hrManagerRole',
  MANAGER: 'managerRole',
  EMPLOYEE: 'employeeRole',
};

interface ProfileUpdate {
  email: string;
  first_name: string;
  last_name: string;
  current_password?: string;
}

interface PasswordUpdate {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

export function ProfilePage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const setAuthUser = useAuth((state) => state.setUser);
  const [email, setEmail] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [emailPassword, setEmailPassword] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const profileQuery = useQuery({
    queryKey: ['my-profile'],
    queryFn: () => request<User>('/api/accounts/me/'),
  });

  useEffect(() => {
    if (!profileQuery.data) return;
    setEmail(profileQuery.data.email);
    setFirstName(profileQuery.data.first_name);
    setLastName(profileQuery.data.last_name);
    setAuthUser(profileQuery.data);
  }, [profileQuery.data, setAuthUser]);

  const profileMutation = useMutation({
    mutationFn: (body: ProfileUpdate) =>
      request<User>('/api/accounts/me/', {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    onSuccess: (user) => {
      setAuthUser(user);
      queryClient.setQueryData(['my-profile'], user);
      setEmailPassword('');
    },
  });

  const passwordMutation = useMutation({
    mutationFn: (body: PasswordUpdate) =>
      request<{ detail: string }>('/api/accounts/me/password/', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
    },
  });

  const profile = profileQuery.data;
  const emailChanged = Boolean(profile && email.trim() !== profile.email);

  function saveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body: ProfileUpdate = {
      email: email.trim(),
      first_name: firstName.trim(),
      last_name: lastName.trim(),
    };
    if (emailChanged) body.current_password = emailPassword;
    profileMutation.mutate(body);
  }

  function changePassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    passwordMutation.mutate({
      current_password: currentPassword,
      new_password: newPassword,
      confirm_password: confirmPassword,
    });
  }

  return (
    <>
      <PageHeader
        eyebrow={t('account')}
        title={t('myProfile')}
        description={t('profileDescription')}
      />

      {profileQuery.isLoading ? (
        <Loading />
      ) : profileQuery.isError ? (
        <Problem error={profileQuery.error} onRetry={() => profileQuery.refetch()} />
      ) : profile ? (
        <div className="profile-layout">
          <Panel className="profile-card">
            <div className="profile-section-heading">
              <span className="integration-icon"><UserRound size={20} /></span>
              <div>
                <h2>{t('personalDetails')}</h2>
                <p>{t('personalDetailsDescription')}</p>
              </div>
            </div>

            <form className="profile-form" onSubmit={saveProfile}>
              <div className="profile-form-grid">
                <label>
                  {t('firstName')}
                  <input
                    autoComplete="given-name"
                    maxLength={150}
                    required
                    value={firstName}
                    onChange={(event) => setFirstName(event.target.value)}
                  />
                </label>
                <label>
                  {t('lastName')}
                  <input
                    autoComplete="family-name"
                    maxLength={150}
                    required
                    value={lastName}
                    onChange={(event) => setLastName(event.target.value)}
                  />
                </label>
                <label className="profile-full-field">
                  {t('emailAddress')}
                  <input
                    autoComplete="email"
                    maxLength={254}
                    required
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </label>
              </div>

              <p className="profile-note">{t('emailChangeNotice')}</p>

              {emailChanged && (
                <label>
                  {t('currentPassword')}
                  <input
                    autoComplete="current-password"
                    required
                    type="password"
                    value={emailPassword}
                    onChange={(event) => setEmailPassword(event.target.value)}
                  />
                </label>
              )}

              <div className="profile-role">
                <span>{t('accountRole')}</span>
                <strong>{t(roleLabelKeys[profile.role])}</strong>
                <small>{t('accountRoleManagedByHr')}</small>
              </div>

              {profileMutation.isError && <Problem error={profileMutation.error} />}
              {profileMutation.isSuccess && (
                <p className="success-message">{t('profileSaved')}</p>
              )}

              <div className="profile-actions">
                <Button type="submit" disabled={profileMutation.isPending}>
                  {profileMutation.isPending ? t('savingProfile') : t('saveProfile')}
                </Button>
              </div>
            </form>
          </Panel>

          <Panel className="profile-card">
            <div className="profile-section-heading">
              <span className="integration-icon"><KeyRound size={20} /></span>
              <div>
                <h2>{t('accountSecurity')}</h2>
                <p>{t('passwordChangeDescription')}</p>
              </div>
            </div>

            <form className="profile-form" onSubmit={changePassword}>
              <div className="profile-form-grid">
                <label className="profile-full-field">
                  {t('currentPassword')}
                  <input
                    autoComplete="current-password"
                    required
                    type="password"
                    value={currentPassword}
                    onChange={(event) => setCurrentPassword(event.target.value)}
                  />
                </label>
                <label>
                  {t('newPassword')}
                  <input
                    autoComplete="new-password"
                    required
                    type="password"
                    value={newPassword}
                    onChange={(event) => setNewPassword(event.target.value)}
                  />
                </label>
                <label>
                  {t('confirmNewPassword')}
                  <input
                    autoComplete="new-password"
                    required
                    type="password"
                    value={confirmPassword}
                    onChange={(event) => setConfirmPassword(event.target.value)}
                  />
                </label>
              </div>

              {passwordMutation.isError && <Problem error={passwordMutation.error} />}
              {passwordMutation.isSuccess && (
                <p className="success-message">{t('passwordChanged')}</p>
              )}

              <div className="profile-actions">
                <Button type="submit" disabled={passwordMutation.isPending}>
                  {passwordMutation.isPending
                    ? t('changingPassword')
                    : t('changePassword')}
                </Button>
              </div>
            </form>
          </Panel>
        </div>
      ) : null}
    </>
  );
}
