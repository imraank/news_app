from rest_framework import permissions


class ArticlePermission(permissions.BasePermission):
    """Role-aware article access for the REST API."""

    def has_permission(self, request, view):
        """Allow article actions according to the user's role."""

        user = request.user
        if not user or not user.is_authenticated:
            return False
        if view.action in ['list', 'retrieve', 'subscribed']:
            return True
        if view.action == 'create':
            return user.is_journalist()
        if view.action == 'approve':
            return user.is_editor()
        return user.is_editor() or user.is_journalist()

    def has_object_permission(self, request, view, obj):
        """Allow object-level article access according to role and ownership."""

        user = request.user
        if view.action in ['retrieve']:
            return obj.approved or user.is_editor() or obj.author_id == user.id
        if view.action == 'approve':
            return user.is_editor()
        if request.method in permissions.SAFE_METHODS:
            return True
        if user.is_editor():
            return True
        return user.is_journalist() and obj.author_id == user.id


class NewsletterPermission(permissions.BasePermission):
    """Readers view newsletters; journalists and editors manage them."""

    def has_permission(self, request, view):
        """Allow newsletter list/detail to all users and writes to creators."""

        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return user.is_editor() or user.is_journalist()

    def has_object_permission(self, request, view, obj):
        """Allow newsletter edits to editors or the newsletter author."""

        user = request.user
        if request.method in permissions.SAFE_METHODS:
            return True
        return user.is_editor() or obj.author_id == user.id
