from django.conf import settings
from django.contrib.auth.models import AbstractUser, Group
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse


class User(AbstractUser):
    """Application user with an explicit role used to assign group access."""

    class Role(models.TextChoices):
        """Supported account roles for permissions and dashboards."""

        READER = 'reader', 'Reader'
        EDITOR = 'editor', 'Editor'
        JOURNALIST = 'journalist', 'Journalist'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.READER,
    )
    publisher_subscriptions = models.ManyToManyField(
        'Publisher',
        blank=True,
        related_name='subscribers',
    )
    journalist_subscriptions = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='reader_subscribers',
        symmetrical=False,
        limit_choices_to={'role': Role.JOURNALIST},
    )

    def is_reader(self):
        """Return whether the user has the reader role."""

        return self.role == self.Role.READER

    def is_editor(self):
        """Return whether the user has the editor role."""

        return self.role == self.Role.EDITOR

    def is_journalist(self):
        """Return whether the user has the journalist role."""

        return self.role == self.Role.JOURNALIST

    def save(self, *args, **kwargs):
        """Save the user and keep their Django group aligned to their role."""

        super().save(*args, **kwargs)
        group, _created = Group.objects.get_or_create(name=self.role.title())
        self.groups.set([group])
        if not self.is_reader():
            self.publisher_subscriptions.clear()
            self.journalist_subscriptions.clear()

    def __str__(self):
        """Return the display name for admin, templates, and APIs."""

        return self.get_full_name() or self.username


class Publisher(models.Model):
    """Curated publication that can employ multiple editors and journalists."""

    name = models.CharField(max_length=160, unique=True)
    description = models.TextField(blank=True)
    editors = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='edited_publishers',
        limit_choices_to={'role': User.Role.EDITOR},
    )
    journalists = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='publisher_affiliations',
        limit_choices_to={'role': User.Role.JOURNALIST},
    )

    class Meta:
        """Default publisher ordering."""

        ordering = ['name']

    def __str__(self):
        """Return the publisher name."""

        return self.name


class Article(models.Model):
    """Article written by a journalist, optionally for a publisher."""

    title = models.CharField(max_length=220)
    content = models.TextField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='articles',
        limit_choices_to={'role': User.Role.JOURNALIST},
    )
    publisher = models.ForeignKey(
        Publisher,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='articles',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_articles',
        limit_choices_to={'role': User.Role.EDITOR},
    )

    class Meta:
        """Default article ordering."""

        ordering = ['-created_at']

    def clean(self):
        """Validate author role and publisher affiliation rules."""

        if self.author_id and not self.author.is_journalist():
            raise ValidationError('Article authors must have the journalist role.')
        if self.publisher_id and self.author_id:
            is_affiliated = self.publisher.journalists.filter(pk=self.author_id).exists()
            if not is_affiliated:
                raise ValidationError(
                    'Publisher articles must be written by affiliated journalists.'
                )

    def get_absolute_url(self):
        """Return the canonical web detail URL for the article."""

        return reverse('article-detail', kwargs={'pk': self.pk})

    def __str__(self):
        """Return the article title."""

        return self.title


class Newsletter(models.Model):
    """Curated collection of approved articles."""

    title = models.CharField(max_length=220)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='newsletters',
        limit_choices_to={'role__in': [User.Role.JOURNALIST, User.Role.EDITOR]},
    )
    articles = models.ManyToManyField(Article, blank=True, related_name='newsletters')

    class Meta:
        """Default newsletter ordering."""

        ordering = ['-created_at']

    def clean(self):
        """Prevent reader accounts from creating newsletters."""

        if self.author_id and self.author.is_reader():
            raise ValidationError('Readers cannot create newsletters.')

    def __str__(self):
        """Return the newsletter title."""

        return self.title


class ApprovedArticleLog(models.Model):
    """Internal API log of article approval payloads."""

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name='approval_logs',
    )
    title = models.CharField(max_length=220)
    author = models.CharField(max_length=160)
    publisher = models.CharField(max_length=160, blank=True)
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Default approval log ordering."""

        ordering = ['-logged_at']

    def __str__(self):
        """Return a readable approval log label."""

        return f'Approved: {self.title}'

# Create your models here.
