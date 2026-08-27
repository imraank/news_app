"""Admin registrations and model-admin customizations for newsroom data."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from newsroom.models import ApprovedArticleLog, Article, Newsletter, Publisher, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """Admin configuration for users with newsroom roles and subscriptions."""

    fieldsets = UserAdmin.fieldsets + (
        ('Newsroom role', {'fields': ('role',)}),
        (
            'Reader subscriptions',
            {'fields': ('publisher_subscriptions', 'journalist_subscriptions')},
        ),
    )
    filter_horizontal = UserAdmin.filter_horizontal + (
        'publisher_subscriptions',
        'journalist_subscriptions',
    )
    list_display = ['username', 'email', 'role', 'is_staff']
    list_filter = UserAdmin.list_filter + ('role',)


@admin.register(Publisher)
class PublisherAdmin(admin.ModelAdmin):
    """Admin configuration for publisher membership management."""

    list_display = ['name']
    search_fields = ['name']
    filter_horizontal = ['editors', 'journalists']


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    """Admin configuration for article review and lookup."""

    list_display = ['title', 'author', 'publisher', 'approved', 'created_at']
    list_filter = ['approved', 'publisher', 'created_at']
    search_fields = ['title', 'content', 'author__username']
    autocomplete_fields = ['author', 'publisher', 'approved_by']


@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    """Admin configuration for newsletter curation."""

    list_display = ['title', 'author', 'created_at']
    search_fields = ['title', 'description']
    filter_horizontal = ['articles']


@admin.register(ApprovedArticleLog)
class ApprovedArticleLogAdmin(admin.ModelAdmin):
    """Admin configuration for read-only approval log inspection."""

    list_display = ['title', 'author', 'publisher', 'logged_at']
    readonly_fields = ['article', 'title', 'author', 'publisher', 'logged_at']

# Register your models here.
