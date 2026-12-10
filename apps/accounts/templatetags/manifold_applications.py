from django import template

from apps.accounts.admin_sso import applications_for

register = template.Library()


@register.simple_tag
def manifold_applications(user):
    return applications_for(user)
