from django.db import models


class UpstoxToken(models.Model):
    access_token = models.CharField(max_length=1024, null=True, blank=True)
    refresh_token = models.CharField(max_length=1024, null=True, blank=True)
    expires_in = models.IntegerField(null=True, blank=True)
    token_type = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    

    def __str__(self):
        return f"UpstoxToken(id={self.id}, created_at={self.created_at})"
