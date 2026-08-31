from unittest.mock import patch

from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from newsroom.models import Article, Newsletter, Publisher, User
from newsroom.services import approve_article


class NewsApiTests(APITestCase):
    """Exercise API role permissions and approval workflows."""

    def setUp(self):
        """Create reusable users, publisher relationships, and articles."""

        self.reader = User.objects.create_user(
            username='reader',
            password='password',
            email='reader@example.com',
            role=User.Role.READER,
        )
        self.other_reader = User.objects.create_user(
            username='other_reader',
            password='password',
            role=User.Role.READER,
        )
        self.editor = User.objects.create_user(
            username='editor',
            password='password',
            role=User.Role.EDITOR,
        )
        self.journalist = User.objects.create_user(
            username='journalist',
            password='password',
            email='journalist@example.com',
            role=User.Role.JOURNALIST,
        )
        self.other_journalist = User.objects.create_user(
            username='other_journalist',
            password='password',
            role=User.Role.JOURNALIST,
        )
        self.publisher = Publisher.objects.create(
            name='Daily Ledger',
            description='Business and civic reporting.',
        )
        self.publisher.journalists.add(self.journalist)
        self.publisher.editors.add(self.editor)
        self.reader.publisher_subscriptions.add(self.publisher)
        self.reader.journalist_subscriptions.add(self.journalist)

        self.publisher_article = Article.objects.create(
            title='Publisher story',
            content='A published article from a curated publication.',
            author=self.journalist,
            publisher=self.publisher,
            approved=True,
            approved_by=self.editor,
        )
        self.independent_article = Article.objects.create(
            title='Independent story',
            content='An independently published article.',
            author=self.journalist,
            approved=True,
            approved_by=self.editor,
        )
        self.unsubscribed_article = Article.objects.create(
            title='Different journalist',
            content='An approved article from another journalist.',
            author=self.other_journalist,
            approved=True,
            approved_by=self.editor,
        )
        self.pending_article = Article.objects.create(
            title='Pending story',
            content='This story still needs approval.',
            author=self.journalist,
            publisher=self.publisher,
        )

    def authenticate(self, user):
        """Authenticate the API client with a DRF token for the user."""

        token, _created = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_token_login_returns_token(self):
        """API login returns a token for valid credentials."""

        response = self.client.post(
            reverse('api-login'),
            {'username': 'reader', 'password': 'password'},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)

    def test_unauthenticated_api_access_fails(self):
        """Anonymous users cannot access protected API endpoints."""

        response = self.client.get('/api/articles/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_reader_gets_only_subscribed_articles(self):
        """Readers can list approved articles matching subscriptions."""

        self.authenticate(self.reader)
        response = self.client.get('/api/articles/subscribed/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = {article['title'] for article in response.data}
        self.assertEqual(titles, {'Publisher story', 'Independent story'})

    def test_article_list_returns_only_approved_articles(self):
        """The API article list follows the brief by returning approved articles."""

        self.authenticate(self.editor)
        response = self.client.get('/api/articles/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = {article['title'] for article in response.data}
        self.assertIn('Publisher story', titles)
        self.assertNotIn('Pending story', titles)

    def test_reader_cannot_create_article(self):
        """Readers cannot create articles through the API."""

        self.authenticate(self.reader)
        response = self.client.post(
            '/api/articles/',
            {'title': 'Nope', 'content': 'Readers cannot post.'},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_journalist_can_create_article(self):
        """Journalists can create unapproved articles through the API."""

        self.authenticate(self.journalist)
        response = self.client.post(
            '/api/articles/',
            {
                'title': 'Fresh pitch',
                'content': 'A journalist-created article.',
                'publisher': self.publisher.pk,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        article = Article.objects.get(title='Fresh pitch')
        self.assertEqual(article.author, self.journalist)
        self.assertFalse(article.approved)

    def test_journalist_cannot_update_another_journalists_article(self):
        """Journalists cannot edit articles written by someone else."""

        self.authenticate(self.journalist)
        response = self.client.patch(
            f'/api/articles/{self.unsubscribed_article.pk}/',
            {'title': 'Changed'},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @patch('newsroom.signals.requests.post')
    @patch('newsroom.signals.send_mail')
    def test_editor_can_approve_article_and_signal_runs(self, mock_mail, mock_post):
        """Editors can approve articles and trigger notification side effects."""

        self.authenticate(self.editor)
        response = self.client.post(f'/api/articles/{self.pending_article.pk}/approve/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.pending_article.refresh_from_db()
        self.assertTrue(self.pending_article.approved)
        mock_mail.assert_called_once()
        mock_post.assert_called_once()

    def test_editor_can_delete_article(self):
        """Editors can delete articles through the API."""

        self.authenticate(self.editor)
        response = self.client.delete(f'/api/articles/{self.pending_article.pk}/')

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Article.objects.filter(pk=self.pending_article.pk).exists())

    def test_newsletter_can_reference_approved_articles(self):
        """Journalists can create newsletters with approved articles."""

        self.authenticate(self.journalist)
        response = self.client.post(
            '/api/newsletters/',
            {
                'title': 'Weekly Briefing',
                'description': 'A curated collection.',
                'articles': [self.publisher_article.pk, self.independent_article.pk],
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        newsletter = Newsletter.objects.get(title='Weekly Briefing')
        self.assertEqual(newsletter.articles.count(), 2)
        self.assertEqual(newsletter.author, self.journalist)

    @patch('newsroom.signals.requests.post')
    @patch('newsroom.signals.send_mail')
    def test_approval_service_sends_email_to_subscribers(self, mock_mail, mock_post):
        """Approval notifications are sent to publisher and journalist subscribers."""

        approve_article(self.pending_article, self.editor)

        mock_mail.assert_called_once()
        recipients = mock_mail.call_args.kwargs['recipient_list']
        self.assertEqual(recipients, ['reader@example.com'])
        self.assertTrue(mock_post.called)


class RegistrationViewTests(APITestCase):
    """Exercise public registration and role-specific dashboard access."""

    def register_user(self, role):
        """Submit the registration form for a single newsroom role."""

        return self.client.post(
            reverse('register'),
            {
                'username': f'{role}_signup',
                'email': f'{role}@example.com',
                'first_name': role.title(),
                'last_name': 'Tester',
                'role': role,
                'password1': 'Str0ngNewsPass123!',
                'password2': 'Str0ngNewsPass123!',
            },
            follow=True,
        )

    def assert_registered_role(self, role, group_name, dashboard_title):
        """Assert signup creates, logs in, and routes a user by role."""

        response = self.register_user(role)
        user = User.objects.get(username=f'{role}_signup')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(user.role, role)
        self.assertTrue(Group.objects.get(name=group_name).user_set.filter(pk=user.pk).exists())
        self.assertContains(response, dashboard_title)

    def test_reader_registration_shows_reader_dashboard(self):
        """Readers can register and see reader-only dashboard actions."""

        self.assert_registered_role(User.Role.READER, 'Reader', 'Reader dashboard')
        response = self.client.get(reverse('article-list'))

        self.assertContains(response, 'Browse Newsletters')
        self.assertNotContains(response, 'New Article')
        self.assertNotContains(response, 'Review Articles')

    def test_journalist_registration_shows_journalist_dashboard(self):
        """Journalists can register and see article creation actions."""

        self.assert_registered_role(
            User.Role.JOURNALIST,
            'Journalist',
            'Journalist dashboard',
        )
        response = self.client.get(reverse('article-list'))

        self.assertContains(response, 'New Article')
        self.assertContains(response, 'New Newsletter')
        self.assertNotContains(response, 'Review Articles')

    def test_editor_registration_shows_editor_dashboard(self):
        """Editors can register and see review actions."""

        self.assert_registered_role(User.Role.EDITOR, 'Editor', 'Editor dashboard')
        response = self.client.get(reverse('article-list'))

        self.assertContains(response, 'Review Articles')
        self.assertContains(response, 'New Newsletter')
        self.assertNotContains(response, 'New Article')

    def test_role_groups_have_required_permissions(self):
        """Role groups are created with permissions required by the brief."""

        expected_permissions = {
            'Reader': {'view_article', 'view_newsletter'},
            'Editor': {
                'view_article',
                'change_article',
                'delete_article',
                'view_newsletter',
                'change_newsletter',
                'delete_newsletter',
            },
            'Journalist': {
                'add_article',
                'view_article',
                'change_article',
                'delete_article',
                'add_newsletter',
                'view_newsletter',
                'change_newsletter',
                'delete_newsletter',
            },
        }

        for group_name, codenames in expected_permissions.items():
            group = Group.objects.get(name=group_name)
            actual_codenames = set(group.permissions.values_list('codename', flat=True))
            self.assertTrue(codenames.issubset(actual_codenames))


class WebWorkflowTests(APITestCase):
    """Exercise role-specific web management workflows."""

    def setUp(self):
        """Create users and content used by web workflow tests."""

        self.reader = User.objects.create_user(
            username='reader_web',
            password='password',
            email='reader_web@example.com',
            role=User.Role.READER,
        )
        self.editor = User.objects.create_user(
            username='editor_web',
            password='password',
            role=User.Role.EDITOR,
        )
        self.journalist = User.objects.create_user(
            username='journalist_web',
            password='password',
            role=User.Role.JOURNALIST,
        )
        self.other_journalist = User.objects.create_user(
            username='other_journalist_web',
            password='password',
            role=User.Role.JOURNALIST,
        )
        self.publisher = Publisher.objects.create(name='Metro News')
        self.publisher.journalists.add(self.journalist)

        self.article = Article.objects.create(
            title='Original article',
            content='Original content.',
            author=self.journalist,
            publisher=self.publisher,
            approved=True,
            approved_by=self.editor,
        )
        self.other_article = Article.objects.create(
            title='Other article',
            content='Other content.',
            author=self.other_journalist,
            approved=True,
            approved_by=self.editor,
        )
        self.newsletter = Newsletter.objects.create(
            title='Original newsletter',
            description='Original newsletter description.',
            author=self.journalist,
        )
        self.newsletter.articles.add(self.article)

    def test_journalist_can_edit_and_delete_own_article(self):
        """Journalists can manage articles they created."""

        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse('article-update', kwargs={'pk': self.article.pk}),
            {
                'title': 'Updated article',
                'content': 'Updated content.',
                'publisher': self.publisher.pk,
            },
        )
        self.assertRedirects(response, reverse('article-detail', kwargs={'pk': self.article.pk}))

        self.article.refresh_from_db()
        self.assertEqual(self.article.title, 'Updated article')

        response = self.client.post(reverse('article-delete', kwargs={'pk': self.article.pk}))
        self.assertRedirects(response, reverse('article-list'))
        self.assertFalse(Article.objects.filter(pk=self.article.pk).exists())

    def test_journalist_can_get_and_create_article(self):
        """Journalists can open and submit the article creation form."""

        self.client.force_login(self.journalist)

        response = self.client.get(reverse('article-create'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, 'New article')
        self.assertContains(response, 'name="title"')
        self.assertContains(response, 'name="content"')
        self.assertContains(response, 'name="publisher"')

        response = self.client.post(
            reverse('article-create'),
            {
                'title': 'Created from web',
                'content': 'A journalist submitted this through the browser.',
                'publisher': self.publisher.pk,
            },
        )

        article = Article.objects.get(title='Created from web')
        self.assertRedirects(response, reverse('article-detail', kwargs={'pk': article.pk}))
        self.assertEqual(article.author, self.journalist)
        self.assertEqual(article.publisher, self.publisher)
        self.assertFalse(article.approved)

    def test_reader_cannot_open_article_create_form(self):
        """Readers are redirected away from article creation."""

        self.client.force_login(self.reader)

        response = self.client.get(reverse('article-create'))

        self.assertRedirects(response, reverse('article-list'))
        self.assertFalse(Article.objects.filter(title='Created from web').exists())

    def test_journalist_cannot_manage_another_journalists_article(self):
        """Journalists cannot manage articles created by another journalist."""

        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse('article-update', kwargs={'pk': self.other_article.pk}),
            {'title': 'Blocked', 'content': 'Blocked.'},
        )
        self.assertRedirects(
            response,
            reverse('article-detail', kwargs={'pk': self.other_article.pk}),
        )

        self.other_article.refresh_from_db()
        self.assertEqual(self.other_article.title, 'Other article')

    def test_journalist_can_get_and_create_newsletter(self):
        """Journalists can open and submit the newsletter creation form."""

        self.client.force_login(self.journalist)

        response = self.client.get(reverse('newsletter-create'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, 'New newsletter')
        self.assertContains(response, 'name="title"')
        self.assertContains(response, 'name="description"')
        self.assertContains(response, 'name="articles"')

        response = self.client.post(
            reverse('newsletter-create'),
            {
                'title': 'Web newsletter',
                'description': 'Created through the browser.',
                'articles': [self.article.pk],
            },
        )

        newsletter = Newsletter.objects.get(title='Web newsletter')
        self.assertRedirects(
            response,
            reverse('newsletter-detail', kwargs={'pk': newsletter.pk}),
        )
        self.assertEqual(newsletter.author, self.journalist)
        self.assertEqual(list(newsletter.articles.all()), [self.article])

    def test_editor_can_edit_and_delete_any_newsletter(self):
        """Editors can manage newsletters regardless of author."""

        self.client.force_login(self.editor)
        response = self.client.post(
            reverse('newsletter-update', kwargs={'pk': self.newsletter.pk}),
            {
                'title': 'Editor update',
                'description': 'Updated by an editor.',
                'articles': [self.article.pk],
            },
        )
        self.assertRedirects(
            response,
            reverse('newsletter-detail', kwargs={'pk': self.newsletter.pk}),
        )

        self.newsletter.refresh_from_db()
        self.assertEqual(self.newsletter.title, 'Editor update')

        response = self.client.post(
            reverse('newsletter-delete', kwargs={'pk': self.newsletter.pk}),
        )
        self.assertRedirects(response, reverse('newsletter-list'))
        self.assertFalse(Newsletter.objects.filter(pk=self.newsletter.pk).exists())

    def test_editor_can_create_publisher_from_dashboard(self):
        """Editors can create publishers and assign journalists."""

        self.client.force_login(self.editor)
        dashboard = self.client.get(reverse('article-list'))
        self.assertContains(dashboard, 'New Publisher')

        response = self.client.post(
            reverse('publisher-create'),
            {
                'name': 'City Desk',
                'description': 'Local reporting.',
                'editors': [self.editor.pk],
                'journalists': [self.journalist.pk],
            },
        )
        self.assertRedirects(response, reverse('article-list'))

        publisher = Publisher.objects.get(name='City Desk')
        self.assertTrue(publisher.editors.filter(pk=self.editor.pk).exists())
        self.assertTrue(publisher.journalists.filter(pk=self.journalist.pk).exists())

    @patch('newsroom.signals.requests.post')
    @patch('newsroom.signals.send_mail')
    def test_editor_can_review_and_approve_article(self, mock_mail, mock_post):
        """Editors can review pending articles and approve them from the web UI."""

        pending = Article.objects.create(
            title='Needs review',
            content='Pending browser approval.',
            author=self.journalist,
            publisher=self.publisher,
        )
        self.client.force_login(self.editor)

        response = self.client.get(reverse('article-review'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, pending.title)

        response = self.client.post(reverse('article-approve', kwargs={'pk': pending.pk}))

        self.assertRedirects(response, reverse('article-review'))
        pending.refresh_from_db()
        self.assertTrue(pending.approved)
        self.assertEqual(pending.approved_by, self.editor)
        mock_mail.assert_not_called()
        mock_post.assert_called_once()

    def test_reader_can_subscribe_to_publisher_and_journalist(self):
        """Readers can manage publisher and journalist subscriptions."""

        self.client.force_login(self.reader)
        dashboard = self.client.get(reverse('article-list'))
        self.assertContains(dashboard, 'Manage Subscriptions')

        response = self.client.post(
            reverse('subscription-manage'),
            {
                'publishers': [self.publisher.pk],
                'journalists': [self.journalist.pk],
            },
        )
        self.assertRedirects(response, reverse('subscription-manage'))

        self.assertTrue(
            self.reader.publisher_subscriptions.filter(pk=self.publisher.pk).exists()
        )
        self.assertTrue(
            self.reader.journalist_subscriptions.filter(pk=self.journalist.pk).exists()
        )

# Create your tests here.
