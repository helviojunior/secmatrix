from django.urls import path, re_path
from django.views.generic import RedirectView

from secmatrix.views.auth import (
    EmailStepView, MfaStepView, PasswordStepView, TokenRefreshView,
    ChangePasswordView, TokenFromPATView,
)
from secmatrix.views.profile import (
    ProfileUpdateView,
    PersonalAccessTokenListCreateView, PersonalAccessTokenRevokeView,
)
from secmatrix.views.company import (
    CompanyListCreateView, CompanyDetailView, MyCompanyListView,
    CompanyWhiteLabelView, CompanyWhiteLabelLogoView,
)
from secmatrix.views.me import MeView
from secmatrix.views.setup import SetupView, SetupPasswordCheckView, SetupIngestView
from secmatrix.views.password_policy import (
    SystemPasswordPolicyView, CompanyPasswordPolicyView,
)
from secmatrix.views.user import (
    UserListCreateView, UserDetailView, UserToggleActiveView,
    UserResetPasswordView,
    AdminUserTokenListCreateView, AdminUserTokenDetailView,
    AdminUserSetPasswordView, AdminUserMfaView, AdminUserMfaRegenerateView,
)
from secmatrix.views.pentest import (
    PentestListCreateView, PentestDetailView,
    PentestCloseReopenView, PentestMergeView,
    PentestHistoryListView,
    PentestMemberListCreateView, PentestMemberDetailView,
    PentestMitreNavView,
    PentestMitreHeatmapView,
    PentestOwaspNavView,
    PentestOwaspHeatmapView,
    PentestUnlinkedActivitiesView,
    PentestMethodologyTemplateView,
)
from secmatrix.views.pentest_type import (
    PentestTypeListCreateView, PentestTypeDetailView,
    FrameworkListView, OwaspItemDetailView, OwaspTestGuideListView,
)
from secmatrix.views.activity import (
    ActivityListCreateView, ActivityDetailView,
    ActivityCloneView, ActivityReorderView,
    ActivityEvidenceListCreateView, ActivityEvidenceDetailView,
    ActivityEvidenceReorderView, ActivityEvidenceDocumentView,
    ActivityShareListCreateView, ActivityShareDeleteView,
    EvidenceDownloadTokenView, EvidenceDownloadView,
)
from secmatrix.views.report import (
    ReportListCreateView, ReportDetailView,
    ReportDownloadView, ReportRegenerateView,
)
from secmatrix.views.retest import (
    RetestListCreateView, RetestDetailView,
    RetestActivityUpdateView,
    RetestEvidenceListCreateView, RetestEvidenceDetailView,
)
from secmatrix.views.detection import (
    DetectionToolListView,
    TacticalPositionListCreateView,
    DetectionLogListCreateView, DetectionLogDetailView,
    DetectionRefuteView, RefutedDetectionView, RefutedEvidenceDownloadView,
    ResponseLogListCreateView, ResponseLogDetailView,
    DetectionEvidenceListCreateView, DetectionEvidenceDetailView,
    DetectionMetricsView,
)
from secmatrix.views.scope import (
    ScopeListCreateView, ScopeDetailView,
    ScheduleListCreateView, ScheduleDetailView,
)
from secmatrix.views.requirement import (
    RequirementListCreateView, RequirementDetailView,
    RequirementFulfillView,
)
from secmatrix.views.chatgpt import ChatGPTSettingsView, PentestGenerateAITextsView
from secmatrix.views.ui_settings import UiSettingsView, BrandingUploadView
from secmatrix.views.report_theme import (
    ReportThemeListCreateView, ReportThemeDetailView, ReportThemePreviewView,
)
from secmatrix.views.backup import (
    BackupSectionsView, BackupExportView,
    BackupImportPlanView, BackupImportApplyView, BackupImportStatusView,
    BackupArchiveListView, BackupArchiveDownloadView, BackupArchiveDeleteView,
    BackupArchiveDownloadTokenView, BackupDownloadView,
    PentestExportView,
)
from secmatrix.views.pptx_template import (
    PptxTemplateListCreateView, PptxTemplateDetailView, PptxTemplateDownloadView,
    PptxTemplateReparseView, PptxTemplateActiveView, PptxTemplateUploadFileView,
    PptxTemplateReactivateView,
    PptxLayoutListView, PptxLayoutDetailView, PptxLayoutMappingsView,
    PptxComponentTypesView,
    PptxComponentMappingView, PptxComponentMappingDeleteView,
    PptxComponentMappingPlaceholdersView,
)
from secmatrix.views.oidc import (
    oidc_login, oidc_callback, AuthConfigView,
)
from secmatrix.views.swagger import (
    ProtectedSchemaView, ProtectedSwaggerView, ProtectedRedocView,
)
from secmatrix.views.dashboard import PentestDashboardView
from secmatrix.views.mcp import (
    MCPView, MCPTokenView,
    OAuthProtectedResourceView, OAuthAuthorizationServerView,
)
from secmatrix.views.mitre import (
    MitreTacticListView, MitreTacticDetailView,
    MitreTechniqueListView, MitreTechniqueDetailView,
    MitreMitigationListView, MitreMitigationDetailView,
    MitreGroupListView, MitreGroupDetailView,
    MitreSoftwareListView, MitreSoftwareDetailView,
    MitreSearchView, MitreStatsView,
)


