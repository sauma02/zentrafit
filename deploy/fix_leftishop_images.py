"""Corrige imágenes de las marcas cargadas desde Leftishop.

Reemplaza varias imágenes genéricas por assets específicos de producto y elimina
fondos blancos conectados al borde usando el servicio de imágenes del dominio.
"""
from collections import deque
from io import BytesIO
from pathlib import Path
from PIL import Image
from django.core.files.base import ContentFile
from tienda.entidades import Producto
from tienda.servicios.ProductoServicio import ProductoServicio

ASSETS = Path.cwd() / "deploy" / "assets" / "catalogo_solicitado"
SPECIFIC = {
    ("NUTRAMERICAN", "BIPRO CLASSIC"): "nutramerican-bipro-classic.webp",
    ("NUTRAMERICAN", "BIPRO COMPLEX"): "nutramerican-bipro-complex.jpg",
    ("NUTRAMERICAN", "BIPRO MASS"): "nutramerican-bipro-mass.webp",
    ("NUTRAMERICAN", "BIPRO RIPPED"): "nutramerican-bipro-ripped-official.webp",
    ("NUTRAMERICAN", "BIPRO OVERNIGHT OATS"): "nutramerican-bipro-overnight-oats-official.webp",
    ("NUTRAMERICAN", "CREA STACK"): "nutramerican-crea-stack-official.jpg",
    ("NUTRAMERICAN", "CREATINE POWER"): "nutramerican-creatine-power-official.jpg",
    ("NUTRAMERICAN", "GAINZ"): "nutramerican-gainz-official.jpg",
    ("NUTRAMERICAN", "MEGA CARBS"): "nutramerican-mega-carbs-official.jpg",
    ("NUTRAMERICAN", "NITRO SHOCK"): "nutramerican-nitro-shock-official.jpg",
    ("NUTRAMERICAN", "RADICAL POWER"): "nutramerican-radical-power-official.jpg",
    ("NUTRAMERICAN", "VEGAN PROTEIN"): "nutramerican-vegan-protein-official.jpg",
    ("NUTRAMERICAN", "PROTEIN CAKE"): "nutramerican-protein-cake-official.jpg",
    ("NUTRAMERICAN", "PROTEIN PANCAKE"): "nutramerican-protein-pancake-official.jpg",
    ("OPTIMUM NUTRITION", "100% ISOLATE GOLD STANDARD"): "optimum-isolate.png",
    ("OPTIMUM NUTRITION", "100% WHEY GOLD STANDARD"): "optimum-whey-official.png",
    ("OPTIMUM NUTRITION", "AMINO ENERGY"): "optimum-amino-energy-official.png",
    ("OPTIMUM NUTRITION", "CREATINA"): "optimum-creatine-official.png",
    ("OPTIMUM NUTRITION", "CREATINA CREAPURE"): "optimum-creatine-official.png",
    ("OPTIMUM NUTRITION", "SERIOUS MASS"): "optimum-serious-mass-official.png",
    ("TNT NUTRITION", "TNT MEGA MASS"): "tnt-mega-mass.webp",
    ("TNT NUTRITION", "CREATINA TNT ULTRA"): "tnt-creatina-ultra-official.jpg",
    ("VITANAS", "AMINO REAAL"): "vitanas-amino-reaal.jpg",
    ("VITANAS", "ISOLATE GOURMET"): "vitanas-isolate-gourmet.jpg",
    ("VITANAS", "PRO BEEF ISOLATE"): "vitanas-pro-beef-isolate.jpg",
    ("VITANAS", "TITAN ARMY"): "vitanas-titan-army.jpg",
    ("VITANAS", "TITAN BEEF MASS"): "vitanas-titan-beef-mass.webp",
    ("VITANAS", "WHEY ELITE"): "vitanas-whey-elite.jpg",
}


def has_white_border(image):
    rgb = image.convert("RGB")
    width, height = rgb.size
    pixels = [rgb.getpixel((x, 0)) for x in range(width)]
    pixels += [rgb.getpixel((x, height - 1)) for x in range(width)]
    pixels += [rgb.getpixel((0, y)) for y in range(height)]
    pixels += [rgb.getpixel((width - 1, y)) for y in range(height)]
    return sum(1 for r, g, b in pixels if min(r, g, b) > 242) / len(pixels) >= 0.55


def remove_white_border(image):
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
        if seen[index] or not white[index]: continue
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


def transparent_png(data):
    image = Image.open(BytesIO(data)).convert("RGBA")
    if image.getchannel("A").getextrema()[0] < 255:
        output = BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue()
    if not has_white_border(image):
        return None
    output = BytesIO()
    remove_white_border(image).save(output, format="PNG", optimize=True)
    return output.getvalue()


def replace(product, data):
    filename = f"{product.idProducto.lower()}-principal.png"
    ProductoServicio.reemplazarImagenPrincipal(product.idProducto, ContentFile(data, name=filename), filename)


for product in Producto.objects.filter(activo=True):
    key = ((product.marca or "").upper(), (product.nombre or "").upper())
    asset_name = SPECIFIC.get(key)
    if asset_name:
        raw = (ASSETS / asset_name).read_bytes()
        png = transparent_png(raw)
        if png:
            replace(product, png)
            print(f"Imagen específica y transparente: {product.marca} / {product.nombre}")
        else:
            print(f"Imagen específica conservada sin recorte: {product.marca} / {product.nombre}")
        continue
    image = product.imagenes.filter(esPrincipal=True).first()
    if not image:
        continue
    image.archivo.open("rb")
    try:
        raw = image.archivo.read()
    finally:
        image.archivo.close()
    png = transparent_png(raw)
    if png:
        replace(product, png)
        print(f"Fondo eliminado: {product.marca} / {product.nombre}")

print("Corrección de imágenes finalizada.")
