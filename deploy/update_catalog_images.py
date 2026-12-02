"""Corrige imágenes del catálogo sin instanciar entidades directamente desde la API.

Uso en la VPS:
    runuser -u zentrafit -- .venv/bin/python manage.py shell < deploy/update_catalog_images.py

La eliminación de fondo es conservadora: solo procesa imágenes cuyos bordes
son blancos y elimina únicamente la región blanca conectada al exterior.
"""
from collections import deque
from io import BytesIO
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image
from django.core.files.base import ContentFile

from tienda.entidades import VarianteProducto
from tienda.servicios.ProductoServicio import ProductoServicio

PROTON_SKU = "SM-PROTON-W-2"
PROTON_IMAGE_URL = "https://files.manuscdn.com/search-media/310519663931586864/3duaMXFXik2mfNUr58BhhC/MPhGcZhJ0feP.webp"


def fetch(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 ZentraFit catalog updater"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def white_border(image):
    rgb = np.asarray(image.convert("RGB"))
    border = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]), axis=0)
    return float((border.min(axis=1) > 242).mean()) >= 0.55


def remove_connected_white(image):
    rgba = np.asarray(image.convert("RGBA")).copy()
    rgb = rgba[:, :, :3]
    white = (rgb[:, :, 0] >= 242) & (rgb[:, :, 1] >= 242) & (rgb[:, :, 2] >= 242)
    height, width = white.shape
    seen = np.zeros_like(white, dtype=bool)
    queue = deque()
    for x in range(width):
        if white[0, x]: queue.append((0, x))
        if white[height - 1, x]: queue.append((height - 1, x))
    for y in range(height):
        if white[y, 0]: queue.append((y, 0))
        if white[y, width - 1]: queue.append((y, width - 1))
    while queue:
        y, x = queue.popleft()
        if seen[y, x] or not white[y, x]:
            continue
        seen[y, x] = True
        if y: queue.append((y - 1, x))
        if y + 1 < height: queue.append((y + 1, x))
        if x: queue.append((y, x - 1))
        if x + 1 < width: queue.append((y, x + 1))
    rgba[seen, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def to_transparent_png(data):
    image = Image.open(BytesIO(data)).convert("RGBA")
    if not white_border(image):
        return None
    output = BytesIO()
    remove_connected_white(image).save(output, format="PNG", optimize=True)
    return output.getvalue()


def replace_product(product_id, data, filename):
    ProductoServicio.reemplazarImagenPrincipal(product_id, ContentFile(data, name=filename), filename)


# Proton Whey: reemplaza expresamente la imagen anterior, que era un combo.
proton = VarianteProducto.objects.select_related("idProducto").get(sku=PROTON_SKU)
proton_png = to_transparent_png(fetch(PROTON_IMAGE_URL))
if proton_png:
    replace_product(proton.idProducto.idProducto, proton_png, "sm-proton-w-2.png")
    print("Imagen corregida: SM-PROTON-W-2")
else:
    raise RuntimeError("La imagen de Proton Whey no tiene un fondo blanco procesable.")

# Otras imágenes existentes: solo se convierten si el fondo blanco llega hasta los bordes.
for variant in VarianteProducto.objects.select_related("idProducto").filter(activo=True):
    product = variant.idProducto
    image = product.imagenes.filter(esPrincipal=True).first()
    if not image or variant.sku == PROTON_SKU:
        continue
    image.archivo.open("rb")
    try:
        data = image.archivo.read()
    finally:
        image.archivo.close()
    png = to_transparent_png(data)
    if png:
        replace_product(product.idProducto, png, f"{variant.sku.lower()}.png")
        print(f"Fondo transparente: {variant.sku}")

print("Actualización de imágenes finalizada.")
