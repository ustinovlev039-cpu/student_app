from urllib.parse import urlparse

from rest_framework import serializers


ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
}


def validate_youtube_url(value):
    """Разрешает пустое значение либо ссылку на поддерживаемый домен YouTube."""

    if not value:
        return

    hostname = urlparse(value).hostname
    if not hostname or hostname.lower() not in ALLOWED_YOUTUBE_HOSTS:
        raise serializers.ValidationError(
            "Разрешены только ссылки на youtube.com."
        )
