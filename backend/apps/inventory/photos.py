from io import BytesIO

from django.http import HttpResponse
from django.db.models import Q
from django.urls import reverse
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.inventory.models import CatalogPhoto


MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PHOTO_PIXELS = 24_000_000
MAX_PRODUCT_PHOTOS = 8


class CatalogPhotoField(serializers.FileField):
    def to_internal_value(self, data):
        upload = super().to_internal_value(data)
        if upload.size > MAX_PHOTO_BYTES:
            raise serializers.ValidationError("Размер файла должен быть не больше 5 МБ.")
        try:
            with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
                if image.width * image.height > MAX_PHOTO_PIXELS:
                    raise serializers.ValidationError("Изображение должно быть не больше 24 мегапикселей.")
                if getattr(image, "is_animated", False):
                    raise serializers.ValidationError("Выберите изображение без анимации.")
                image = ImageOps.exif_transpose(image)
                image.thumbnail((1600, 1600))
                output = BytesIO()
                image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB").save(
                    output, format="WEBP", quality=85,
                )
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            raise serializers.ValidationError("Выберите исправный файл JPG, PNG или WebP.") from exc
        return output.getvalue()


def uploaded_photo_url(owner, request):
    photo = getattr(owner, "uploaded_photo", None)
    if not photo:
        return None
    path = reverse("catalog-photo", kwargs={"pk": photo.pk})
    return request.build_absolute_uri(path) if request else path


class CatalogPhotoThrottle(AnonRateThrottle):
    scope = "catalog_photo"
    rate = "180/minute"


class CatalogPhotoView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CatalogPhotoThrottle]

    def get(self, request, pk):
        photo = CatalogPhoto.objects.filter(
            Q(category__business__is_active=True) | Q(product_image__product__business__is_active=True),
            pk=pk,
        ).only("data").first()
        if photo is None:
            raise NotFound()
        response = HttpResponse(bytes(photo.data), content_type="image/webp")
        response["Cache-Control"] = "public, max-age=3600, immutable"
        response["X-Content-Type-Options"] = "nosniff"
        return response
