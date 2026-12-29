"""Tradução de textos voltados ao usuário (API e e-mails).

Portado da estrutura de idioma do base-project. Regras:

* **EN é o idioma de FALLBACK do catálogo**: uma chave sem tradução no idioma
  ativo cai para EN — nunca para outro idioma nem para a chave crua (se a chave
  também não existir em EN, devolve o ``default`` recebido, e só então a chave).
  Toda chave adicionada em pt-br precisa existir em EN.
* Não confunda o FALLBACK do catálogo (``DEFAULT_LANGUAGE`` = 'en', constante de
  código) com o PADRÃO DO SISTEMA (``settings.DEFAULT_LANGUAGE``, configurável
  por deploy, hoje 'pt-br'): o padrão do sistema é o último degrau da detecção
  da tela de login (ver ``language_for_request``), servido pelo
  ``AuthConfigView``; o fallback do catálogo é o que garante que toda chave
  sempre resolve.
* O idioma efetivo de um usuário vem da preferência dele -> idioma da Company
  (``report_language``) -> padrão do sistema (ver ``User.effective_language``).

Catálogos são dicionários planos com chaves em ``dominio.item``.
"""

#: Fallback do CATÁLOGO: idioma em que toda chave existe. NÃO é o padrão do
#: sistema (esse é ``settings.DEFAULT_LANGUAGE``, configurável por deploy).
DEFAULT_LANGUAGE = 'en'
SUPPORTED_LANGUAGES = ('en', 'pt-br')

