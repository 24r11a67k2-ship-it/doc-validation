from rest_framework import authentication, exceptions, permissions

from .models import AuthToken, RoleChoices, UserProfile


class TokenOrSessionAuthentication(authentication.BaseAuthentication):
    """
    Accepts Authorization: Bearer <token> or Token <token> headers,
    falling back to Django session auth.
    """

    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "").strip()
        if header:
            parts = header.split()
            if len(parts) == 2 and parts[0].lower() in ("bearer", "token"):
                token_key = parts[1].strip()
                token = AuthToken.objects.select_related("user").filter(key=token_key).first()
                if not token or not token.user.is_active:
                    raise exceptions.AuthenticationFailed("Invalid or expired authentication token.")
                return (token.user, token)
            raise exceptions.AuthenticationFailed("Malformed Authorization header.")

        # Session fallback (no CSRF failure for GET/HEAD/OPTIONS)
        user = getattr(request._request, "user", None)
        if user and user.is_authenticated:
            return (user, None)
        return None


def get_user_role(user) -> str:
    if not user or not user.is_authenticated:
        return ""
    if user.is_superuser:
        return RoleChoices.ADMIN
    profile = UserProfile.objects.filter(user=user).first()
    return profile.role if profile else RoleChoices.OPERATOR


def _role_permission(*allowed_roles: str):
    class RolePerm(permissions.BasePermission):
        def has_permission(self, request, view):
            if not request.user or not request.user.is_authenticated:
                return False
            return get_user_role(request.user) in allowed_roles
    return RolePerm


IsAdminRole = _role_permission(RoleChoices.ADMIN)
IsOperatorOrAdmin = _role_permission(RoleChoices.OPERATOR, RoleChoices.ADMIN)
IsReviewerOrAdmin = _role_permission(RoleChoices.REVIEWER, RoleChoices.ADMIN)
IsAnyRole = _role_permission(RoleChoices.ADMIN, RoleChoices.OPERATOR, RoleChoices.REVIEWER)
