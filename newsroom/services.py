from django.utils import timezone

from newsroom.signals import article_approved


def approve_article(article, editor, request=None):
    """Approve an article once and notify subscribers through the signal."""

    was_approved = article.approved
    article.approved = True
    article.approved_at = timezone.now()
    article.approved_by = editor
    article.full_clean()
    article.save()

    if not was_approved:
        article_approved.send(
            sender=article.__class__,
            article=article,
            request=request,
        )
    return article
