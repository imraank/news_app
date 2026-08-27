from django import forms
from django.contrib.auth.forms import UserCreationForm

from newsroom.models import Article, Newsletter, Publisher, User


class RegistrationForm(UserCreationForm):
    """Create a user account with the newsroom role selected at signup."""

    class Meta:
        """Fields exposed on the public registration page."""

        model = User
        fields = [
            'username',
            'email',
            'first_name',
            'last_name',
            'role',
            'password1',
            'password2',
        ]

    def save(self, commit=True):
        """Persist a new user with the chosen role and normalized email."""

        user = super().save(commit=False)
        user.email = self.cleaned_data.get('email', '').strip()
        user.role = self.cleaned_data['role']
        if commit:
            user.save()
        return user


class ArticleForm(forms.ModelForm):
    """Form for journalists to submit articles for editor approval."""

    class Meta:
        """Article fields journalists can provide in the web UI."""

        model = Article
        fields = ['title', 'content', 'publisher']

    def __init__(self, *args, user=None, **kwargs):
        """Limit publisher choices to the journalist's affiliations."""

        super().__init__(*args, **kwargs)
        self.user = user
        if user and user.is_journalist():
            self.fields['publisher'].queryset = user.publisher_affiliations.all()

    def save(self, commit=True):
        """Attach the current journalist before validating and saving."""

        article = super().save(commit=False)
        if self.user and not article.author_id:
            article.author = self.user
        article.full_clean()
        if commit:
            article.save()
        return article


class PublisherForm(forms.ModelForm):
    """Form for editors to create publishers and assign newsroom staff."""

    class Meta:
        """Publisher fields available to editors in the web UI."""

        model = Publisher
        fields = ['name', 'description', 'editors', 'journalists']
        widgets = {
            'editors': forms.CheckboxSelectMultiple,
            'journalists': forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, user=None, **kwargs):
        """Limit staff choices to eligible editor and journalist accounts."""

        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['editors'].queryset = User.objects.filter(role=User.Role.EDITOR)
        self.fields['journalists'].queryset = User.objects.filter(role=User.Role.JOURNALIST)

    def save(self, commit=True):
        """Persist a publisher and keep the creating editor attached."""

        publisher = super().save(commit=False)
        if commit:
            publisher.save()
            self.save_m2m()
            if self.user and self.user.is_editor():
                publisher.editors.add(self.user)
        return publisher


class NewsletterForm(forms.ModelForm):
    """Form for journalists and editors to curate newsletters."""

    class Meta:
        """Newsletter fields available in the web UI."""

        model = Newsletter
        fields = ['title', 'description', 'articles']
        widgets = {
            'articles': forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, user=None, **kwargs):
        """Show only approved articles as newsletter candidates."""

        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['articles'].queryset = Article.objects.filter(approved=True)

    def save(self, commit=True):
        """Attach the current creator before validating and saving."""

        newsletter = super().save(commit=False)
        if self.user and not newsletter.author_id:
            newsletter.author = self.user
        newsletter.full_clean()
        if commit:
            newsletter.save()
            self.save_m2m()
        return newsletter
