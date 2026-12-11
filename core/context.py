from .models import Profile


def profile(request):
    if not request.user.is_authenticated:
        return {'me': None}
    prof, _ = Profile.objects.get_or_create(user=request.user, defaults={'handle': 'user%d' % request.user.id})
    return {'me': prof}
