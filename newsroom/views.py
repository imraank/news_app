from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import DetailView, ListView
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from newsroom.forms import ArticleForm, NewsletterForm, PublisherForm, RegistrationForm
from newsroom.models import ApprovedArticleLog, Article, Newsletter, Publisher, User
from newsroom.permissions import ArticlePermission, NewsletterPermission
from newsroom.serializers import (
    ApprovedArticleLogSerializer,
    ArticleSerializer,
    NewsletterSerializer,
    PublisherSerializer,
    UserSerializer,
)
from newsroom.services import approve_article


def subscribed_article_filter(user):
    """Build the query used to find a reader's subscribed articles."""

    return Q(publisher__in=user.publisher_subscriptions.all()) | Q(
        author__in=user.journalist_subscriptions.all()
    )


def can_manage_article(user, article):
    """Return whether a user can edit or delete the article."""

    return user.is_editor() or (user.is_journalist() and article.author_id == user.id)


def can_manage_newsletter(user, newsletter):
    """Return whether a user can edit or delete the newsletter."""

    return user.is_editor() or (user.is_journalist() and newsletter.author_id == user.id)


class ArticleListView(LoginRequiredMixin, ListView):
    """Role-aware article dashboard and article list."""

    model = Article
    template_name = 'newsroom/article_list.html'
    context_object_name = 'articles'

    def get_queryset(self):
        """Return articles visible to the signed-in user's role."""

        queryset = Article.objects.select_related('author', 'publisher')
        if self.request.user.is_editor():
            return queryset
        if self.request.user.is_journalist():
            return queryset.filter(Q(approved=True) | Q(author=self.request.user))
        return queryset.filter(approved=True)

    def get_context_data(self, **kwargs):
        """Add dashboard counts and actions for the signed-in user's role."""

        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.is_editor():
            context['dashboard_title'] = 'Editor dashboard'
            context['dashboard_summary'] = (
                'Review pending articles, manage approved content, and curate newsletters.'
            )
            context['dashboard_count_label'] = 'Articles awaiting approval'
            context['dashboard_count'] = Article.objects.filter(approved=False).count()
        elif user.is_journalist():
            context['dashboard_title'] = 'Journalist dashboard'
            context['dashboard_summary'] = (
                'Draft articles, track approval status, and build newsletters.'
            )
            context['dashboard_count_label'] = 'Your submitted articles'
            context['dashboard_count'] = Article.objects.filter(author=user).count()
        else:
            context['dashboard_title'] = 'Reader dashboard'
            context['dashboard_summary'] = (
                'Read approved stories and follow publishers or journalists.'
            )
            context['dashboard_count_label'] = 'Approved articles available'
            context['dashboard_count'] = Article.objects.filter(approved=True).count()
        return context


class ArticleDetailView(LoginRequiredMixin, DetailView):
    """Role-aware detail page for a single article."""

    model = Article
    template_name = 'newsroom/article_detail.html'
    context_object_name = 'article'

    def get_queryset(self):
        """Restrict article detail access to content visible to the user."""

        queryset = Article.objects.select_related('author', 'publisher')
        if self.request.user.is_editor():
            return queryset
        if self.request.user.is_journalist():
            return queryset.filter(Q(approved=True) | Q(author=self.request.user))
        return queryset.filter(approved=True)


class NewsletterListView(LoginRequiredMixin, ListView):
    """List newsletters available to signed-in users."""

    model = Newsletter
    template_name = 'newsroom/newsletter_list.html'
    context_object_name = 'newsletters'


class NewsletterDetailView(LoginRequiredMixin, DetailView):
    """Display one newsletter and its curated articles."""

    model = Newsletter
    template_name = 'newsroom/newsletter_detail.html'
    context_object_name = 'newsletter'


class EditorRequiredMixin(UserPassesTestMixin):
    """Mixin that allows access only to authenticated editors."""

    def test_func(self):
        """Return whether the current user is an editor."""

        return self.request.user.is_authenticated and self.request.user.is_editor()


