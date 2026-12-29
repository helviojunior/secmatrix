from rest_framework import serializers

from secmatrix.models import Company, CompanyMember, User
from secmatrix.dbmodels.password_policy import PasswordPolicy
from secmatrix.dbmodels.company_password_policy import CompanyPasswordPolicy
from secmatrix.dbmodels.ui_settings import UiSettings
from secmatrix.dbmodels.report_theme import ReportTheme


# Endereços que dispensam a validação estrita de formato de e-mail (RFC). O
# admin padrão criado no bootstrap usa um endereço local sem TLD (admin@matrix),
# que um EmailField rejeitaria — impedindo o login. A comparação é feita sobre o
# valor normalizado (strip + lower), igual ao que a view usa depois.
EMAIL_FORMAT_WHITELIST = {'admin@matrix'}


class EmailStepSerializer(serializers.Serializer):
    email = serializers.CharField()

    def validate_email(self, value):
        if value.strip().lower() in EMAIL_FORMAT_WHITELIST:
            return value
        from django.core.validators import validate_email as _validate_email
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            _validate_email(value)
        except DjangoValidationError:
            raise serializers.ValidationError('Informe um endereço de e-mail válido.')
        return value


class MfaStepSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=6, max_length=6)

    def validate_code(self, value):
        if not value.isdigit():
            raise serializers.ValidationError("O código deve conter exatamente 6 dígitos.")
        return value


class PasswordStepSerializer(serializers.Serializer):
    password = serializers.CharField()


class ChangePasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(min_length=8)
    confirm_password = serializers.CharField(min_length=8)

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'As senhas não coincidem.'})
        return data


class UserSerializer(serializers.Serializer):
    user_id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    is_admin = serializers.BooleanField()
    # Preferência individual ('' = herda da Company); e o idioma efetivo já
    # resolvido, usado pelo frontend para adotar o idioma logo após o login.
    language = serializers.CharField(required=False, allow_blank=True)
    effective_language = serializers.CharField(read_only=True)


class CompanySerializer(serializers.ModelSerializer):
    cnpj = serializers.CharField(max_length=18, required=False, allow_blank=True, allow_null=True)
    report_language = serializers.ChoiceField(
        choices=Company.REPORT_LANGUAGE_CHOICES, required=False,
    )

    class Meta:
        model = Company
        fields = [
            'id', 'name', 'cnpj', 'report_language',
            'white_label_enabled', 'report_company_name', 'report_theme',
            'enabled', 'created', 'updated',
        ]
        read_only_fields = [
            'id', 'created', 'updated',
            'white_label_enabled', 'report_company_name',
        ]

    def validate_cnpj(self, value):
        if not value:
            return None

        digits = ''.join(c for c in value if c.isdigit())

        if len(digits) != 14:
            raise serializers.ValidationError('CNPJ deve conter 14 dígitos.')

        # Reject all-same-digit CNPJs (11.111.111/1111-11, etc.)
        if len(set(digits)) == 1:
            raise serializers.ValidationError('CNPJ inválido.')

        # Validate check digits
        weights_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        weights_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

        total = sum(int(digits[i]) * weights_1[i] for i in range(12))
        remainder = total % 11
        check_1 = 0 if remainder < 2 else 11 - remainder

        if int(digits[12]) != check_1:
            raise serializers.ValidationError('CNPJ inválido.')

        total = sum(int(digits[i]) * weights_2[i] for i in range(13))
        remainder = total % 11
        check_2 = 0 if remainder < 2 else 11 - remainder

        if int(digits[13]) != check_2:
            raise serializers.ValidationError('CNPJ inválido.')

        return value


class CompanyMemberSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source='user.email', read_only=True)
    user_name = serializers.CharField(source='user.full_name', read_only=True)

    class Meta:
        model = CompanyMember
        fields = ['id', 'company', 'user', 'user_email', 'user_name', 'is_admin', 'created']
        read_only_fields = ['id', 'created']


class PasswordPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = PasswordPolicy
        fields = ['id', 'min_length', 'require_uppercase', 'require_lowercase',
                  'require_special_char', 'blacklist_words']
        read_only_fields = ['id']


class CompanyPasswordPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = CompanyPasswordPolicy
        fields = ['id', 'company', 'min_length', 'require_uppercase', 'require_lowercase',
                  'require_special_char', 'blacklist_words']
        read_only_fields = ['id', 'company']


class UiSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = UiSettings
        fields = ['logo_url', 'logo_alignment', 'sidebar_active_color', 'favicon_url']

    def validate_logo_alignment(self, value):
        valid = {c[0] for c in UiSettings.LOGO_ALIGNMENT_CHOICES}
        if value not in valid:
            raise serializers.ValidationError(
                f'Alinhamento inválido. Use um destes: {", ".join(sorted(valid))}.'
            )
        return value


class ReportThemeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportTheme
        fields = [
            'id', 'name', 'is_default',
            'color_primary', 'color_text', 'color_cover_bg', 'color_cover_title',
            'color_cover_accent', 'color_table_header_bg', 'color_table_header_text',
            'risk_colors',
            'font_family', 'font_size_base',
            'header_enabled', 'header_text', 'header_color', 'header_show_rule',
            'footer_enabled', 'footer_left_text', 'footer_show_page_numbers',
            'cover_layout', 'cover_title_override', 'cover_show_watermark',
            'cover_logo_position', 'cover_hide_default_art',
            'cover_hide_subtitle', 'cover_client_accent',
            'cover_show_date', 'cover_date_override',
            'cover_header_rule', 'cover_header_rule_mm', 'cover_header_rule_color',
            'cover_content_top_override_mm',
            'severity_table_intro', 'severity_table_bordered',
            'severity_table_show_header', 'severity_table_color_mode',
            'severity_table_orientation', 'severity_table_show_range',
            'severity_table_ranges',
            'methodology_by_framework',
            'images',
            'extra', 'created', 'updated',
        ]
        read_only_fields = ['id', 'created', 'updated']

    # One embedded image may be large (a cover background); cap each and the set.
    _MAX_IMAGE_BYTES = 4 * 1024 * 1024
    _MAX_IMAGES = 12

    # Fields that hold a single CSS color and must look like one.
    _COLOR_FIELDS = (
        'color_primary', 'color_text', 'color_cover_bg', 'color_cover_title',
        'color_cover_accent', 'color_table_header_bg', 'color_table_header_text',
        'header_color', 'cover_header_rule_color',
    )

    @staticmethod
    def _looks_like_color(value):
        """Accept #rgb / #rrggbb (and #rrggbbaa) hex colors."""
        import re
        return bool(re.fullmatch(r'#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})', value or ''))

    def validate(self, attrs):
        for field in self._COLOR_FIELDS:
            if field in attrs and not self._looks_like_color(attrs[field]):
                raise serializers.ValidationError(
                    {field: 'Cor inválida. Use hexadecimal, ex.: #dc3545.'}
                )
        rc = attrs.get('risk_colors')
        if rc is not None:
            if not isinstance(rc, dict):
                raise serializers.ValidationError(
                    {'risk_colors': 'Deve ser um objeto {severidade: cor}.'}
                )
            for key, color in rc.items():
                if color and not self._looks_like_color(color):
                    raise serializers.ValidationError(
                        {'risk_colors': f'Cor inválida para "{key}": {color}.'}
                    )
        mode = attrs.get('severity_table_color_mode')
        if mode is not None and mode not in ('background', 'text'):
            raise serializers.ValidationError(
                {'severity_table_color_mode': 'Use "background" ou "text".'}
            )
        orient = attrs.get('severity_table_orientation')
        if orient is not None and orient not in ('horizontal', 'vertical'):
            raise serializers.ValidationError(
                {'severity_table_orientation': 'Use "horizontal" ou "vertical".'}
            )
        ranges = attrs.get('severity_table_ranges')
        if ranges is not None and not isinstance(ranges, dict):
            raise serializers.ValidationError(
                {'severity_table_ranges': 'Deve ser um objeto {severidade: texto}.'}
            )
        return attrs

    def validate_font_size_base(self, value):
        if not (6 <= value <= 16):
            raise serializers.ValidationError('O tamanho base deve estar entre 6 e 16 pt.')
        return value

    def validate_images(self, value):
        if value in (None, ''):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError('Deve ser uma lista de imagens.')
        if len(value) > self._MAX_IMAGES:
            raise serializers.ValidationError(
                f'No máximo {self._MAX_IMAGES} imagens por tema.'
            )
        for i, img in enumerate(value):
            if not isinstance(img, dict):
                raise serializers.ValidationError(f'Imagem #{i + 1} inválida.')
            data = img.get('data') or ''
            if not isinstance(data, str) or not data.startswith('data:image/'):
                raise serializers.ValidationError(
                    f'Imagem #{i + 1}: use um data URI de imagem (data:image/...).'
                )
            # Rough byte size of the base64 payload.
            b64 = data.split(',', 1)[-1]
            if len(b64) * 3 / 4 > self._MAX_IMAGE_BYTES:
                raise serializers.ValidationError(
                    f'Imagem #{i + 1} excede {self._MAX_IMAGE_BYTES // (1024 * 1024)} MB.'
                )
            mode = img.get('mode')
            if mode not in (None, '', 'anchored', 'background', 'band'):
                raise serializers.ValidationError(
                    f'Imagem #{i + 1}: modo inválido.'
                )
            if mode == 'band' and img.get('band_edge') not in (None, '', 'top', 'bottom'):
                raise serializers.ValidationError(
                    f'Imagem #{i + 1}: borda da faixa inválida (use "top" ou "bottom").'
                )
        return value


