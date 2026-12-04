import mimetypes

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import F
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from .models import ItemClick, Lookbook, LookItem


def _visible_lookbooks(request):
    qs = Lookbook.objects.all() if request.user.is_staff else Lookbook.objects.published()
    return qs.with_counts()


def lookbook_list(request):
    qs = Lookbook.objects.published().with_counts()
    season = request.GET.get("season", "")
    access = request.GET.get("access", "")
    if season in Lookbook.Season.values:
        qs = qs.filter(season=season)
    if access == "free":
        qs = qs.free()

    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    return render(
        request,
        "lookbooks/list.html",
        {"page": page, "season": season, "access_filter": access, "seasons": Lookbook.Season.choices},
    )


def lookbook_detail(request, slug):
    lookbook = get_object_or_404(_visible_lookbooks(request), slug=slug)
    can_see = _can_see(request, lookbook)
    return render(
        request,
        "lookbooks/detail.html",
        {
            "lookbook": lookbook,
            "can_see": can_see,
            # Locked looks never send their pieces to the template: nothing to scrape from the HTML
            "items": list(lookbook.items.all()) if can_see else [],
            "more": Lookbook.objects.published().free().exclude(pk=lookbook.pk).with_counts()[:3],
        },
    )


def _can_see(request, lookbook) -> bool:
    """Free looks are open to everyone. Smart and Premium ones live in the Telegram groups:
    on the site only the owner and the editor see their pieces."""
    return not lookbook.is_locked or request.user.is_staff


@require_GET
def go(request, pk):
    """Jump to the shop. Checks access and counts the click."""
    item = get_object_or_404(LookItem.objects.select_related("lookbook"), pk=pk)
    lookbook = item.lookbook
    if not lookbook.is_published and not request.user.is_staff:
        raise Http404
    if not _can_see(request, lookbook):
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
