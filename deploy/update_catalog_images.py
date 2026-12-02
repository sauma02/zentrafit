"""Corrige imágenes del catálogo sin instanciar entidades directamente desde la API.

Uso en la VPS:
    runuser -u zentrafit -- .venv/bin/python manage.py shell < deploy/update_catalog_images.py

La eliminación de fondo es conservadora: solo procesa imágenes cuyos bordes
son blancos y elimina únicamente la región blanca conectada al exterior.
"""
from collections import deque
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image
from django.core.files.base import ContentFile

from tienda.entidades import VarianteProducto
from tienda.servicios.ProductoServicio import ProductoServicio

PROTON_SKU = "SM-PROTON-W-2"
PROTON_IMAGE_ASSET = Path(__file__).resolve().parent / "assets" / "smart-muscle-proton-whey-2lb.webp"


def fetch(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 ZentraFit catalog updater"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def white_border(image):
    rgb = image.convert("RGB")
    width, height = rgb.size
    border = [rgb.getpixel((x, 0)) for x in range(width)]
    border += [rgb.getpixel((x, height - 1)) for x in range(width)]
    border += [rgb.getpixel((0, y)) for y in range(height)]
    border += [rgb.getpixel((width - 1, y)) for y in range(height)]
    return sum(1 for pixel in border if min(pixel) > 242) / len(border) >= 0.55


def remove_connected_white(image):
    rgba = image.convert("RGBA")
    width, height = rgba.size
    white = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            r, g, b, _ = rgba.getpixel((x, y))
            white[y * width + x] = int(r >= 242 and g >= 242 and b >= 242)
    seen = bytearray(width * height)
    queue = deque()
    for x in range(width):
        if white[x]: queue.append((0, x))
        if white[(height - 1) * width + x]: queue.append((height - 1, x))
    for y in range(height):
        if white[y * width]: queue.append((y, 0))
        if white[y * width + width - 1]: queue.append((y, width - 1))
    while queue:
        y, x = queue.popleft()
        index = y * width + x
        if seen[index] or not white[index]:
            continue
        seen[index] = 1
        if y: queue.append((y - 1, x))
        if y + 1 < height: queue.append((y + 1, x))
        if x: queue.append((y, x - 1))
        if x + 1 < width: queue.append((y, x + 1))
    for y in range(height):
        for x in range(width):
            if seen[y * width + x]:
                r, g, b, _ = rgba.getpixel((x, y))
                rgba.putpixel((x, y), (r, g, b, 0))
    return rgba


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
proton_png = to_transparent_png(PROTON_IMAGE_ASSET.read_bytes())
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
