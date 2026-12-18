import mimetypes

from django.conf import settings
from django.db.models import F
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_GET

from .models import ItemClick, LookItem


@require_GET
def go(request, pk):
    """Jump to the shop. Checks access and counts the click."""
    item = get_object_or_404(LookItem.objects.select_related("lookbook"), pk=pk)
    lookbook = item.lookbook
    if not lookbook.is_published and not request.user.is_staff:
        raise Http404
    if not lookbook.is_open_to(request.user):
        return redirect(f"{lookbook.get_absolute_url()}#join")

    if not request.user.is_staff:
        ItemClick.objects.create(item=item, user=request.user if request.user.is_authenticated else None)
        LookItem.objects.filter(pk=item.pk).update(clicks_count=F("clicks_count") + 1)

    response = HttpResponseRedirect(item.url)
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def private_media(request, path):
    """Serves piece photos only to people who can see the look."""
    item = LookItem.objects.select_related("lookbook").filter(image=path).first()
    if item is None:
        raise Http404
    lookbook = item.lookbook
    if not request.user.is_staff:
        if not lookbook.is_published:
            raise Http404
        if lookbook.is_locked:
            return HttpResponse(status=403)

    storage = item.image.storage
    if not storage.exists(path):
        raise Http404

    if settings.PRIVATE_MEDIA_X_ACCEL:
        # nginx: location /protected/ { internal; alias /app/private_media/; }
        response = HttpResponse()
        response["X-Accel-Redirect"] = f"/protected/{path}"
        response["Content-Type"] = mimetypes.guess_type(path)[0] or "application/octet-stream"
    else:
        response = FileResponse(storage.open(path, "rb"))
    response["Cache-Control"] = "private, max-age=3600"
    return response
