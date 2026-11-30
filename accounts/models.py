from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
import random


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    class Meta:
        db_table = "password_reset_otps"
        ordering = ["-created_at"]

    def __str__(self):
        return f"OTP for {self.user.username}"

    @classmethod
    def generate_otp(cls, user):
        cls.objects.filter(user=user, is_used=False).update(is_used=True)
        otp_code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        expires_at = timezone.now() + timedelta(minutes=10)
        return cls.objects.create(user=user, otp=otp_code, expires_at=expires_at)

    def is_valid(self):
        return not self.is_used and timezone.now() < self.expires_at