app_name = 'secmatrix'

# Direct-backend favicon (dev/runserver, API docs). In production nginx serves
# /favicon.ico from the SPA before a request reaches the backend, so this is a
# fallback. Points at the SecMatrix favicon shipped in the backend static
# (collected to STATIC_ROOT); not a permanent redirect, to avoid browsers
# caching a stale target.
favicon_view = RedirectView.as_view(url='/static/favicon.ico', permanent=False)

urlpatterns = [

    # General
    re_path(r'^favicon\.ico', favicon_view),
    re_path(r'^favicon\.png', favicon_view),

    # Auth - 3-step login flow
    path('api/auth/email/', EmailStepView.as_view(), name='auth-email'),
    path('api/auth/mfa/', MfaStepView.as_view(), name='auth-mfa'),
    path('api/auth/password/', PasswordStepView.as_view(), name='auth-password'),
    path('api/auth/refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('api/auth/me/', MeView.as_view(), name='auth-me'),
    path('api/auth/change-password/', ChangePasswordView.as_view(), name='auth-change-password'),
    path('api/auth/token/', TokenFromPATView.as_view(), name='auth-token-pat'),
    path('api/auth/config/', AuthConfigView.as_view(), name='auth-config'),

    # First-boot super-admin setup (inert once the admin password is set).
    path('api/setup/', SetupView.as_view(), name='setup'),
    path('api/setup/password-check/', SetupPasswordCheckView.as_view(), name='setup-password-check'),
    path('api/setup/ingest/', SetupIngestView.as_view(), name='setup-ingest'),

    # OIDC (Office365 / Azure AD)
    path('oidc/login', oidc_login, name='oidc_login'),
    path('oidc/callback', oidc_callback, name='oidc_callback'),

    # Profile & Personal Access Tokens
    path('api/profile/', ProfileUpdateView.as_view(), name='profile-update'),
    path('api/profile/tokens/', PersonalAccessTokenListCreateView.as_view(), name='pat-list'),
    path('api/profile/tokens/<uuid:pat_pk>/revoke/', PersonalAccessTokenRevokeView.as_view(), name='pat-revoke'),

    # Company CRUD
    path('api/companies/', CompanyListCreateView.as_view(), name='company-list'),
    path('api/my/companies/', MyCompanyListView.as_view(), name='my-company-list'),
    path('api/companies/<uuid:pk>/', CompanyDetailView.as_view(), name='company-detail'),
    path('api/companies/<uuid:pk>/white-label/', CompanyWhiteLabelView.as_view(), name='company-white-label'),
    path('api/companies/<uuid:pk>/white-label/logo/', CompanyWhiteLabelLogoView.as_view(), name='company-white-label-logo'),

    # Users
    path('api/users/', UserListCreateView.as_view(), name='user-list'),
    path('api/users/<uuid:pk>/', UserDetailView.as_view(), name='user-detail'),
    path('api/users/<uuid:pk>/toggle-active/', UserToggleActiveView.as_view(), name='user-toggle-active'),
    path('api/users/<uuid:pk>/reset-password/', UserResetPasswordView.as_view(), name='user-reset-password'),
    path('api/users/<uuid:pk>/set-password/', AdminUserSetPasswordView.as_view(), name='user-set-password'),
    path('api/users/<uuid:pk>/mfa/', AdminUserMfaView.as_view(), name='user-mfa'),
    path('api/users/<uuid:pk>/mfa/regenerate/', AdminUserMfaRegenerateView.as_view(), name='user-mfa-regenerate'),
    path('api/users/<uuid:pk>/tokens/', AdminUserTokenListCreateView.as_view(), name='user-token-list'),
    path('api/users/<uuid:pk>/tokens/<uuid:pat_pk>/', AdminUserTokenDetailView.as_view(), name='user-token-detail'),

    # Appearance / Branding
    path('api/ui-settings/', UiSettingsView.as_view(), name='ui-settings'),
    path('api/branding/<str:kind>/', BrandingUploadView.as_view(), name='branding'),

    # Report themes (PDF appearance)
    path('api/report-themes/', ReportThemeListCreateView.as_view(), name='report-theme-list'),
    path('api/report-themes/preview/', ReportThemePreviewView.as_view(), name='report-theme-preview'),

    # Backup / Restore (admin)
    path('api/backup/sections/', BackupSectionsView.as_view(), name='backup-sections'),
    path('api/backup/export/', BackupExportView.as_view(), name='backup-export'),
    path('api/backup/archives/', BackupArchiveListView.as_view(), name='backup-archive-list'),
    path('api/backup/archives/<uuid:pk>/download/', BackupArchiveDownloadView.as_view(), name='backup-archive-download'),
    path('api/backup/archives/<uuid:pk>/download-token/', BackupArchiveDownloadTokenView.as_view(), name='backup-archive-download-token'),
    path('api/backup/download/', BackupDownloadView.as_view(), name='backup-download'),
    path('api/backup/archives/<uuid:pk>/', BackupArchiveDeleteView.as_view(), name='backup-archive-delete'),
    path('api/backup/import/plan/', BackupImportPlanView.as_view(), name='backup-import-plan'),
    path('api/backup/import/apply/', BackupImportApplyView.as_view(), name='backup-import-apply'),
    path('api/backup/import/status/', BackupImportStatusView.as_view(), name='backup-import-status'),
    path('api/report-themes/<uuid:pk>/', ReportThemeDetailView.as_view(), name='report-theme-detail'),

    # Password Policy
    path('api/password-policy/', SystemPasswordPolicyView.as_view(), name='password-policy'),
    path('api/companies/<uuid:pk>/password-policy/', CompanyPasswordPolicyView.as_view(), name='company-password-policy'),

    # Pentest Types & Frameworks
    path('api/pentest-types/', PentestTypeListCreateView.as_view(), name='pentest-type-list'),
    path('api/pentest-types/<uuid:pk>/', PentestTypeDetailView.as_view(), name='pentest-type-detail'),
    path('api/frameworks/', FrameworkListView.as_view(), name='framework-list'),
    path('api/owasp-items/<uuid:pk>/', OwaspItemDetailView.as_view(), name='owasp-item-detail'),
    path('api/owasp-items/<uuid:pk>/test-guides/', OwaspTestGuideListView.as_view(), name='owasp-test-guide-list'),

    # Pentests
    path('api/pentests/', PentestListCreateView.as_view(), name='pentest-list'),
    path('api/pentests/history/', PentestHistoryListView.as_view(), name='pentest-history'),
    path('api/pentests/<uuid:pk>/', PentestDetailView.as_view(), name='pentest-detail'),
    path('api/pentests/<uuid:pk>/close-reopen/', PentestCloseReopenView.as_view(), name='pentest-close-reopen'),
    path('api/pentests/<uuid:pk>/merge/', PentestMergeView.as_view(), name='pentest-merge'),
    path('api/pentests/<uuid:pk>/members/', PentestMemberListCreateView.as_view(), name='pentest-member-list'),
    path('api/pentests/<uuid:pk>/members/<uuid:member_pk>/', PentestMemberDetailView.as_view(), name='pentest-member-detail'),
    path('api/pentests/<uuid:pk>/mitre-nav/', PentestMitreNavView.as_view(), name='pentest-mitre-nav'),
    path('api/pentests/<uuid:pk>/mitre-heatmap/', PentestMitreHeatmapView.as_view(), name='pentest-mitre-heatmap'),
    path('api/pentests/<uuid:pk>/owasp-heatmap/', PentestOwaspHeatmapView.as_view(), name='pentest-owasp-heatmap'),
    path('api/pentests/<uuid:pk>/unlinked-activities/', PentestUnlinkedActivitiesView.as_view(), name='pentest-unlinked-activities'),
    path('api/pentests/<uuid:pk>/methodology-template/', PentestMethodologyTemplateView.as_view(), name='pentest-methodology-template'),
    path('api/pentests/<uuid:pk>/owasp-nav/', PentestOwaspNavView.as_view(), name='pentest-owasp-nav'),

    # Dashboard Stats
    path('api/pentests/<uuid:pk>/dashboard/', PentestDashboardView.as_view(), name='pentest-dashboard'),
    path('api/pentests/<uuid:pk>/exports/', PentestExportView.as_view(), name='pentest-export'),

    # Activities
    path('api/pentests/<uuid:pk>/activities/', ActivityListCreateView.as_view(), name='activity-list'),
    path('api/pentests/<uuid:pk>/activities/reorder/', ActivityReorderView.as_view(), name='activity-reorder'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/', ActivityDetailView.as_view(), name='activity-detail'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/clone/', ActivityCloneView.as_view(), name='activity-clone'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/evidences/', ActivityEvidenceListCreateView.as_view(), name='activity-evidence-list'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/evidences/reorder/', ActivityEvidenceReorderView.as_view(), name='activity-evidence-reorder'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/evidences/document/', ActivityEvidenceDocumentView.as_view(), name='activity-evidence-document'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/evidences/<uuid:evidence_pk>/', ActivityEvidenceDetailView.as_view(), name='activity-evidence-detail'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/shares/', ActivityShareListCreateView.as_view(), name='activity-share-list'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/shares/<uuid:share_pk>/', ActivityShareDeleteView.as_view(), name='activity-share-delete'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/evidences/<uuid:evidence_pk>/download-token/', EvidenceDownloadTokenView.as_view(), name='evidence-download-token'),

    # Reports
    path('api/pentests/<uuid:pk>/reports/', ReportListCreateView.as_view(), name='report-list'),
    path('api/pentests/<uuid:pk>/reports/<uuid:report_pk>/', ReportDetailView.as_view(), name='report-detail'),
    path('api/pentests/<uuid:pk>/reports/<uuid:report_pk>/download/', ReportDownloadView.as_view(), name='report-download'),
    path('api/pentests/<uuid:pk>/reports/<uuid:report_pk>/regenerate/', ReportRegenerateView.as_view(), name='report-regenerate'),

    # Retests
    path('api/pentests/<uuid:pk>/retests/', RetestListCreateView.as_view(), name='retest-list'),
    path('api/pentests/<uuid:pk>/retests/<uuid:retest_pk>/', RetestDetailView.as_view(), name='retest-detail'),
    path('api/pentests/<uuid:pk>/retests/<uuid:retest_pk>/activities/<uuid:retest_activity_pk>/', RetestActivityUpdateView.as_view(), name='retest-activity-detail'),
    path('api/pentests/<uuid:pk>/retests/<uuid:retest_pk>/activities/<uuid:retest_activity_pk>/evidences/', RetestEvidenceListCreateView.as_view(), name='retest-evidence-list'),
    path('api/pentests/<uuid:pk>/retests/<uuid:retest_pk>/activities/<uuid:retest_activity_pk>/evidences/<uuid:evidence_pk>/', RetestEvidenceDetailView.as_view(), name='retest-evidence-detail'),

    # Pentest Requirements
    path('api/pentests/<uuid:pk>/requirements/', RequirementListCreateView.as_view(), name='requirement-list'),
    path('api/pentests/<uuid:pk>/requirements/<uuid:requirement_pk>/', RequirementDetailView.as_view(), name='requirement-detail'),
    path('api/pentests/<uuid:pk>/requirements/<uuid:requirement_pk>/fulfill/', RequirementFulfillView.as_view(), name='requirement-fulfill'),

    # Pentest Scope (Escopo)
    path('api/pentests/<uuid:pk>/scopes/', ScopeListCreateView.as_view(), name='scope-list'),
    path('api/pentests/<uuid:pk>/scopes/<uuid:scope_pk>/', ScopeDetailView.as_view(), name='scope-detail'),

    # Pentest Schedule (Cronograma)
    path('api/pentests/<uuid:pk>/schedule/', ScheduleListCreateView.as_view(), name='schedule-list'),
    path('api/pentests/<uuid:pk>/schedule/<uuid:item_pk>/', ScheduleDetailView.as_view(), name='schedule-detail'),

    # Detection Tools (global settings)
    path('api/detection-tools/', DetectionToolListView.as_view(), name='detection-tool-list'),

    # Tactical Positions (per pentest)
    path('api/pentests/<uuid:pk>/tactical-positions/', TacticalPositionListCreateView.as_view(), name='tactical-position-list'),

    # Detection & Response (Blue/Purple Team)
    path('api/pentests/<uuid:pk>/detections/', DetectionLogListCreateView.as_view(), name='detection-list'),
    path('api/pentests/<uuid:pk>/detections/metrics/', DetectionMetricsView.as_view(), name='detection-metrics'),
    path('api/pentests/<uuid:pk>/detections/<uuid:detection_pk>/', DetectionLogDetailView.as_view(), name='detection-detail'),
    path('api/pentests/<uuid:pk>/detections/<uuid:detection_pk>/refute/', DetectionRefuteView.as_view(), name='detection-refute'),
    path('api/pentests/<uuid:pk>/activities/<uuid:activity_pk>/refuted-detections/', RefutedDetectionView.as_view(), name='refuted-detections'),
    path('api/pentests/<uuid:pk>/refuted-detections/<uuid:refuted_pk>/evidences/<uuid:evidence_id>/download/', RefutedEvidenceDownloadView.as_view(), name='refuted-evidence-download'),
    path('api/pentests/<uuid:pk>/detections/<uuid:detection_pk>/responses/', ResponseLogListCreateView.as_view(), name='response-list'),
    path('api/pentests/<uuid:pk>/detections/<uuid:detection_pk>/responses/<uuid:response_pk>/', ResponseLogDetailView.as_view(), name='response-detail'),
    path('api/pentests/<uuid:pk>/detections/<uuid:detection_pk>/evidences/', DetectionEvidenceListCreateView.as_view(), name='detection-evidence-list'),
    path('api/pentests/<uuid:pk>/detections/<uuid:detection_pk>/evidences/<uuid:evidence_pk>/', DetectionEvidenceDetailView.as_view(), name='detection-evidence-detail'),

    # PPTX Templates
    path('api/pptx-templates/', PptxTemplateListCreateView.as_view(), name='pptx-template-list'),
    path('api/pptx-templates/active/', PptxTemplateActiveView.as_view(), name='pptx-template-active'),
    path('api/pptx-templates/<uuid:pk>/', PptxTemplateDetailView.as_view(), name='pptx-template-detail'),
    path('api/pptx-templates/<uuid:pk>/reparse/', PptxTemplateReparseView.as_view(), name='pptx-template-reparse'),
    path('api/pptx-templates/<uuid:pk>/reactivate/', PptxTemplateReactivateView.as_view(), name='pptx-template-reactivate'),
    path('api/pptx-templates/<uuid:pk>/upload-file/', PptxTemplateUploadFileView.as_view(), name='pptx-template-upload-file'),
    path('api/pptx-templates/<uuid:pk>/download/', PptxTemplateDownloadView.as_view(), name='pptx-template-download'),
    path('api/pptx-templates/<uuid:pk>/layouts/', PptxLayoutListView.as_view(), name='pptx-layout-list'),
    path('api/pptx-templates/<uuid:pk>/layouts/<uuid:layout_pk>/', PptxLayoutDetailView.as_view(), name='pptx-layout-detail'),
    path('api/pptx-templates/<uuid:pk>/layouts/<uuid:layout_pk>/mappings/', PptxLayoutMappingsView.as_view(), name='pptx-layout-mappings'),
    path('api/pptx-templates/<uuid:pk>/component-mappings/', PptxComponentMappingView.as_view(), name='pptx-component-mapping'),
    path('api/pptx-templates/<uuid:pk>/component-mappings/<str:component_type>/', PptxComponentMappingDeleteView.as_view(), name='pptx-component-mapping-delete'),
    path('api/pptx-templates/<uuid:pk>/component-mappings/<str:component_type>/placeholders/', PptxComponentMappingPlaceholdersView.as_view(), name='pptx-component-mapping-placeholders'),
    path('api/pptx-component-types/', PptxComponentTypesView.as_view(), name='pptx-component-types'),

    # ChatGPT Integration
    path('api/chatgpt-settings/', ChatGPTSettingsView.as_view(), name='chatgpt-settings'),
    path('api/pentests/<uuid:pk>/generate-ai-texts/', PentestGenerateAITextsView.as_view(), name='pentest-generate-ai-texts'),

    # Evidence download (public, uses single-use token)
    path('api/evidences/download/', EvidenceDownloadView.as_view(), name='evidence-download'),

    # MITRE ATT&CK
    path('api/mitre/stats/', MitreStatsView.as_view(), name='mitre-stats'),
    path('api/mitre/search/', MitreSearchView.as_view(), name='mitre-search'),
    path('api/mitre/tactics/', MitreTacticListView.as_view(), name='mitre-tactic-list'),
    path('api/mitre/tactics/<uuid:pk>/', MitreTacticDetailView.as_view(), name='mitre-tactic-detail'),
    path('api/mitre/techniques/', MitreTechniqueListView.as_view(), name='mitre-technique-list'),
    path('api/mitre/techniques/<uuid:pk>/', MitreTechniqueDetailView.as_view(), name='mitre-technique-detail'),
    path('api/mitre/mitigations/', MitreMitigationListView.as_view(), name='mitre-mitigation-list'),
    path('api/mitre/mitigations/<uuid:pk>/', MitreMitigationDetailView.as_view(), name='mitre-mitigation-detail'),
    path('api/mitre/groups/', MitreGroupListView.as_view(), name='mitre-group-list'),
    path('api/mitre/groups/<uuid:pk>/', MitreGroupDetailView.as_view(), name='mitre-group-detail'),
    path('api/mitre/software/', MitreSoftwareListView.as_view(), name='mitre-software-list'),
    path('api/mitre/software/<uuid:pk>/', MitreSoftwareDetailView.as_view(), name='mitre-software-detail'),

    # MCP (Model Context Protocol) — authenticated agent access.
    # Auth: OAuth client_credentials (client_id = user id, secret = PAT) or a
    # PAT sent directly as Bearer. See views/mcp.py and MCP.md.
    path('mcp', MCPView.as_view(), name='mcp'),
    path('mcp/', MCPView.as_view()),
    path('mcp/token', MCPTokenView.as_view(), name='mcp-token'),
    path('mcp/token/', MCPTokenView.as_view()),
    path('.well-known/oauth-protected-resource', OAuthProtectedResourceView.as_view(), name='mcp-oauth-prm'),
    path('.well-known/oauth-protected-resource/mcp', OAuthProtectedResourceView.as_view()),
    path('.well-known/oauth-authorization-server', OAuthAuthorizationServerView.as_view(), name='mcp-oauth-as'),

    # API Documentation (Swagger / ReDoc) — admin only
    path('api/docs/schema/', ProtectedSchemaView.as_view(), name='api-schema'),
    path('api/docs/swagger/', ProtectedSwaggerView.as_view(url_name='secmatrix:api-schema'), name='api-swagger'),
    path('api/docs/redoc/', ProtectedRedocView.as_view(url_name='secmatrix:api-schema'), name='api-redoc'),

]