def register(request):
    """Register a reader, journalist, or editor account and sign it in."""

    if request.user.is_authenticated:
        return redirect('article-list')

    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f'Welcome, {user.username}. Your {user.role} account is ready.')
        return redirect('article-list')
    return render(request, 'registration/register.html', {'form': form})


@login_required
def article_create(request):
    """Let journalists submit a new article for editor review."""

    if not request.user.is_journalist():
        messages.error(request, 'Only journalists can create articles.')
        return redirect('article-list')
    form = ArticleForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        article = form.save()
        messages.success(request, 'Article submitted for editor review.')
        return redirect(article)
    return render(request, 'newsroom/form.html', {'form': form, 'title': 'New article'})


@login_required
def article_update(request, pk):
    """Let editors edit any article and journalists edit their own articles."""

    article = get_object_or_404(Article, pk=pk)
    if not can_manage_article(request.user, article):
        messages.error(request, 'You can only edit articles you are allowed to manage.')
        return redirect('article-detail', pk=article.pk)

    form = ArticleForm(request.POST or None, instance=article, user=request.user)
    if request.method == 'POST' and form.is_valid():
        article = form.save()
        messages.success(request, 'Article updated.')
        return redirect(article)
    return render(
        request,
        'newsroom/form.html',
        {'form': form, 'title': 'Edit article'},
    )


@login_required
def article_delete(request, pk):
    """Let editors delete any article and journalists delete their own articles."""

    article = get_object_or_404(Article, pk=pk)
    if not can_manage_article(request.user, article):
        messages.error(request, 'You can only delete articles you are allowed to manage.')
        return redirect('article-detail', pk=article.pk)

    if request.method == 'POST':
        article.delete()
        messages.success(request, 'Article deleted.')
        return redirect('article-list')
    return render(
        request,
        'newsroom/confirm_delete.html',
        {'object': article, 'title': 'Delete article', 'cancel_url': article.get_absolute_url()},
    )


@login_required
def newsletter_create(request):
    """Let journalists and editors create a newsletter."""

    if not (request.user.is_journalist() or request.user.is_editor()):
        messages.error(request, 'Only journalists and editors can create newsletters.')
        return redirect('newsletter-list')
    form = NewsletterForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        newsletter = form.save()
        messages.success(request, 'Newsletter saved.')
        return redirect('newsletter-detail', pk=newsletter.pk)
    return render(
        request,
        'newsroom/form.html',
        {'form': form, 'title': 'New newsletter'},
    )


@login_required
def newsletter_update(request, pk):
    """Let editors edit any newsletter and journalists edit their own newsletters."""

    newsletter = get_object_or_404(Newsletter, pk=pk)
    if not can_manage_newsletter(request.user, newsletter):
        messages.error(request, 'You can only edit newsletters you are allowed to manage.')
        return redirect('newsletter-detail', pk=newsletter.pk)

    form = NewsletterForm(request.POST or None, instance=newsletter, user=request.user)
    if request.method == 'POST' and form.is_valid():
        newsletter = form.save()
        messages.success(request, 'Newsletter updated.')
        return redirect('newsletter-detail', pk=newsletter.pk)
    return render(
        request,
        'newsroom/form.html',
        {'form': form, 'title': 'Edit newsletter'},
    )


@login_required
def newsletter_delete(request, pk):
    """Let editors delete any newsletter and journalists delete their own newsletters."""

    newsletter = get_object_or_404(Newsletter, pk=pk)
    if not can_manage_newsletter(request.user, newsletter):
        messages.error(request, 'You can only delete newsletters you are allowed to manage.')
        return redirect('newsletter-detail', pk=newsletter.pk)

    if request.method == 'POST':
        newsletter.delete()
        messages.success(request, 'Newsletter deleted.')
        return redirect('newsletter-list')
    return render(
        request,
        'newsroom/confirm_delete.html',
        {
            'object': newsletter,
            'title': 'Delete newsletter',
            'cancel_url': request.META.get('HTTP_REFERER') or reverse('newsletter-list'),
        },
    )