class CompanyWhiteLabelSerializer(serializers.ModelSerializer):
    """White-label branding applied to the generated PDF report.

    The logo itself is not exposed as a media URL — MEDIA is not publicly
    served — it is streamed by the white-label logo endpoint instead.
    """
    has_logo = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            'white_label_enabled', 'report_company_name',
            'has_logo', 'report_logo_width', 'report_logo_height',
        ]
        read_only_fields = ['report_logo_width', 'report_logo_height']

    def get_has_logo(self, obj):
        return bool(obj.report_logo)

    def validate(self, attrs):
        enabled = attrs.get('white_label_enabled', self.instance.white_label_enabled)
        name = attrs.get('report_company_name', self.instance.report_company_name)

        if enabled and not (name or '').strip():
            raise serializers.ValidationError({
                'report_company_name': 'Informe o nome que aparecerá no relatório.',
            })

        if enabled and not self.instance.report_logo:
            raise serializers.ValidationError({
                'logo': 'Envie a logo antes de ativar o white-label.',
            })

        return attrs


class UserManagementSerializer(serializers.Serializer):
    user_id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    is_admin = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    company_name = serializers.CharField(read_only=True)
    is_company_admin = serializers.SerializerMethodField()
    companies = serializers.SerializerMethodField()

    def get_is_company_admin(self, obj):
        return obj.company_memberships.filter(is_admin=True).exists()

    def get_companies(self, obj):
        memberships = obj.company_memberships.select_related('company').all()
        return [
            {
                'id': str(m.company.id),
                'name': m.company.name,
                'is_admin': m.is_admin,
            }
            for m in memberships
            if m.company.enabled
        ]


class UserCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(required=False, default='')
    last_name = serializers.CharField(required=False, default='')
    is_admin = serializers.BooleanField(required=False, default=False)
    company_name = serializers.CharField(required=False, default='')
    company_id = serializers.UUIDField(required=False, allow_null=True)
    is_company_admin = serializers.BooleanField(required=False, default=False)

    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError('Este e-mail já está cadastrado.')
        return value
