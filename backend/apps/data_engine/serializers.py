"""Serializers DRF para pipelines de datos y ejecuciones de calidad."""

from rest_framework import serializers

from apps.data_engine.models import DataPipeline, DataPipelineRun


class DataPipelineSerializer(serializers.ModelSerializer):
    """Serializer de lectura de pipelines declarativos."""

    class Meta:
        model = DataPipeline
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "rules_json",
            "quality_checks_json",
            "is_active",
            "created_at",
            "updated_at",
        ]


class DataPipelineCreateSerializer(serializers.Serializer):
    """Valida la creación de un pipeline declarativo de datos."""

    name = serializers.CharField(max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    rules_json = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
    )
    quality_checks_json = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
    )


class DataPipelineRunInputSerializer(serializers.Serializer):
    """Valida el lote de registros a procesar por el pipeline."""

    records = serializers.ListField(
        child=serializers.DictField(),
        min_length=1,
        max_length=200,
    )


class DataPipelineRunSerializer(serializers.ModelSerializer):
    """Serializer de historial de corridas y puntaje de calidad."""

    pipeline_name = serializers.CharField(source="pipeline.name", read_only=True)

    class Meta:
        model = DataPipelineRun
        fields = [
            "id",
            "pipeline_id",
            "pipeline_name",
            "records_in",
            "records_valid",
            "records_invalid",
            "quality_score",
            "summary_json",
            "created_at",
        ]