@login_required
def publisher_create(request):
    """Let editors create publisher records and assign staff."""

    if not request.user.is_editor():
        messages.error(request, 'Only editors can create publishers.')
        return redirect('article-list')

    form = PublisherForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        publisher = form.save()
        messages.success(request, f'Publisher {publisher.name} created.')
        return redirect('article-list')
    return render(
        request,
        'newsroom/form.html',
        {'form': form, 'title': 'New publisher'},
    )


@login_required
def subscription_manage(request):
    """Let readers subscribe to publishers and journalists."""

    if not request.user.is_reader():
        messages.error(request, 'Only readers can manage subscriptions.')
        return redirect('article-list')

    publishers = Publisher.objects.all()
    journalists = User.objects.filter(role=User.Role.JOURNALIST)
    if request.method == 'POST':
        selected_publishers = publishers.filter(pk__in=request.POST.getlist('publishers'))
        selected_journalists = journalists.filter(pk__in=request.POST.getlist('journalists'))
        request.user.publisher_subscriptions.set(selected_publishers)
        request.user.journalist_subscriptions.set(selected_journalists)
        messages.success(request, 'Subscriptions updated.')
        return redirect('subscription-manage')

    return render(
        request,
        'newsroom/subscription_manage.html',
        {
            'publishers': publishers,
            'journalists': journalists,
        },
    )


@login_required
def article_review(request):
    """Show editors the queue of articles waiting for approval."""

    if not request.user.is_editor():
        messages.error(request, 'Only editors can review articles.')
        return redirect('article-list')
    articles = Article.objects.filter(approved=False).select_related('author', 'publisher')
    return render(request, 'newsroom/article_review.html', {'articles': articles})


@login_required
def article_approve(request, pk):
    """Let editors approve an article after confirmation."""

    if not request.user.is_editor():
        messages.error(request, 'Only editors can approve articles.')
        return redirect('article-list')
    article = get_object_or_404(Article, pk=pk)
    if request.method == 'POST':
        approve_article(article, request.user, request)
        messages.success(request, 'Article approved and shared with subscribers.')
        return redirect('article-review')
    return render(request, 'newsroom/article_confirm_approve.html', {'article': article})


class ArticleViewSet(viewsets.ModelViewSet):
    """REST API endpoint for role-aware article operations."""

    serializer_class = ArticleSerializer
    permission_classes = [ArticlePermission]

    def get_queryset(self):
        """Return API articles visible to the signed-in user's role."""

        queryset = Article.objects.select_related('author', 'publisher')
        user = self.request.user
        if self.action == 'list':
            return queryset.filter(approved=True)
        if user.is_editor():
            return queryset
        if user.is_journalist():
            return queryset.filter(Q(approved=True) | Q(author=user))
        return queryset.filter(approved=True)

    def perform_create(self, serializer):
        """Attach the current user as the article author."""

        serializer.save(author=self.request.user)

    @action(detail=False, methods=['get'], permission_classes=[IsAuthenticated])
    def subscribed(self, request):
        """Return approved articles matching a reader's subscriptions."""

        articles = Article.objects.filter(
            approved=True,
        ).filter(subscribed_article_filter(request.user))
        serializer = self.get_serializer(articles, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve the selected article and return the updated resource."""

        article = self.get_object()
        approve_article(article, request.user, request)
        serializer = self.get_serializer(article)
        return Response(serializer.data)


class NewsletterViewSet(viewsets.ModelViewSet):
    """REST API endpoint for newsletter listing and management."""

    queryset = Newsletter.objects.prefetch_related('articles').select_related('author')
    serializer_class = NewsletterSerializer
    permission_classes = [NewsletterPermission]

    def perform_create(self, serializer):
        """Attach the current user as the newsletter author."""

        serializer.save(author=self.request.user)


class PublisherViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only REST API endpoint for publishers."""

    queryset = Publisher.objects.all()
    serializer_class = PublisherSerializer
    permission_classes = [IsAuthenticated]


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only REST API endpoint for newsroom users."""

    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]


class ApprovedArticleLogAPIView(APIView):
    """Internal endpoint used to record approved article payloads."""

    permission_classes = [AllowAny]

    def post(self, request):
        """Validate and store an approved article log entry."""

        serializer = ApprovedArticleLogSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

# Create your views here.