CATALOGS = {
    'en': {
        # Erros genéricos de autorização / autenticação
        'error.notAuthenticated': 'Not authenticated.',
        'error.accessDenied': 'Access denied.',
        'error.invalidCredentials': 'Invalid credentials.',
        'error.notFound': 'Not found.',
        'error.generic': 'Something went wrong. Please try again.',

        # Fluxo de login (3 etapas: e-mail -> MFA -> senha)
        'auth.invalidSession': 'Invalid session.',
        'auth.mfaNotCompleted': 'MFA step not completed.',
        'auth.accountLocked': 'Account temporarily locked. Please try again later.',
        'auth.wrongPassword': 'Incorrect password.',
        'auth.invalidMfaCode': 'Invalid verification code.',
        'auth.emailRequired': 'E-mail is required.',

        # Setup inicial do super-admin (primeiro boot)
        'setup.alreadyCompleted': 'Initial setup has already been completed.',
        'setup.noAdmin': 'No administrator account to set up.',
        'setup.invalidToken': 'Invalid setup token.',
        'setup.mfaExpired': 'The MFA secret expired. Reload the page and scan the QR code again.',
        'setup.passwordsDontMatch': 'The passwords do not match.',
        'setup.invalidMfaCode': 'Invalid verification code.',
        'setup.check.minLength': 'At least {min} characters',
        'setup.check.upper': 'Uppercase letter',
        'setup.check.lower': 'Lowercase letter',
        'setup.check.special': 'Special character',
        'setup.check.noBlacklist': 'No forbidden words',
        'setup.check.hasBlacklist': 'Must not contain "{word}"',

        # Troca de senha
        'password.changeFailed': 'Could not change the password.',
        'password.mismatch': 'The passwords do not match.',

        # Preferência do próprio usuário (/api/auth/me/)
        'me.languageRequired': 'Language is required.',
        'me.languageInvalid': 'Unsupported language.',

        # Tokens de acesso pessoal (PAT) / integração
        'integration.tokenRequired': 'Missing access token.',
        'integration.tokenInvalid': 'Invalid or disabled access token.',
        'integration.notAllowed': 'This token is not allowed to use this endpoint.',

        # Erros genéricos adicionais
        'error.userNotFound': 'User not found.',
        'error.userDisabled': 'User account is disabled.',
        'error.fileNotFound': 'File not found.',
        'error.noFileSent': 'No file sent.',

        # Tokens de download / compartilhamento de uso único
        'token.notProvided': 'Token not provided.',
        'token.invalid': 'Invalid token.',
        'token.expiredOrUsed': 'Token expired or already used.',

        # Uploads de imagem
        'image.maxSize5mb': 'The image must be at most 5 MB.',

        # Testes de invasão (pentests)
        'pentest.notFound': 'Penetration test not found.',
        'pentest.closed': 'This test is closed and cannot be changed.',
        'pentest.reopenJustificationRequired': 'A justification is required to reopen a closed test.',
        'pentest.invalidAction': 'Invalid action. Use "close" or "reopen".',
        'pentest.onlyAdminCloseReopen': 'Only the system administrator can close or reopen tests.',
        'pentest.onlyAdminMerge': 'Only system administrators can perform a merge.',
        'pentest.sourceIdRequired': 'The source_id field is required.',
        'pentest.mergeTargetNotFound': 'Target test not found.',
        'pentest.mergeSourceNotFound': 'Source test not found.',
        'pentest.mergeSameTest': 'The source and target tests must be different.',
        'pentest.mergeDone': 'Merge completed. All data was migrated to "{name}".',
        'pentest.typeNoBlueTeam': 'The test type does not allow a Blue Team.',
        'pentest.userNotInCompany': "The user does not belong to this test's company.",
        'pentest.userAlreadyMember': 'The user is already a member of this test.',
        'pentest.invalidTeam': 'Invalid team.',
        'pentest.memberNotFound': 'Member not found.',
        'pentest.noMethodologyText': "No methodology text defined in the theme for this test's frameworks.",

        # Atividades / apontamentos, cenários e evidências
        'activity.scenarioNotFound': 'Scenario not found.',
        'activity.evidenceNotFound': 'Evidence not found.',
        'activity.shareNotFound': 'Share not found.',
        'activity.userIdRequired': 'user_id is required.',
        'activity.alreadyShared': 'This scenario is already shared with this user.',
        'activity.orderMustBeList': 'The order field must be a list of IDs.',
        'activity.blocksMustBeList': 'The blocks field must be a list.',
        'activity.textContentOnlyForTypes': 'Text content is only accepted for note, text, source code or body text evidence.',
        'activity.sendFileOrText': 'Send a file or the text content.',
        'activity.editTextContentOnly': 'Only the content of note, text, source code or body text evidence can be edited.',
        'activity.blockInvalid': 'Block {num} is invalid.',
        'activity.blockOnlyTextCreate': 'Block {num}: only text evidence can be created through the document. Images are sent via upload.',
        'activity.blockEvidenceNotFound': 'Block {num}: evidence not found in this scenario.',
        'activity.blockEvidenceRepeated': 'Block {num}: evidence repeated in the document.',
        'activity.blockBlueTeamNotEditable': 'Block {num}: Blue Team evidence cannot be edited through the document.',
        'activity.blockInvalidType': 'Block {num}: invalid type.',
        'activity.blockOnlyTextEditable': 'Block {num}: only text evidence has editable content.',

        # Blue/Purple Team — detecções e respostas
        'detection.onlyBluePurpleRegister': 'Only Blue Team or Purple Team members can register Detections.',
        'detection.onlyPurpleRedRefute': 'Only Purple Team or Red Team members can refute detections.',
        'detection.notFound': 'Detection not found.',
        'detection.alreadyRefuted': 'This detection has already been refuted.',
        'detection.refutedFileNotFound': 'Refuted file not found.',
        'detection.responseNotFound': 'Response not found.',
        'detection.blueTeamNotEnabled': 'Blue Team is not enabled for this test.',
        'detection.activityNotInTest': 'The activity does not belong to this test.',

        # MITRE ATT&CK (referência)
        'mitre.tacticNotFound': 'Tactic not found.',
        'mitre.techniqueNotFound': 'Technique not found.',
        'mitre.mitigationNotFound': 'Mitigation not found.',
        'mitre.groupNotFound': 'Group not found.',
        'mitre.softwareNotFound': 'Software not found.',
        'mitre.minSearchChars': 'Enter at least 2 characters to search.',

        # OIDC / SSO
        'oidc.disabled': 'OIDC is disabled.',
        'oidc.notInitializedWellKnown': 'OIDC not initialized (well-known not loaded).',
        'oidc.errorPrefix': 'OIDC error: {error}',
        'oidc.paramsMissing': 'Missing OIDC parameters.',
        'oidc.invalidState': 'Invalid OIDC state.',
        'oidc.notInitialized': 'OIDC not initialized (endpoints missing).',
        'oidc.tokenExchangeFailed': 'Failed to exchange code for token.',
        'oidc.noIdToken': 'OIDC response without id_token.',
        'oidc.idTokenValidationFailed': 'id_token validation failed.',
        'oidc.invalidNonce': 'Invalid OIDC nonce.',
        'oidc.tenantsNotConfigured': 'Authorized tenants not configured.',
        'oidc.tenantNotAuthorized': 'Tenant not authorized.',
        'oidc.noEmail': "OIDC token without the user's e-mail.",

        # MCP
        'mcp.tokenMissing': 'Missing token.',
        'mcp.tokenInvalid': 'Invalid or expired token.',
        'mcp.onlyClientCredentials': 'Only client_credentials is supported.',

        # Tipos de teste (pentest types) / OWASP
        'pentestType.notFound': 'Test type not found.',
        'pentestType.owaspItemNotFound': 'OWASP item not found.',

        # Modelos PPTX
        'pptx.templateNotFound': 'Template not found.',
        'pptx.fileRequired': 'PPTX file is required.',
        'pptx.invalidFile': 'The file must be a valid PPTX (.pptx).',
        'pptx.layoutNotFound': 'Layout not found.',
        'pptx.mappingNotFound': 'Mapping not found.',
        'pptx.noActiveTemplate': 'No active PPTX template.',
        'pptx.fileNotFound': 'This template has no PPTX file.',
        'pptx.fileAccessError': 'Could not read the template file.',

        # Perfil do usuário / tokens de acesso pessoal
        'profile.currentPasswordRequired': 'The current password is required to change the password.',
        'profile.currentPasswordWrong': 'Incorrect current password.',
        'profile.newPasswordMismatch': 'The new password and its confirmation do not match.',
        'profile.passwordTooShort': 'The new password must be at least 8 characters long.',
        'profile.tokenNameRequired': 'The token name is required.',
        'profile.tokenExpiryRequired': 'The expiry date is required.',
        'profile.tokenNotFound': 'Token not found.',
        'profile.tokenRevoked': 'Token revoked successfully.',

        # Relatórios
        'report.onlyAdminGeneratePptx': 'Only administrators can generate PPTX reports.',
        'report.pptxTemplateNotProcessed': 'PPTX template not found or not processed.',
        'report.noActivePptxTemplate': 'No active PPTX template found.',
        'report.notFound': 'Report not found.',
        'report.onlyAdminDownloadPptx': 'Only administrators can download PPTX reports.',
        'report.notGenerated': 'The report has not been generated yet or failed to generate.',
        'report.fileAccessError': 'Error accessing the report file.',

        # Retestes
        'retest.notFound': 'Retest not found.',
        'retest.activityNotFound': 'Retest finding not found.',

        # Requisitos
        'requirement.notFound': 'Requirement not found.',
        'requirement.onlyAdminPurpleCreate': 'Only administrators and Purple Team can create requirements.',
        'requirement.onlyAdminPurpleUpdate': 'Only administrators and Purple Team can change requirements.',
        'requirement.onlyAdminPurpleDelete': 'Only administrators and Purple Team can remove requirements.',

        # Escopo e cronograma
        'scope.notFound': 'Scope not found.',
        'scope.scheduleItemNotFound': 'Schedule item not found.',
        'scope.onlyAdminPurpleCreateScope': 'Only administrators and Purple Team can create scopes.',
        'scope.onlyAdminPurpleUpdateScope': 'Only administrators and Purple Team can change scopes.',
        'scope.onlyAdminPurpleDeleteScope': 'Only administrators and Purple Team can remove scopes.',
        'scope.onlyAdminPurpleCreateSchedule': 'Only administrators and Purple Team can create schedule items.',
        'scope.onlyAdminPurpleUpdateSchedule': 'Only administrators and Purple Team can change schedule items.',
        'scope.onlyAdminPurpleDeleteSchedule': 'Only administrators and Purple Team can remove schedule items.',

        # Empresas
        'company.notFound': 'Company not found.',
        'company.logoNotSet': 'Logo not configured.',
        'company.logoReadError': 'Could not read the logo.',
        'company.unsupportedFormat': 'Unsupported format. Use one of these: {allowed}.',

        # Configurações de UI (logo / favicon)
        'uiSettings.invalidType': 'Invalid type.',
        'uiSettings.invalidTypeLogoFavicon': "Invalid type. Use 'logo' or 'favicon'.",
        'uiSettings.unsupportedFormat': 'Unsupported format for {kind}. Accepted: {accepted}',

        # Backup / Restore
        'backup.selectSection': 'Select at least one section.',
        'backup.notFound': 'Backup not found.',
        'backup.unavailable': 'Backup unavailable.',
        'backup.bundleNotFound': 'Bundle not found.',
        'backup.sendFile': 'Send the backup file (.tar.gz).',
        'backup.tokenAndSectionsRequired': 'Token and sections are required.',
        'backup.expired': 'Backup expired. Please upload the file again.',
        'backup.invalidParams': 'Invalid parameters.',

        # ChatGPT / IA
        'chatgpt.onlyAdminGenerate': 'Only administrators can generate AI text.',

        # Swagger / documentação da API
        'swagger.adminOnly': 'Access restricted to administrators.',

        # Gestão de usuários
        'user.cannotDeleteSelf': 'You cannot delete your own account.',
        'user.cannotBlockSelf': 'You cannot block your own account.',
        'user.passwordResetSuccess': 'Password reset and e-mail sent successfully.',
        'user.onlyAdminCreateAdmin': 'Only system administrators can create administrators.',
        'user.onlyAdminChangeField': 'Only system administrators can change this field.',
        'user.passwordChanged': 'Password changed successfully.',
        'user.passwordRequired': 'Enter a password.',
        'user.mfaRegenerated': 'MFA regenerated successfully.',
        'user.tokenNotFound': 'Token not found.',
        'user.tokenNameRequired': 'Enter a name for the token.',
        'user.tokenExpiryRequired': 'Enter the expiry date.',
        'user.tokenUpdated': 'Token updated successfully.',

        # E-mails
        'email.greeting': 'Hello, {name},',
        'email.footer.copyright': '© {year} {brand}. All rights reserved.',
        'email.footer.automatic': 'This is an automatic message — please do not reply.',
    },
    'pt-br': {
        'error.notAuthenticated': 'Não autenticado.',
        'error.accessDenied': 'Acesso negado.',
        'error.invalidCredentials': 'Credenciais inválidas.',
        'error.notFound': 'Não encontrado.',
        'error.generic': 'Algo deu errado. Tente novamente.',

        'auth.invalidSession': 'Sessão inválida.',
        'auth.mfaNotCompleted': 'Etapa de MFA não concluída.',
        'auth.accountLocked': 'Conta temporariamente bloqueada. Tente novamente mais tarde.',
        'auth.wrongPassword': 'Senha incorreta.',
        'auth.invalidMfaCode': 'Código de verificação inválido.',
        'auth.emailRequired': 'E-mail é obrigatório.',

        'setup.alreadyCompleted': 'A configuração inicial já foi concluída.',
        'setup.noAdmin': 'Não há conta de administrador para configurar.',
        'setup.invalidToken': 'Token de setup inválido.',
        'setup.mfaExpired': 'O segredo MFA expirou. Recarregue a página e escaneie o QR code novamente.',
        'setup.passwordsDontMatch': 'As senhas não coincidem.',
        'setup.invalidMfaCode': 'Código de verificação inválido.',
        'setup.check.minLength': 'Mínimo {min} caracteres',
        'setup.check.upper': 'Letra maiúscula',
        'setup.check.lower': 'Letra minúscula',
        'setup.check.special': 'Caractere especial',
        'setup.check.noBlacklist': 'Sem palavras proibidas',
        'setup.check.hasBlacklist': 'Não pode conter "{word}"',

        'password.changeFailed': 'Não foi possível alterar a senha.',
        'password.mismatch': 'As senhas não conferem.',

        'me.languageRequired': 'Idioma é obrigatório.',
        'me.languageInvalid': 'Idioma não suportado.',

        'integration.tokenRequired': 'Token de acesso ausente.',
        'integration.tokenInvalid': 'Token de acesso inválido ou desabilitado.',
        'integration.notAllowed': 'Este token não tem permissão para usar este endpoint.',

        'error.userNotFound': 'Usuário não encontrado.',
        'error.userDisabled': 'Usuário desativado.',
        'error.fileNotFound': 'Arquivo não encontrado.',
        'error.noFileSent': 'Nenhum arquivo enviado.',

        'token.notProvided': 'Token não fornecido.',
        'token.invalid': 'Token inválido.',
        'token.expiredOrUsed': 'Token expirado ou já utilizado.',

        'image.maxSize5mb': 'A imagem deve ter no máximo 5 MB.',

        'pentest.notFound': 'Teste de invasão não encontrado.',
        'pentest.closed': 'Este teste está encerrado e não pode ser alterado.',
        'pentest.reopenJustificationRequired': 'A justificativa é obrigatória para reabrir um teste encerrado.',
        'pentest.invalidAction': 'Ação inválida. Use "close" ou "reopen".',
        'pentest.onlyAdminCloseReopen': 'Apenas o administrador geral do sistema pode encerrar ou reabrir testes.',
        'pentest.onlyAdminMerge': 'Apenas administradores do sistema podem realizar merge.',
        'pentest.sourceIdRequired': 'O campo source_id é obrigatório.',
        'pentest.mergeTargetNotFound': 'Teste de destino não encontrado.',
        'pentest.mergeSourceNotFound': 'Teste de origem não encontrado.',
        'pentest.mergeSameTest': 'Os testes de origem e destino devem ser diferentes.',
        'pentest.mergeDone': 'Merge concluído. Todos os dados foram migrados para "{name}".',
        'pentest.typeNoBlueTeam': 'O tipo de teste não permite Blue Team.',
        'pentest.userNotInCompany': 'O usuário não pertence à empresa deste teste.',
        'pentest.userAlreadyMember': 'Usuário já é membro deste teste.',
        'pentest.invalidTeam': 'Time inválido.',
        'pentest.memberNotFound': 'Membro não encontrado.',
        'pentest.noMethodologyText': 'Nenhum texto de metodologia definido no tema para os frameworks deste teste.',

        'activity.scenarioNotFound': 'Cenário não encontrado.',
        'activity.evidenceNotFound': 'Evidência não encontrada.',
        'activity.shareNotFound': 'Compartilhamento não encontrado.',
        'activity.userIdRequired': 'user_id é obrigatório.',
        'activity.alreadyShared': 'Este cenário já está compartilhado com este usuário.',
        'activity.orderMustBeList': 'Campo order deve ser uma lista de IDs.',
        'activity.blocksMustBeList': 'Campo blocks deve ser uma lista.',
        'activity.textContentOnlyForTypes': 'Conteúdo em texto só é aceito para evidências do tipo nota, texto, código fonte ou body text.',
        'activity.sendFileOrText': 'Envie um arquivo ou o conteúdo em texto.',
        'activity.editTextContentOnly': 'Só é possível editar o conteúdo de evidências do tipo nota, texto, código fonte ou body text.',
        'activity.blockInvalid': 'Bloco {num} inválido.',
        'activity.blockOnlyTextCreate': 'Bloco {num}: só é possível criar evidências de texto pelo documento. Imagens são enviadas no upload.',
        'activity.blockEvidenceNotFound': 'Bloco {num}: evidência não encontrada neste cenário.',
        'activity.blockEvidenceRepeated': 'Bloco {num}: evidência repetida no documento.',
        'activity.blockBlueTeamNotEditable': 'Bloco {num}: evidências do Blue Team não podem ser editadas pelo documento.',
        'activity.blockInvalidType': 'Bloco {num}: tipo inválido.',
        'activity.blockOnlyTextEditable': 'Bloco {num}: só evidências de texto têm conteúdo editável.',

        'detection.onlyBluePurpleRegister': 'Apenas membros do Blue Team ou Purple Team podem registrar Detecções.',
        'detection.onlyPurpleRedRefute': 'Apenas membros do Purple Team ou Red Team podem refutar detecções.',
        'detection.notFound': 'Detecção não encontrada.',
        'detection.alreadyRefuted': 'Esta detecção já foi refutada.',
        'detection.refutedFileNotFound': 'Arquivo refutado não encontrado.',
        'detection.responseNotFound': 'Resposta não encontrada.',
        'detection.blueTeamNotEnabled': 'Blue Team não está habilitado para este teste.',
        'detection.activityNotInTest': 'A atividade não pertence a este teste.',

        'mitre.tacticNotFound': 'Tática não encontrada.',
        'mitre.techniqueNotFound': 'Técnica não encontrada.',
        'mitre.mitigationNotFound': 'Mitigação não encontrada.',
        'mitre.groupNotFound': 'Grupo não encontrado.',
        'mitre.softwareNotFound': 'Software não encontrado.',
        'mitre.minSearchChars': 'Informe pelo menos 2 caracteres para busca.',

        'oidc.disabled': 'OIDC desabilitado.',
        'oidc.notInitializedWellKnown': 'OIDC não inicializado (well-known não carregado).',
        'oidc.errorPrefix': 'Erro OIDC: {error}',
        'oidc.paramsMissing': 'Parâmetros OIDC ausentes.',
        'oidc.invalidState': 'State OIDC inválido.',
        'oidc.notInitialized': 'OIDC não inicializado (endpoints ausentes).',
        'oidc.tokenExchangeFailed': 'Falha ao trocar código por token.',
        'oidc.noIdToken': 'Resposta OIDC sem id_token.',
        'oidc.idTokenValidationFailed': 'Falha na validação do id_token.',
        'oidc.invalidNonce': 'Nonce OIDC inválido.',
        'oidc.tenantsNotConfigured': 'Tenants autorizados não configurados.',
        'oidc.tenantNotAuthorized': 'Tenant não autorizado.',
        'oidc.noEmail': 'Token OIDC sem e-mail do usuário.',

        'mcp.tokenMissing': 'Token ausente.',
        'mcp.tokenInvalid': 'Token inválido ou expirado.',
        'mcp.onlyClientCredentials': 'Apenas client_credentials é suportado.',

        'pentestType.notFound': 'Tipo de teste não encontrado.',
        'pentestType.owaspItemNotFound': 'Item OWASP não encontrado.',

        'pptx.templateNotFound': 'Template não encontrado.',
        'pptx.fileRequired': 'Arquivo PPTX é obrigatório.',
        'pptx.invalidFile': 'O arquivo deve ser um PPTX válido (.pptx).',
        'pptx.layoutNotFound': 'Layout não encontrado.',
        'pptx.mappingNotFound': 'Mapeamento não encontrado.',
        'pptx.noActiveTemplate': 'Nenhum template PPTX ativo.',
        'pptx.fileNotFound': 'Este template não possui arquivo PPTX.',
        'pptx.fileAccessError': 'Não foi possível ler o arquivo do template.',

        'profile.currentPasswordRequired': 'A senha atual é obrigatória para alterar a senha.',
        'profile.currentPasswordWrong': 'Senha atual incorreta.',
        'profile.newPasswordMismatch': 'A nova senha e a confirmação não conferem.',
        'profile.passwordTooShort': 'A nova senha deve ter pelo menos 8 caracteres.',
        'profile.tokenNameRequired': 'O nome do token é obrigatório.',
        'profile.tokenExpiryRequired': 'A data de validade é obrigatória.',
        'profile.tokenNotFound': 'Token não encontrado.',
        'profile.tokenRevoked': 'Token revogado com sucesso.',

        'report.onlyAdminGeneratePptx': 'Apenas administradores podem gerar relatórios PPTX.',
        'report.pptxTemplateNotProcessed': 'Template PPTX não encontrado ou não processado.',
        'report.noActivePptxTemplate': 'Nenhum template PPTX ativo encontrado.',
        'report.notFound': 'Relatório não encontrado.',
        'report.onlyAdminDownloadPptx': 'Apenas administradores podem baixar relatórios PPTX.',
        'report.notGenerated': 'Relatório ainda não foi gerado ou falhou na geração.',
        'report.fileAccessError': 'Erro ao acessar o arquivo do relatório.',

        'retest.notFound': 'Reteste não encontrado.',
        'retest.activityNotFound': 'Apontamento do reteste não encontrado.',

        'requirement.notFound': 'Requisito não encontrado.',
        'requirement.onlyAdminPurpleCreate': 'Apenas administradores e Purple Team podem cadastrar requisitos.',
        'requirement.onlyAdminPurpleUpdate': 'Apenas administradores e Purple Team podem alterar requisitos.',
        'requirement.onlyAdminPurpleDelete': 'Apenas administradores e Purple Team podem remover requisitos.',

        'scope.notFound': 'Escopo não encontrado.',
        'scope.scheduleItemNotFound': 'Item de cronograma não encontrado.',
        'scope.onlyAdminPurpleCreateScope': 'Apenas administradores e Purple Team podem cadastrar escopos.',
        'scope.onlyAdminPurpleUpdateScope': 'Apenas administradores e Purple Team podem alterar escopos.',
        'scope.onlyAdminPurpleDeleteScope': 'Apenas administradores e Purple Team podem remover escopos.',
        'scope.onlyAdminPurpleCreateSchedule': 'Apenas administradores e Purple Team podem cadastrar cronograma.',
        'scope.onlyAdminPurpleUpdateSchedule': 'Apenas administradores e Purple Team podem alterar cronograma.',
        'scope.onlyAdminPurpleDeleteSchedule': 'Apenas administradores e Purple Team podem remover cronograma.',

        'company.notFound': 'Empresa não encontrada.',
        'company.logoNotSet': 'Logo não configurada.',
        'company.logoReadError': 'Não foi possível ler a logo.',
        'company.unsupportedFormat': 'Formato não suportado. Use um destes: {allowed}.',

        'uiSettings.invalidType': 'Tipo inválido.',
        'uiSettings.invalidTypeLogoFavicon': "Tipo inválido. Use 'logo' ou 'favicon'.",
        'uiSettings.unsupportedFormat': 'Formato não suportado para {kind}. Aceitos: {accepted}',

        'backup.selectSection': 'Selecione ao menos uma seção.',
        'backup.notFound': 'Backup não encontrado.',
        'backup.unavailable': 'Backup indisponível.',
        'backup.bundleNotFound': 'Bundle não encontrado.',
        'backup.sendFile': 'Envie o arquivo de backup (.tar.gz).',
        'backup.tokenAndSectionsRequired': 'Token e seções são obrigatórios.',
        'backup.expired': 'Backup expirado. Envie o arquivo novamente.',
        'backup.invalidParams': 'Parâmetros inválidos.',

        'chatgpt.onlyAdminGenerate': 'Apenas administradores podem gerar textos por IA.',

        'swagger.adminOnly': 'Acesso restrito a administradores.',

        'user.cannotDeleteSelf': 'Você não pode excluir sua própria conta.',
        'user.cannotBlockSelf': 'Você não pode bloquear sua própria conta.',
        'user.passwordResetSuccess': 'Senha redefinida e e-mail enviado com sucesso.',
        'user.onlyAdminCreateAdmin': 'Apenas administradores do sistema podem criar administradores.',
        'user.onlyAdminChangeField': 'Apenas administradores do sistema podem alterar este campo.',
        'user.passwordChanged': 'Senha alterada com sucesso.',
        'user.passwordRequired': 'Informe uma senha.',
        'user.mfaRegenerated': 'MFA regenerado com sucesso.',
        'user.tokenNotFound': 'Token não encontrado.',
        'user.tokenNameRequired': 'Informe um nome para o token.',
        'user.tokenExpiryRequired': 'Informe a data de validade.',
        'user.tokenUpdated': 'Token atualizado com sucesso.',

        'email.greeting': 'Olá, {name},',
        'email.footer.copyright': '© {year} {brand}. Todos os direitos reservados.',
        'email.footer.automatic': 'Esta é uma mensagem automática — não responda.',
    },
}


