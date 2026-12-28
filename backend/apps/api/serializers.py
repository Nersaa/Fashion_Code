"""What the frontend receives. Translated texts come in the language of the request
(see apps.core.middleware.ApiLanguageMiddleware)."""
from rest_framework import serializers

from apps.billing.models import Product
from apps.lookbooks.models import Lookbook, LookItem
from apps.pages.models import Profile, Review, Screenshot


class MediaField(serializers.Field):
    """An uploaded file as its URL ("/media/…" or "/private-media/…"), or null."""

    def __init__(self, **kwargs):
        kwargs["read_only"] = True
        super().__init__(**kwargs)

    def to_representation(self, value):
        return value.url if value else None


class ProfileSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    photo = MediaField()
    about_photo = MediaField()
    about_paragraphs = serializers.ListField(child=serializers.CharField(), read_only=True)
    points = serializers.ListField(source="points_list", child=serializers.CharField(), read_only=True)
    instagram_handle = serializers.CharField(read_only=True)

    class Meta:
        model = Profile
        fields = [
            "name", "photo", "about_photo", "about_paragraphs", "points",
            "instagram_url", "instagram_handle", "tiktok_url", "telegram_url", "email",
            "seller_name", "seller_tax_id", "seller_address",
        ]


class ScreenshotSerializer(serializers.ModelSerializer):
    image = MediaField()
    caption = serializers.CharField(read_only=True)

    class Meta:
        model = Screenshot
        fields = ["id", "kind", "image", "caption"]


class ReviewSerializer(serializers.ModelSerializer):
    text = serializers.CharField(read_only=True)
    author = serializers.CharField(read_only=True)

    class Meta:
        model = Review
        fields = ["id", "text", "author"]


class ProductSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    tagline = serializers.CharField(read_only=True)
    price_note = serializers.CharField(read_only=True)
    features = serializers.ListField(source="features_list", child=serializers.CharField(), read_only=True)
    is_free = serializers.BooleanField(read_only=True)
    is_purchasable = serializers.BooleanField(read_only=True)
    is_digital = serializers.BooleanField(read_only=True)
    is_service = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "slug", "kind", "name", "tagline", "features", "price", "currency", "price_from",
            "price_note", "is_free", "is_featured", "coming_soon", "is_purchasable", "is_digital", "is_service",
        ]


class LookCardSerializer(serializers.ModelSerializer):
    title = serializers.CharField(read_only=True)
    tier_label = serializers.CharField(source="get_tier_display", read_only=True)
    season_label = serializers.CharField(source="get_season_display", read_only=True)
    is_locked = serializers.BooleanField(read_only=True)
    cover = MediaField()
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = Lookbook
        fields = ["slug", "title", "tier", "tier_label", "is_locked", "season", "season_label", "cover", "items_count"]

    def get_items_count(self, obj) -> int:
        count = getattr(obj, "items_count", None)  # annotated by .with_counts()
        return obj.items.count() if count is None else count


class LookDetailSerializer(LookCardSerializer):
    description = serializers.CharField(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    is_published = serializers.BooleanField(read_only=True)

    class Meta(LookCardSerializer.Meta):
        fields = [*LookCardSerializer.Meta.fields, "description", "status", "status_label", "is_published"]


class LookItemSerializer(serializers.ModelSerializer):
    title = serializers.CharField(read_only=True)
    image = MediaField()
    go_url = serializers.CharField(source="get_go_url", read_only=True)

    class Meta:
        model = LookItem
        fields = ["id", "title", "shop", "price", "currency", "image", "go_url"]
