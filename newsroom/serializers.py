from rest_framework import serializers

from newsroom.models import ApprovedArticleLog, Article, Newsletter, Publisher, User


class UserSerializer(serializers.ModelSerializer):
    """Serialize newsroom users for read-only API views."""

    class Meta:
        """User fields exposed by the API."""

        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role']


class PublisherSerializer(serializers.ModelSerializer):
    """Serialize publishers for read-only API views."""

    class Meta:
        """Publisher fields exposed by the API."""

        model = Publisher
        fields = ['id', 'name', 'description']


class ArticleSerializer(serializers.ModelSerializer):
    """Serialize articles and enforce role-affiliation rules."""

    author_name = serializers.CharField(source='author.username', read_only=True)
    publisher_name = serializers.CharField(source='publisher.name', read_only=True)

    class Meta:
        """Article fields and read-only workflow fields exposed by the API."""

        model = Article
        fields = [
            'id',
            'title',
            'content',
            'author',
            'author_name',
            'publisher',
            'publisher_name',
            'created_at',
            'approved',
            'approved_at',
            'approved_by',
        ]
        read_only_fields = [
            'author',
            'created_at',
            'approved',
            'approved_at',
            'approved_by',
        ]

    def validate_author(self, author):
        """Ensure API-provided article authors are journalists."""

        if not author.is_journalist():
            raise serializers.ValidationError('Author must be a journalist.')
        return author

    def validate(self, attrs):
        """Ensure publisher articles are written by affiliated journalists."""

        publisher = attrs.get('publisher') or getattr(self.instance, 'publisher', None)
        request = self.context.get('request')
        author = attrs.get('author') or getattr(self.instance, 'author', None)
        if request and request.user.is_authenticated and not self.instance:
            author = request.user
        if publisher and author and not publisher.journalists.filter(pk=author.pk).exists():
            raise serializers.ValidationError(
                'Author must be affiliated with the selected publisher.'
            )
        return attrs


class NewsletterSerializer(serializers.ModelSerializer):
    """Serialize newsletters and their approved article selections."""

    author_name = serializers.CharField(source='author.username', read_only=True)

    class Meta:
        """Newsletter fields exposed by the API."""

        model = Newsletter
        fields = [
            'id',
            'title',
            'description',
            'created_at',
            'author',
            'author_name',
            'articles',
        ]
        read_only_fields = ['author', 'created_at']


class ApprovedArticleLogSerializer(serializers.ModelSerializer):
    """Serialize internal approved-article log entries."""

    class Meta:
        """Approval log fields accepted and returned by the API."""

        model = ApprovedArticleLog
        fields = ['id', 'article', 'title', 'author', 'publisher', 'logged_at']
        read_only_fields = ['logged_at']