def normalize_language(value):
    """Normaliza um código de idioma para um dos suportados; senão, EN."""
    lang = (value or '').strip().lower().replace('_', '-')
    if lang in SUPPORTED_LANGUAGES:
        return lang
    # 'pt', 'pt-PT', 'pt-br-x' -> pt-br; 'en-US' -> en; qualquer outro -> EN
    base = lang.split('-')[0]
    if base == 'pt':
        return 'pt-br'
    if base == 'en':
        return 'en'
    return DEFAULT_LANGUAGE


def translate(key, language=None, default=None, **params):
    """Traduz ``key`` no idioma dado, com fallback obrigatório para EN."""
    lang = normalize_language(language)
    text = CATALOGS.get(lang, {}).get(key)
    if text is None:
        text = CATALOGS[DEFAULT_LANGUAGE].get(key)
    if text is None:
        text = default if default is not None else key
    if params:
        try:
            return text.format(**params)
        except (KeyError, IndexError):
            return text
    return text


# Alias curto, no mesmo espírito do t() do frontend.
t = translate


def language_for(user):
    """Idioma efetivo de um usuário (preferência -> Company -> padrão)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return system_default_language()
    return normalize_language(getattr(user, 'effective_language', None))


def localized_name(lang, en, pt):
    """Escolhe o rótulo de um dado de referência (OWASP/MITRE) para o idioma.

    Os dados de referência guardam o texto em inglês (``name``) e, opcionalmente,
    em português (``name_pt``). Quem lê em pt-br recebe o português (caindo para o
    inglês quando vazio); qualquer outro idioma recebe o inglês (caindo para o
    português quando vazio). Antes isso era ``name_pt or name`` fixo, que deixava
    a navegação sempre em português mesmo com a conta/empresa em inglês.
    """
    if normalize_language(lang) == 'pt-br':
        return pt or en
    return en or pt


def system_default_language():
    """Padrão do sistema (configurável por deploy, ``settings.DEFAULT_LANGUAGE``).

    É o último degrau da detecção da tela de login. Diferente do fallback do
    catálogo (``DEFAULT_LANGUAGE`` = 'en'), que apenas garante que toda chave
    resolve.
    """
    from django.conf import settings

    return normalize_language(
        getattr(settings, 'DEFAULT_LANGUAGE', '') or DEFAULT_LANGUAGE)


#: Cookie de longa duração com o último idioma usado.
#:
#: É o que faz a escolha sobreviver ao logout: sem ele, quem trocou para
#: português volta a ver a tela de login no padrão do sistema na visita
#: seguinte.
#:
#: **Ao forkar:** renomeie aqui E em `frontend/src/lib/language.js`. O nome
#: está repetido de propósito — o frontend precisa dele antes de qualquer
#: chamada à API, para escolher o idioma da tela de login sem esperar a rede.
LANGUAGE_COOKIE_NAME = 'secmatrix_ln'
#: Um ano. É preferência, não sessão.
LANGUAGE_COOKIE_MAX_AGE = 365 * 24 * 60 * 60


def _country_language(country):
    """Idioma sugerido pelo país de origem (Cloudflare `Cf-Ipcountry`). Só BR
    hoje -> pt-br; os demais não forçam idioma (caem no navegador). Espelha
    `COUNTRY_LANGUAGE` no front (frontend/src/lib/language.js)."""
    return 'pt-br' if str(country or '').strip().upper() == 'BR' else None


def _country_from_request(request):
    """Lê o país de origem do header configurável (settings.GEO_COUNTRY_HEADER,
    ex.: `Cf-Ipcountry`). O nome muda conforme a borda/CDN na frente, então não
    é fixo; o mesmo campo é usado pelo nginx para injetar o data-cf-country."""
    from django.conf import settings

    header = (getattr(settings, 'GEO_COUNTRY_HEADER', 'Cf-Ipcountry')
              or 'Cf-Ipcountry').strip()
    meta_key = 'HTTP_' + header.upper().replace('-', '_')
    return request.META.get(meta_key)


def language_for_request(request):
    """Idioma da requisição, quando ainda não há conta:

        conta -> cookie -> país de origem (Cloudflare `Cf-Ipcountry`)
        -> Accept-Language -> padrão do sistema

    O cookie vem antes de tudo porque é uma escolha EXPLÍCITA de quem usa o
    sistema. Sem cookie, o país de origem decide (quem acessa do Brasil lê em
    português mesmo com o aparelho em inglês); só então vale o navegador
    (configuração do aparelho) e, por fim, o padrão do sistema. Espelha a
    resolução do front (lib/language.js).
    """
    user = getattr(request, 'user', None)
    if user is not None and getattr(user, 'is_authenticated', False):
        return language_for(user)

    cookie = (request.COOKIES.get(LANGUAGE_COOKIE_NAME) or '').strip()
    if cookie:
        # Só aceita o cookie quando ele de fato nomeia um idioma suportado: um
        # valor editado à mão não pode travar a detecção no primeiro degrau.
        if cookie.lower().replace('_', '-') in SUPPORTED_LANGUAGES:
            return normalize_language(cookie)

    from_country = _country_language(_country_from_request(request))
    if from_country:
        return from_country

    header = request.META.get('HTTP_ACCEPT_LANGUAGE')
    if header:
        return normalize_language(header.split(',')[0])

    return system_default_language()


def set_language_cookie(response, language):
    """Carimba o idioma na resposta. Chame no login e ao trocar a preferência.

    `httponly=False` de propósito: o frontend LÊ este cookie para escolher o
    idioma da tela de login antes de falar com a API. O valor não é segredo —
    é o nome de um idioma.
    """
    from django.conf import settings

    response.set_cookie(
        LANGUAGE_COOKIE_NAME,
        normalize_language(language),
        max_age=LANGUAGE_COOKIE_MAX_AGE,
        path='/',
        secure=bool(getattr(settings, 'SESSION_COOKIE_SECURE', False)),
        httponly=False,
        samesite='Lax',
    )
    return response


def tr(request, key, default=None, **params):
    """Traduz no idioma da requisição — atalho para uso dentro das views."""
    return translate(key, language_for_request(request), default=default, **params)
