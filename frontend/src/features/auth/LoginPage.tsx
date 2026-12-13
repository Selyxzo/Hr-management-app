
import { useState } from 'react';
import type { SubmitEvent } from 'react';
import { useNavigate } from 'react-router';
import { useMutation } from '@tanstack/react-query';
import { ArrowRight, LockKeyhole } from 'lucide-react';

import { request, ApiError } from '../../lib/api/client';
import { useAuth } from './store';
import { Button } from '../../components/ui';
import type { User } from '../../lib/api/types';
import { useTranslation } from 'react-i18next';

export function LoginPage() {
    const { t } = useTranslation();
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [message, setMessage] = useState('');

    const setTokens = useAuth((state) => state.setTokens);
    const setUser = useAuth((state) => state.setUser);

    const navigate = useNavigate();

    const login = useMutation({
        mutationFn: async () => {
            console.log('STEP 1: Starting login');

            const tokens = await request<{
                access: string;
                refresh: string;
            }>('/api/accounts/token/', {
                method: 'POST',
                body: JSON.stringify({ email, password }),
            });

            console.log('STEP 2: Login successful');
            console.log('Access token received:', !!tokens.access);

            setTokens(tokens.access, tokens.refresh);

            console.log(
                'STEP 3: Token stored:',
                !!useAuth.getState().access
            );

            console.log('STEP 4: Requesting current user');

            return request<User>('/api/accounts/me/');
        },

        onSuccess: (user) => {
            setUser(user);
            navigate('/app');
        },

        onError: (error) => {
            useAuth.getState().clear();

            setMessage(
                error instanceof ApiError
                    ? error.problem.detail ||
                      error.problem.title ||
                      'Unable to sign in.'
                    : 'Check your connection and try again.'
            );
        },
    });

    function submit(event: SubmitEvent<HTMLFormElement>) {
        event.preventDefault();
        console.error('LOGIN BUTTON SUBMITTED');
        setMessage('');
        login.mutate();
    }

    return (
        <main className="login-page">
            <div className="login-aside">
                <div className="brand login-brand">
                    <span className="brand-mark">H</span>
                    <span>HR Workspace</span>
                </div>

                <div className="login-quote">
                    <div className="eyebrow">{t('peopleDesk')}</div>

                    <h1>{t('loginHeadline')}</h1>

                    <p>
                        {t('loginDescription')}
                    </p>
                </div>

                <div className="login-aside-foot">
                    <span>© 2026</span>
                </div>
            </div>

            <div className="login-main">
                <form className="login-card" onSubmit={submit}>
                    <span className="login-icon">
                        <LockKeyhole size={19} />
                    </span>

                    <div className="eyebrow">{t('welcomeBack')}</div>

                    <h2>{t('signInTitle')}</h2>

                    <p>{t('loginPrompt')}</p>

                    <label>
                        {t('emailAddress')}
                        <input
                            autoComplete="username"
                            type="email"
                            required
                            value={email}
                            onChange={(event) =>
                                setEmail(event.target.value)
                            }
                            placeholder="you@company.com"
                        />
                    </label>

                    <label>
                        {t('password')}
                        <input
                            autoComplete="current-password"
                            type="password"
                            required
                            value={password}
                            onChange={(event) =>
                                setPassword(event.target.value)
                            }
                            placeholder={t('enterPassword')}
                        />
                    </label>

                    {message && (
                        <div className="inline-error" role="alert">
                            {message}
                        </div>
                    )}

                    <Button
                        type="submit"
                        disabled={login.isPending}
                    >
                        {login.isPending ? (
                            t('signingIn')
                        ) : (
                            <>
                                {t('continue')}
                                <ArrowRight size={16} />
                            </>
                        )}
                    </Button>

                    <small className="login-note">
                        {t('loginManaged')}
                    </small>
                </form>
            </div>
        </main>
    );
}
