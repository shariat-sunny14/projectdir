from django.conf import settings
from django.db import models

from module_setup.models import feature_list


class replica_feature(models.Model):
    """Kon feature "Replica Access" tab e dekhabe (main feature_list e kono column add na kore)."""
    feature_id = models.OneToOneField(feature_list, on_delete=models.CASCADE,
                                      related_name='feature_id2replica_flag')
    ss_created_on = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.feature_id_id)


class replica_access(models.Model):
    """User Access er "Replica Access" tab theke deya access.
    Replica login e dhukle user shudhu ei feature gulo pay."""
    user_id = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='user_id2replica_access')
    feature_id = models.ForeignKey(feature_list, on_delete=models.CASCADE,
                                   related_name='feature_id2replica_access')
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='ss_creator2replica_access', editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user_id', 'feature_id')

    def __str__(self):
        return f'{self.user_id_id} - {self.feature_id_id}'
