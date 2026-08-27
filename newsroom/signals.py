from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.mail import send_mail
from django.db.models.signals import post_migrate
from django.dispatch import Signal, receiver
import requests

from newsroom.models import User


article_approved = Signal()


ROLE_PERMISSION_MAP = {
    'Reader': [
        'view_article',
        'view_newsletter',
        'view_publisher',
    ],
    'Editor': [
        'view_article',
        'change_article',
        'delete_article',
        'view_newsletter',
        'change_newsletter',
        'delete_newsletter',
        'add_publisher',
        'view_publisher',
    ],
    'Journalist': [
        'add_article',
        'view_article',
        'change_article',
        'delete_article',
        'add_newsletter',
        'view_newsletter',
        'change_newsletter',
        'delete_newsletter',
        'view_publisher',
    ],
}


@receiver(post_migrate)
def create_role_groups(sender, **kwargs):
    """Create role groups and attach model permissions after migrations."""

    if sender.name != 'newsroom':
        return

    for group_name, codenames in ROLE_PERMISSION_MAP.items():
        group, _created = Group.objects.get_or_create(name=group_name)
        permissions = Permission.objects.filter(codename__in=codenames)
        group.permissions.set(permissions)


@receiver(article_approved)
def publish_approved_article(sender, article, request=None, **kwargs):
    """Email subscribers and log approval to the internal REST endpoint."""

    recipients = _subscriber_emails(article)
    if recipients:
        send_mail(
            subject=f'New approved article: {article.title}',
            message=article.content,
            from_email='newsroom@example.com',
            recipient_list=recipients,
            fail_silently=True,
        )

    payload = {
        'article': article.pk,
        'title': article.title,
        'author': str(article.author),
        'publisher': article.publisher.name if article.publisher else '',
    }
    try:
        requests.post(
            f'{settings.INTERNAL_API_BASE_URL}/api/approved/',
            json=payload,
            timeout=5,
        )
    except requests.RequestException:
        pass


def _subscriber_emails(article):
    """Return unique subscriber email addresses for an approved article."""

    publisher_subscribers = User.objects.none()
    if article.publisher_id:
        publisher_subscribers = article.publisher.subscribers.all()

    journalist_subscribers = article.author.reader_subscribers.all()
    subscribers = (
        publisher_subscribers | journalist_subscribers
    ).filter(email__isnull=False).exclude(email='')
    return list(subscribers.distinct().values_list('email', flat=True))
