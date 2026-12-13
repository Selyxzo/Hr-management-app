
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import {
  SlidersHorizontal,
} from 'lucide-react';

import { request } from '../../lib/api/client';
import {
  PageHeader,
  Panel,
  Problem,
} from '../../components/ui';
import { useAuth } from '../auth/store';
import { useTranslation } from 'react-i18next';

interface LeaveApprovalSettings {
  mode: 'MANUAL' | 'AUTOMATIC' | 'HYBRID';
  hybrid_max_days: number;
  recruitment_mode: 'MANUAL' | 'AUTOMATIC';
  recruitment_auto_min_confidence: number;
  offboarding_mode: 'MANUAL' | 'AUTOMATIC';
  offboarding_auto_min_confidence: number;
  updated_at: string;
  updated_by: number | null;
}

export function SettingsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const user = useAuth((state) => state.user);
  const isHr = user?.role === 'HR_MANAGER';
  const [approvalMode, setApprovalMode] = useState<LeaveApprovalSettings['mode']>('MANUAL');
  const [hybridMaxDays, setHybridMaxDays] = useState(5);
  const [recruitmentMode, setRecruitmentMode] = useState<LeaveApprovalSettings['recruitment_mode']>('MANUAL');
  const [recruitmentConfidence, setRecruitmentConfidence] = useState(0.85);
  const [offboardingMode, setOffboardingMode] = useState<LeaveApprovalSettings['offboarding_mode']>('MANUAL');
  const [offboardingConfidence, setOffboardingConfidence] = useState(0.85);

  const approvalSettings = useQuery({
    queryKey: ['leave-approval-settings'],
    queryFn: () =>
      request<LeaveApprovalSettings>('/api/leave/settings/approval/'),
  });

  useEffect(() => {
    if (approvalSettings.data) {
      setApprovalMode(approvalSettings.data.mode);
      setHybridMaxDays(approvalSettings.data.hybrid_max_days);
      setRecruitmentMode(approvalSettings.data.recruitment_mode);
      setRecruitmentConfidence(approvalSettings.data.recruitment_auto_min_confidence);
      setOffboardingMode(approvalSettings.data.offboarding_mode);
      setOffboardingConfidence(approvalSettings.data.offboarding_auto_min_confidence);
    }
  }, [approvalSettings.data]);

  const saveApprovalSettings = useMutation({
    mutationFn: (body: Partial<LeaveApprovalSettings>) =>
      request<LeaveApprovalSettings>('/api/leave/settings/approval/', {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    onSuccess: (data) => {
      setApprovalMode(data.mode);
      setHybridMaxDays(data.hybrid_max_days);
      setRecruitmentMode(data.recruitment_mode);
      setRecruitmentConfidence(data.recruitment_auto_min_confidence);
      setOffboardingMode(data.offboarding_mode);
      setOffboardingConfidence(data.offboarding_auto_min_confidence);
      qc.invalidateQueries({ queryKey: ['leave-approval-settings'] });
      qc.invalidateQueries({ queryKey: ['leave'] });
    },
  });


  return (
    <>
      <PageHeader
        eyebrow={t('workspacePreferences')}
        title={t('settings')}
        description={t('settingsDescription')}
      />

      {isHr && (
        <Panel className="settings-card approval-settings-card">
          <div className="integration-icon">
            <SlidersHorizontal size={21} />
          </div>

          <div className="integration-copy">
            <span className="eyebrow">{t('leavePolicy')}</span>
            <h2>{t('approvalMode')}</h2>
            <p>{t('approvalModeDescription')}</p>

            {approvalSettings.isLoading ? (
              <div className="muted">{t('loadingApprovalPolicy')}</div>
            ) : (
              <div className="approval-policy-controls">
                <label>
                  {t('approvalBehavior')}
                  <select
                    value={approvalMode}
                    onChange={(event) => {
                      const nextMode = event.target.value as LeaveApprovalSettings['mode'];
                      if (
                        nextMode === 'AUTOMATIC' &&
                        !confirm(t('automaticApprovalConfirm'))
                      ) {
                        return;
                      }
                      setApprovalMode(nextMode);
                      saveApprovalSettings.mutate({
                        mode: nextMode,
                        hybrid_max_days: hybridMaxDays,
                      });
                    }}
                    disabled={saveApprovalSettings.isPending}
                  >
                    <option value="MANUAL">{t('manualReview')}</option>
                    <option value="HYBRID">{t('hybridApproval')}</option>
                    <option value="AUTOMATIC">{t('automaticApproval')}</option>
                  </select>
                </label>

                <p className="muted">
                  {approvalMode === 'MANUAL'
                    ? t('leaveManualModeHelp')
                    : approvalMode === 'HYBRID'
                      ? t('leaveHybridModeHelp', { days: hybridMaxDays })
                      : t('leaveAutomaticModeHelp')}
                </p>

                {approvalMode === 'HYBRID' && (
                  <label>
                    {t('autoApproveUpTo')}
                    <div className="approval-days-input">
                      <input
                        type="number"
                        min={1}
                        max={365}
                        value={hybridMaxDays}
                        onChange={(event) =>
                          setHybridMaxDays(Number(event.target.value))
                        }
                        onBlur={() =>
                          saveApprovalSettings.mutate({
                            mode: approvalMode,
                            hybrid_max_days: hybridMaxDays,
                          })
                        }
                        disabled={saveApprovalSettings.isPending}
                      />
                      <span>{t('days')}</span>
                    </div>
                  </label>
                )}
              </div>
            )}
          </div>

          {approvalSettings.isError && (
            <Problem error={approvalSettings.error} onRetry={() => approvalSettings.refetch()} />
          )}
          {saveApprovalSettings.isError && <Problem error={saveApprovalSettings.error} />}
          {saveApprovalSettings.isSuccess && (
            <div className="success-message">
              {t('approvalPolicySaved')}
            </div>
          )}
        </Panel>
      )}

      {isHr && (
        <Panel className="settings-card approval-settings-card">
          <div className="integration-icon">
            <SlidersHorizontal size={21} />
          </div>
          <div className="integration-copy">
            <span className="eyebrow">{t('recruitmentPolicy')}</span>
            <h2>{t('applicationProcessingMode')}</h2>
            <p>{t('recruitmentModeDescription')}</p>
            {approvalSettings.isLoading ? (
              <div className="muted">{t('loadingApprovalPolicy')}</div>
            ) : (
              <div className="approval-policy-controls">
                <label>
                  {t('processingBehavior')}
                  <select
                    value={recruitmentMode}
                    onChange={(event) => {
                      const nextMode = event.target.value as LeaveApprovalSettings['recruitment_mode'];
                      if (
                        nextMode === 'AUTOMATIC' &&
                        !confirm('Enable automatic application processing from incoming emails?')
                      ) {
                        return;
                      }
                      setRecruitmentMode(nextMode);
                      saveApprovalSettings.mutate({
                        recruitment_mode: nextMode,
                        recruitment_auto_min_confidence: recruitmentConfidence,
                      });
                    }}
                    disabled={saveApprovalSettings.isPending}
                  >
                    <option value="MANUAL">{t('manualReview')}</option>
                    <option value="AUTOMATIC">{t('automaticProcessing')}</option>
                  </select>
                </label>
                {recruitmentMode !== 'MANUAL' && (
                  <label>
                    {t('minimumConfidence')}
                    <div className="approval-days-input">
                      <input
                        type="number"
                        min={50}
                        max={100}
                        value={Math.round(recruitmentConfidence * 100)}
                        onChange={(event) =>
                          setRecruitmentConfidence(Number(event.target.value) / 100)
                        }
                        onBlur={() =>
                          saveApprovalSettings.mutate({
                            recruitment_mode: recruitmentMode,
                            recruitment_auto_min_confidence: recruitmentConfidence,
                          })
                        }
                        disabled={saveApprovalSettings.isPending}
                      />
                      <span>%</span>
                    </div>
                  </label>
                )}
              </div>
            )}
          </div>
          {saveApprovalSettings.isError && <Problem error={saveApprovalSettings.error} />}
        </Panel>
      )}

      {isHr && (
        <Panel className="settings-card approval-settings-card">
          <div className="integration-icon">
            <SlidersHorizontal size={21} />
          </div>
          <div className="integration-copy">
            <span className="eyebrow">{t('offboardingPolicy')}</span>
            <h2>{t('offboardingProcessingMode')}</h2>
            <p>{t('offboardingModeDescription')}</p>
            {approvalSettings.isLoading ? (
              <div className="muted">{t('loadingApprovalPolicy')}</div>
            ) : (
              <div className="approval-policy-controls">
                <label>
                  {t('processingBehavior')}
                  <select
                    value={offboardingMode}
                    onChange={(event) => {
                      const nextMode = event.target.value as LeaveApprovalSettings['offboarding_mode'];
                      if (
                        nextMode === 'AUTOMATIC' &&
                        !confirm('Enable automatic offboarding process creation from incoming emails?')
                      ) {
                        return;
                      }
                      setOffboardingMode(nextMode);
                      saveApprovalSettings.mutate({
                        offboarding_mode: nextMode,
                        offboarding_auto_min_confidence: offboardingConfidence,
                      });
                    }}
                    disabled={saveApprovalSettings.isPending}
                  >
                    <option value="MANUAL">{t('manualReview')}</option>
                    <option value="AUTOMATIC">{t('automaticProcessing')}</option>
                  </select>
                </label>
                {offboardingMode !== 'MANUAL' && (
                  <label>
                    {t('minimumConfidence')}
                    <div className="approval-days-input">
                      <input
                        type="number"
                        min={50}
                        max={100}
                        value={Math.round(offboardingConfidence * 100)}
                        onChange={(event) =>
                          setOffboardingConfidence(Number(event.target.value) / 100)
                        }
                        onBlur={() =>
                          saveApprovalSettings.mutate({
                            offboarding_mode: offboardingMode,
                            offboarding_auto_min_confidence: offboardingConfidence,
                          })
                        }
                        disabled={saveApprovalSettings.isPending}
                      />
                      <span>%</span>
                    </div>
                  </label>
                )}
              </div>
            )}
          </div>
          {saveApprovalSettings.isError && <Problem error={saveApprovalSettings.error} />}
        </Panel>
      )}

    </>
  );
}
