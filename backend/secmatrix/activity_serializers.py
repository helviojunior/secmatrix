import base64
import mimetypes

from django.core.files.storage import default_storage
from rest_framework import serializers

from secmatrix.models import Activity, ActivityEvidence, DownloadToken, OwaspTestGuide, DetectionLog, ResponseLog, TacticalPosition
from secmatrix.i18n import language_for, localized_name
from secmatrix.services.mitre_phase import resolve_tactic


def _context_lang(context):
    """Idioma efetivo da requisição guardada no contexto do serializer."""
    request = context.get('request') if context else None
    return language_for(getattr(request, 'user', None))


class ActivityEvidenceSerializer(serializers.ModelSerializer):
    file_type_display = serializers.CharField(source='get_file_type_display', read_only=True)
    team_display = serializers.CharField(source='get_team_display', read_only=True)
    thumbnail_base64 = serializers.SerializerMethodField()
    uploaded_by_name = serializers.SerializerMethodField()
    uploaded_by_email = serializers.EmailField(source='uploaded_by.email', read_only=True, default=None)

    class Meta:
        model = ActivityEvidence
        fields = [
            'id', 'name', 'file', 'file_name', 'file_type', 'file_type_display',
            'thumbnail_base64', 'order', 'detection', 'team', 'team_display',
            'uploaded_by', 'uploaded_by_name', 'uploaded_by_email',
            'created',
        ]
        read_only_fields = ['id', 'created']

    def get_uploaded_by_name(self, obj):
        if not obj.uploaded_by:
            return None
        u = obj.uploaded_by
        return f'{u.first_name} {u.last_name}'.strip() or u.email

    def get_thumbnail_base64(self, obj):
        if not obj.thumbnail:
            return None
        try:
            mime, _ = mimetypes.guess_type('thumb.jpg')
            if not mime:
                mime = 'application/octet-stream'
            with default_storage.open(obj.thumbnail.name, 'rb') as f:
                content = f.read()
            b64 = base64.b64encode(content).decode('ascii')
            return f'data:{mime};base64,{b64}'
        except Exception:
            return None


class ActivityEvidenceDocumentSerializer(serializers.ModelSerializer):
    """Evidence as a block of the document editor.

    Unlike ActivityEvidenceSerializer this one inlines the text of text
    evidences (so opening the editor is a single request instead of two per
    block) and, for images, a reusable download URL that can be used straight
    as an <img src>. It deliberately leaves out `thumbnail_base64`: the editor
    shows the real image, and inlining every 200x200 thumbnail would add tens
    of kB per evidence for nothing.
    """

    # Text above this size is not loaded into the editor. Such an evidence is
    # shown as a read-only block so a huge file can never be silently rewritten.
    MAX_INLINE_TEXT = 512 * 1024

    TEXT_TYPES = {'note', 'text', 'source_code', 'body_text'}
    IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'gif', 'png'}

    file_type_display = serializers.CharField(source='get_file_type_display', read_only=True)
    team_display = serializers.CharField(source='get_team_display', read_only=True)
    content = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    editable = serializers.SerializerMethodField()
    truncated = serializers.SerializerMethodField()

    class Meta:
        model = ActivityEvidence
        fields = [
            'id', 'name', 'file_name', 'file_type', 'file_type_display',
            'order', 'detection', 'team', 'team_display',
            'content', 'image_url', 'editable', 'truncated',
        ]
        read_only_fields = fields

    def _extension(self, obj):
        return obj.file_name.rsplit('.', 1)[-1].lower() if '.' in obj.file_name else ''

    def _is_editable_image(self, obj):
        return obj.file_type == 'image' and self._extension(obj) in self.IMAGE_EXTENSIONS

    def _raw_text(self, obj):
        """Read the text of a text evidence, or None if it can't be inlined."""
        if obj.file_type not in self.TEXT_TYPES or not obj.file:
            return None
        cache = self.context.setdefault('_text_cache', {})
        if obj.id in cache:
            return cache[obj.id]

        value = None
        try:
            if obj.file.size <= self.MAX_INLINE_TEXT:
                obj.file.open('rb')
                data = obj.file.read()
                obj.file.close()
                value = data.decode('utf-8', errors='replace')
        except Exception:
            value = None
        cache[obj.id] = value
        return value

    def get_content(self, obj):
        return self._raw_text(obj)

    def get_truncated(self, obj):
        return obj.file_type in self.TEXT_TYPES and self._raw_text(obj) is None

    def get_editable(self, obj):
        if obj.detection:
            return False
        if obj.file_type in self.TEXT_TYPES:
            return self._raw_text(obj) is not None
        return self._is_editable_image(obj)

    def get_image_url(self, obj):
        if not self._is_editable_image(obj) or not obj.file:
            return None
        request = self.context.get('request')
        if not request or not request.user or not request.user.is_authenticated:
            return None
        # The browser may refetch the same URL (reload, cache eviction, image
        # viewer), so this token survives more than one hit.
        token = DownloadToken.create_for(
            user=request.user, evidence=obj, ttl_seconds=3600, max_uses=200,
        )
        return f'/api/evidences/download/?token={token.token}'


class OwaspTestGuideMinimalSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwaspTestGuide
        fields = ['id', 'test_id', 'name', 'name_pt']
        read_only_fields = ['id']


class ActivityListSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    risk_display = serializers.CharField(source='get_risk_display', read_only=True, default=None)
    technique_name = serializers.SerializerMethodField()
    technique_mitre_id = serializers.CharField(source='technique.mitre_id', read_only=True, default=None)
    owasp_item_name = serializers.SerializerMethodField()
    owasp_item_owasp_id = serializers.CharField(source='owasp_item.owasp_id', read_only=True, default=None)
    owasp_test_guides = OwaspTestGuideMinimalSerializer(many=True, read_only=True)
    tactical_position_name = serializers.CharField(source='tactical_position.name', read_only=True, default=None)
    evidence_count = serializers.SerializerMethodField()
    detection_status = serializers.SerializerMethodField()
    response_status = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = [
            'id', 'name', 'description', 'start_datetime', 'end_datetime',
            'status', 'status_display', 'risk', 'risk_display',
            'tactical_position', 'tactical_position_name',
            'origin', 'destination',
            'technique', 'technique_name', 'technique_mitre_id',
            'owasp_item', 'owasp_item_name', 'owasp_item_owasp_id',
            'owasp_test_guides',
            'depends_on_activities', 'recommendation', 'display_order',
            'evidence_count', 'detection_status', 'response_status',
            'created', 'updated',
        ]
        read_only_fields = ['id', 'created', 'updated']

    def get_technique_name(self, obj):
        if obj.technique:
            lang = _context_lang(self.context)
            return localized_name(lang, obj.technique.name, obj.technique.name_pt)
        return None

    def get_owasp_item_name(self, obj):
        if obj.owasp_item:
            lang = _context_lang(self.context)
            return localized_name(lang, obj.owasp_item.name, obj.owasp_item.name_pt)
        return None

    def get_evidence_count(self, obj):
        return obj.evidences.filter(enabled=True).count()

    def get_detection_status(self, obj):
        if self.context.get('hide_blue_team'):
            return None
        det = DetectionLog.objects.filter(
            activity=obj, enabled=True, refuted=False,
        ).values_list('status', flat=True).first()
        return det  # None if no detection

    def get_response_status(self, obj):
        if self.context.get('hide_blue_team'):
            return None
        resp = ResponseLog.objects.filter(
            detection__activity=obj, detection__enabled=True,
            detection__refuted=False, enabled=True,
        ).values_list('status', flat=True).first()
        return resp  # None if no response


class ActivityDependencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Activity
        fields = ['id', 'name']
        read_only_fields = ['id', 'name']


class ActivityDetailSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    risk_display = serializers.CharField(source='get_risk_display', read_only=True, default=None)
    technique_name = serializers.SerializerMethodField()
    owasp_item_name = serializers.SerializerMethodField()
    owasp_test_guides = OwaspTestGuideMinimalSerializer(many=True, read_only=True)
    tactical_position_name = serializers.CharField(source='tactical_position.name', read_only=True, default=None)
    depends_on_activities = ActivityDependencySerializer(many=True, read_only=True)
    evidences = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = [
            'id', 'pentest', 'technique', 'technique_name',
            'owasp_item', 'owasp_item_name', 'owasp_test_guides',
            'name', 'description', 'start_datetime', 'end_datetime',
            'status', 'status_display', 'risk', 'risk_display',
            'tactical_position', 'tactical_position_name',
            'caveat_description', 'recommendation', 'display_order',
            'origin', 'destination', 'depends_on_activities',
            'evidences',
            'created', 'updated',
        ]
        read_only_fields = ['id', 'pentest', 'created', 'updated']

    def get_technique_name(self, obj):
        if obj.technique:
            lang = _context_lang(self.context)
            return localized_name(lang, obj.technique.name, obj.technique.name_pt)
        return None

    def get_owasp_item_name(self, obj):
        if obj.owasp_item:
            lang = _context_lang(self.context)
            return localized_name(lang, obj.owasp_item.name, obj.owasp_item.name_pt)
        return None

    def get_evidences(self, obj):
        qs = obj.evidences.filter(enabled=True)
        return ActivityEvidenceSerializer(qs, many=True, context=self.context).data


class ActivityCreateUpdateSerializer(serializers.ModelSerializer):
    origin = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    destination = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    owasp_test_guide_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, write_only=True,
    )
    depends_on_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, write_only=True,
    )

    class Meta:
        model = Activity
        fields = [
            'name', 'description', 'start_datetime', 'end_datetime',
            'status', 'risk', 'caveat_description', 'recommendation',
            'tactical_position', 'tactic', 'display_order',
            'origin', 'destination', 'technique', 'owasp_item',
            'owasp_test_guide_ids', 'depends_on_ids',
        ]
        extra_kwargs = {'tactic': {'required': False}}

    def validate(self, data):
        start = data.get('start_datetime', getattr(self.instance, 'start_datetime', None))
        end = data.get('end_datetime', getattr(self.instance, 'end_datetime', None))
        if start and end and end < start:
            raise serializers.ValidationError({
                'end_datetime': 'A data/hora de conclusao deve ser posterior a data/hora de inicio.'
            })

        status = data.get('status', getattr(self.instance, 'status', None))
        caveat = data.get('caveat_description', getattr(self.instance, 'caveat_description', ''))
        if status == 'caveat' and not caveat.strip():
            raise serializers.ValidationError({
                'caveat_description': 'Descricao das ressalvas e obrigatoria quando o status for "Executado com ressalvas".'
            })

        return data

    def _set_m2m(self, activity, validated_data):
        guide_ids = validated_data.pop('owasp_test_guide_ids', None)
        dep_ids = validated_data.pop('depends_on_ids', None)
        if guide_ids is not None:
            guides = OwaspTestGuide.objects.filter(id__in=guide_ids, enabled=True)
            activity.owasp_test_guides.set(guides)
        if dep_ids is not None:
            deps = Activity.objects.filter(id__in=dep_ids, enabled=True)
            activity.depends_on_activities.set(deps)

    def _ensure_tactic(self, validated_data, instance=None):
        """Default the scenario's phase to the technique's primary tactic (or
        the one named in the description) when it was not provided explicitly."""
        if 'tactic' in validated_data and validated_data['tactic'] is not None:
            return
        technique = validated_data.get(
            'technique', getattr(instance, 'technique', None))
        if technique is None:
            return
        description = validated_data.get(
            'description', getattr(instance, 'description', ''))
        resolved = resolve_tactic(technique, description)
        if resolved is not None:
            validated_data['tactic'] = resolved

    def create(self, validated_data):
        guide_ids = validated_data.pop('owasp_test_guide_ids', [])
        dep_ids = validated_data.pop('depends_on_ids', [])
        self._ensure_tactic(validated_data)
        activity = super().create(validated_data)
        self._set_m2m(activity, {'owasp_test_guide_ids': guide_ids, 'depends_on_ids': dep_ids})
        return activity

    def update(self, instance, validated_data):
        m2m_data = {
            'owasp_test_guide_ids': validated_data.pop('owasp_test_guide_ids', None),
            'depends_on_ids': validated_data.pop('depends_on_ids', None),
        }
        # Re-derive the phase when the technique changes and no tactic was given.
        if 'technique' in validated_data:
            self._ensure_tactic(validated_data, instance)
        activity = super().update(instance, validated_data)
        self._set_m2m(activity, m2m_data)
        return activity
