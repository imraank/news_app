from django.contrib.auth import views as auth_views
from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from newsroom import views


router = DefaultRouter()
router.register('articles', views.ArticleViewSet, basename='article-api')
router.register('newsletters', views.NewsletterViewSet, basename='newsletter-api')
router.register('publishers', views.PublisherViewSet, basename='publisher-api')
router.register('users', views.UserViewSet, basename='user-api')


urlpatterns = [
    path('', views.ArticleListView.as_view(), name='article-list'),
    path('articles/new/', views.article_create, name='article-create'),
    path('articles/<int:pk>/', views.ArticleDetailView.as_view(), name='article-detail'),
    path('articles/<int:pk>/edit/', views.article_update, name='article-update'),
    path('articles/<int:pk>/delete/', views.article_delete, name='article-delete'),
    path('newsletters/', views.NewsletterListView.as_view(), name='newsletter-list'),
    path(
        'newsletters/new/',
        views.newsletter_create,
        name='newsletter-create',
    ),
    path(
        'newsletters/<int:pk>/',
        views.NewsletterDetailView.as_view(),
        name='newsletter-detail',
    ),
    path('newsletters/<int:pk>/edit/', views.newsletter_update, name='newsletter-update'),
    path('newsletters/<int:pk>/delete/', views.newsletter_delete, name='newsletter-delete'),
    path('publishers/new/', views.publisher_create, name='publisher-create'),
    path('subscriptions/', views.subscription_manage, name='subscription-manage'),
    path('review/articles/', views.article_review, name='article-review'),
    path('review/articles/<int:pk>/approve/', views.article_approve, name='article-approve'),
    path(
        'login/',
        auth_views.LoginView.as_view(template_name='registration/login.html'),
        name='login',
    ),
    path('register/', views.register, name='register'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('api/login/', obtain_auth_token, name='api-login'),
    path('api/token/', obtain_auth_token, name='api-token'),
    path('api/approved/', views.ApprovedArticleLogAPIView.as_view(), name='api-approved'),
    path('api/', include(router.urls)),
]
