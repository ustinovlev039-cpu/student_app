from rest_framework.permissions import BasePermission


MODERATOR_GROUP_NAME = "Модераторы"


def is_moderator(user):
    return (
        user.is_authenticated
        and user.groups.filter(name=MODERATOR_GROUP_NAME).exists()
    )


class IsNotModerator(BasePermission):
    """Запрещает модераторам создание и удаление материалов."""

    message = "Модераторы не могут создавать или удалять курсы и уроки."

    def has_permission(self, request, view):
        return request.user.is_authenticated and not is_moderator(request.user)


class IsOwner(BasePermission):
    """Разрешает действие только владельцу объекта."""

    message = "Действие доступно только владельцу объекта."

    def has_object_permission(self, request, view, obj):
        return obj.owner_id == request.user.id


class IsOwnerOrModerator(BasePermission):
    """Разрешает действие владельцу объекта либо модератору."""

    message = "Действие доступно только владельцу объекта или модератору."

    def has_object_permission(self, request, view, obj):
        return obj.owner_id == request.user.id or is_moderator(request.user)
