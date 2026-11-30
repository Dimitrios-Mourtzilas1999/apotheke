from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


class AccountAdapter(DefaultAccountAdapter):
    def save_user(self, request, user, form):
        # Add any custom user save logic here
        return super().save_user(request, user, form)


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        # Auto-link the social account to an existing user with the same email.
        if sociallogin.is_existing:
            return
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(email=sociallogin.user.email).first()
        if user:
            sociallogin.connect(request, user)
