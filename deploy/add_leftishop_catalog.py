"""Agrega al catálogo las referencias solicitadas del PDF LEFITSHOP noviembre 2026.

Uso en la VPS:
    runuser -u zentrafit -- .venv/bin/python manage.py shell < deploy/add_leftishop_catalog.py

Los precios son los de la columna verde PUBLICO del PDF. El script es idempotente:
si una variante ya existe, actualiza su precio y mantiene la referencia.
"""
from pathlib import Path
import re
from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from tienda.entidades import Categoria, Producto, VarianteProducto
from tienda.servicios.CategoriaServicio import CategoriaServicio
from tienda.servicios.InventarioServicio import InventarioServicio
from tienda.servicios.ProductoServicio import ProductoServicio

BASE = Path.cwd()
ASSET_DIR = BASE / "deploy" / "assets" / "catalogo_solicitado"


def p(brand, name, category, description, source, variants, image=None):
    return {"brand": brand, "name": name, "category": category, "description": description,
            "source": source, "variants": variants, "image": image}


def v(sku, size, unit, price):
    return (sku, size, unit, price)


PRODUCTS = [
    # Nutramerican
    p("NUTRAMERICAN", "BIPRO CLASSIC", "Proteínas", "Proteína whey de alta pureza para el consumo diario, con mínimas grasas y lactosa. Presentaciones y sabor sujetos a disponibilidad del proveedor.", "https://nutramerican.com/productos/bipro", [v("NTA-BPC-SACH", "18", "sachets", 124000), v("NTA-BPC-1", "1", "lb", 119000), v("NTA-BPC-2", "2", "lb", 249000), v("NTA-BPC-3", "3", "lb", 329000)], "nutramerican-bipro-classic.webp"),
    p("NUTRAMERICAN", "BIPRO COMPLEX", "Proteínas", "Mezcla de proteína láctea con caseína y whey para una liberación más progresiva. Presentación de 2 lb.", "https://nutramerican.com/producto/bipro_complex", [v("NTA-BPX-2", "2", "lb", 249000)]),
    p("NUTRAMERICAN", "BIPRO LITE", "Proteínas", "Proteína whey para planes de calorías controladas, con L-carnitina y colágeno hidrolizado. Presentación de 2,4 lb.", "https://nutramerican.com/producto/bipro_lite", [v("NTA-BPL-24", "2.4", "lb", 249000)]),
    p("NUTRAMERICAN", "BIPRO MASS", "Proteínas", "Proteína whey con avena para etapas de alto consumo calórico. Incluye HMB y aminoácidos ramificados.", "https://nutramerican.com/producto/bipro_mass", [v("NTA-BPM-3", "3", "lb", 249000)], "nutramerican-bipro-mass.webp"),
    p("NUTRAMERICAN", "BIPRO RIPPED", "Proteínas", "Proteína de suero orientada a planes de definición y control de calorías. Presentación de 2,4 lb.", "https://nutramerican.com/productos/bipro", [v("NTA-BPR-24", "2.4", "lb", 249000)]),
    p("NUTRAMERICAN", "BIPRO OVERNIGHT OATS", "Snacks", "Preparado de avena y proteína para complementar desayunos y preparaciones prácticas. Caja de 8 sachets.", "https://nutramerican.com/producto/bipro-overnight-oats", [v("NTA-OATS-8", "8", "sachets", 75000)]),
    p("NUTRAMERICAN", "CREA STACK", "Creatina", "Fórmula de creatina para apoyar fuerza y rendimiento durante el entrenamiento.", "https://nutramerican.com/", [v("NTA-CS-S25", "25", "sachets", 125000), v("NTA-CS-13", "1.3", "lb", 150000)]),
    p("NUTRAMERICAN", "CREATINE POWER", "Creatina", "Creatina en polvo para complementar rutinas de fuerza y rendimiento. Presentación de 2 lb y 10 lb.", "https://nutramerican.com/", [v("NTA-CP-2", "2", "lb", 80000), v("NTA-CP-10", "10", "lb", 300000)]),
    p("NUTRAMERICAN", "GAINZ", "Proteínas", "Fórmula hipercalórica para apoyar el aumento de consumo energético y masa corporal.", "https://nutramerican.com/", [v("NTA-GZ-32", "3.2", "lb", 115000), v("NTA-GZ-64", "6.4", "lb", 220000)]),
    p("NUTRAMERICAN", "MEGA CARBS", "Carbohidratos", "Carbohidratos en polvo para complementar la ingesta energética alrededor del entrenamiento. Presentación de 2,2 lb.", "https://nutramerican.com/", [v("NTA-MC-22", "2.2", "lb", 80000)]),
    p("NUTRAMERICAN", "NITRO SHOCK", "Pre-entrenos", "Pre-entreno en polvo para acompañar sesiones de entrenamiento intenso. Presentación de 526 g.", "https://nutramerican.com/", [v("NTA-NS-526", "526", "g", 95000)]),
    p("NUTRAMERICAN", "RADICAL POWER", "Pre-entrenos", "Fórmula pre-entrenamiento en presentación completa y en sachets individuales.", "https://nutramerican.com/", [v("NTA-RP-30", "30", "servicios", 120000), v("NTA-RP-S18", "18", "sachets", 85000)]),
    p("NUTRAMERICAN", "VEGAN PROTEIN", "Proteínas", "Proteína de origen vegetal para complementar planes de alimentación sin ingredientes de origen animal.", "https://nutramerican.com/", [v("NTA-VP-1", "1", "presentación", 65000)]),
    p("NUTRAMERICAN", "PROTEIN CAKE", "Snacks", "Mezcla para preparar un snack con aporte proteico. Presentación de 1,54 lb.", "https://nutramerican.com/", [v("NTA-PC-154", "1.54", "lb", 75000)]),
    p("NUTRAMERICAN", "PROTEIN PANCAKE", "Snacks", "Mezcla para pancakes y waffles con proteína, práctica para desayunos y meriendas.", "https://nutramerican.com/", [v("NTA-PP-15", "15", "servicios", 50000), v("NTA-PPW-14", "14", "servicios", 60000)]),

    # Optimum Nutrition
    p("OPTIMUM NUTRITION", "100% ISOLATE GOLD STANDARD", "Proteínas", "Proteína aislada de suero para quienes buscan una fuente de proteína de rápida preparación y bajo contenido de lactosa.", "https://www.optimumnutrition.com/", [v("ON-ISO-3", "3", "lb", 453000), v("ON-ISO-5", "5", "lb", 613000)]),
    p("OPTIMUM NUTRITION", "100% WHEY GOLD STANDARD", "Proteínas", "Proteína whey Gold Standard para recuperación y aporte proteico diario.", "https://www.optimumnutrition.com/", [v("ON-WHEY-15", "1.5", "lb", 244000), v("ON-WHEY-2", "2", "lb", 335000), v("ON-WHEY-5", "5", "lb", 579000), v("ON-WHEY-10", "10", "lb", 1015000)]),
    p("OPTIMUM NUTRITION", "AMINO ENERGY", "Aminoácidos", "Bebida en polvo con aminoácidos para acompañar la hidratación y el entrenamiento.", "https://www.optimumnutrition.com/", [v("ON-AE-30", "30", "servicios", 131000), v("ON-AE-65", "65", "servicios", 220000)]),
    p("OPTIMUM NUTRITION", "CREATINA", "Creatina", "Creatina para complementar rutinas de fuerza, potencia y rendimiento.", "https://www.optimumnutrition.com/", [v("ON-CREA-60", "60", "servicios", 128000), v("ON-CREA-120", "120", "servicios", 185000), v("ON-CREA-240", "240", "servicios", 260000)]),
    p("OPTIMUM NUTRITION", "CREATINA CREAPURE", "Creatina", "Creatina monohidratada con materia prima Creapure. Presentación de 60 servicios.", "https://www.optimumnutrition.com/", [v("ON-CP-60", "60", "servicios", 130000)]),
    p("OPTIMUM NUTRITION", "SERIOUS MASS", "Proteínas", "Ganador de peso hipercalórico para apoyar aumento de peso y construcción muscular. La ficha oficial describe hasta 1.260 kcal, 50 g de proteína y 5 g de creatina por servicio; revisar etiqueta y sabor del lote.", "https://www.optimumnutrition.com/en-us/products/serious-mass-weight-gainer-protein-powder", [v("ON-SM-3", "3", "lb", 193000), v("ON-SM-6", "6", "lb", 324000), v("ON-SM-12", "12", "lb", 530000)], "optimum-serious-mass-official.png"),

    # TNT Nutrition
    p("TNT NUTRITION", "TNT MEGA MASS", "Proteínas", "Ganador de peso con proteína, carbohidratos y creatina para complementar etapas de aumento calórico.", "https://tntsupernutrition.com/products/tnt-mega-mass-gainer-6-lbs", [v("TNT-MM-3", "3", "lb", 100000), v("TNT-MM-6", "6", "lb", 196000), v("TNT-MM-10", "10", "lb", 325000)]),
    p("TNT NUTRITION", "CREATINA TNT ULTRA", "Creatina", "Creatina monohidratada para apoyar fuerza y rendimiento. Presentación de 200 servicios.", "https://tntsupernutrition.com/", [v("TNT-CU-200", "200", "servicios", 150000)]),

    # Vitanas
    p("VITANAS", "AMINO REAAL", "Aminoácidos", "Fórmula de aminoácidos para acompañar la recuperación y el rendimiento deportivo. Presentación de 30 servicios.", "https://vitanas.com.co/ofertas-2/", [v("VIT-AR-30", "30", "servicios", 98000)], "vitanas-amino-reaal.jpg"),
    p("VITANAS", "CREATINA TIME", "Creatina", "Creatina monohidratada para complementar rutinas de fuerza y potencia. Presentación de 100 servicios.", "https://vitanas.com.co/producto/creatine-time/", [v("VIT-CT-100", "100", "servicios", 98000)]),
    p("VITANAS", "ISOLATE GOURMET", "Proteínas", "Proteína aislada de suero para complementar el aporte proteico diario.", "https://vitanas.com.co/ofertas-2/", [v("VIT-IG-2", "2", "lb", 265000), v("VIT-IG-5", "5", "lb", 515000)], "vitanas-isolate-gourmet.jpg"),
    p("VITANAS", "PRO BEEF ISOLATE", "Proteínas", "Proteína aislada de carne para complementar la alimentación y recuperación muscular.", "https://vitanas.com.co/ofertas-2/", [v("VIT-PBI-2", "2", "lb", 175000), v("VIT-PBI-5", "5", "lb", 360000)], "vitanas-pro-beef-isolate.jpg"),
    p("VITANAS", "TITAN ARMY", "Proteínas", "Fórmula de proteína para complementar etapas de entrenamiento y recuperación.", "https://vitanas.com.co/ofertas-2/", [v("VIT-TA-2", "2", "lb", 60000), v("VIT-TA-5", "5", "lb", 130000), v("VIT-TA-12", "12", "lb", 245000)], "vitanas-titan-army.jpg"),
    p("VITANAS", "TITAN BEEF MASS", "Proteínas", "Fórmula hipercalórica con proteína de carne aislada e hidrolizada y carbohidratos. La ficha del fabricante la presenta como libre de lactosa.", "https://vitanas.com.co/producto/titan-beef-mass-x5-libras/", [v("VIT-TBM-2", "2", "lb", 60000), v("VIT-TBM-5", "5", "lb", 130000), v("VIT-TBM-10", "10", "lb", 230000)], "vitanas-titan-beef-mass.webp"),
    p("VITANAS", "WHEY ELITE", "Proteínas", "Proteína whey para complementar el consumo diario y la recuperación post-entrenamiento.", "https://vitanas.com.co/ofertas-2/", [v("VIT-WE-2", "2", "lb", 209000), v("VIT-WE-5", "5", "lb", 439000)], "vitanas-whey-elite.jpg"),
]


def get_category(name):
    return Categoria.objects.filter(nombre__iexact=name).first() or CategoriaServicio.crearCategoria(name, f"Productos de la categoría {name}.")


def fetch_image(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 ZentraFit catalog importer"})
    with urlopen(request, timeout=25) as response:
        content_type = response.headers.get("Content-Type", "")
        data = response.read()
    if not content_type.startswith("image/"):
        match = re.search(rb'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', data, re.I) or re.search(rb'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', data, re.I)
        if not match:
            return None
        image_url = match.group(1).decode("utf-8", "ignore")
        request = Request(image_url, headers={"User-Agent": "Mozilla/5.0 ZentraFit catalog importer"})
        with urlopen(request, timeout=25) as response:
            data = response.read()
            content_type = response.headers.get("Content-Type", "")
    if not content_type.startswith("image/"):
        return None
    extension = "png" if "png" in content_type else "webp" if "webp" in content_type else "jpg"
    return data, extension


def load_image(product, item):
    if product.imagenes.exists():
        return
    image_name = item.get("image")
    try:
        if image_name and (ASSET_DIR / image_name).is_file():
            data = (ASSET_DIR / image_name).read_bytes()
            extension = Path(image_name).suffix.lstrip(".") or "jpg"
        else:
            fetched = fetch_image(item["source"])
            if not fetched:
                print(f"Imagen pendiente: {item['brand']} {item['name']}")
                return
            data, extension = fetched
        ProductoServicio.asociarImagenes(product.idProducto, ContentFile(data, name=f"{product.idProducto.lower()}.{extension}"), True, 0)
        print(f"Imagen cargada: {item['brand']} {item['name']}")
    except Exception as error:
        print(f"Imagen pendiente: {item['brand']} {item['name']} ({error})")


for item in PRODUCTS:
    category = get_category(item["category"])
    product = Producto.objects.filter(marca__iexact=item["brand"], nombre__iexact=item["name"]).first()
    if not product:
        product = ProductoServicio.registrarProductoNuevo(category, item["name"], item["description"], item["brand"])
    else:
        ProductoServicio.actualizarProducto(product.idProducto, category, item["name"], item["description"], item["brand"], True)
    load_image(product, item)
    for sku, size, unit, price in item["variants"]:
        variant = VarianteProducto.objects.filter(sku=sku).first()
        if not variant:
            variant = ProductoServicio.nuevaVarianteDeProducto(product.idProducto, sku, "Sin sabor", size, unit, price)
        else:
            variant = ProductoServicio.actualizarVariante(variant.varianteId, product.idProducto, sku, variant.sabor, size, unit, price, True)
        if InventarioServicio.calcularStock(variant) == 0:
            InventarioServicio.registrarMovimiento(variant.varianteId, "entrada", 99, "Carga Leftishop noviembre 2026", "Stock inicial: 99 unidades.")
        print(f"OK {sku} | {item['brand']} {item['name']} | precio={price} | stock={InventarioServicio.calcularStock(variant)}")

print(f"Carga finalizada: {len(PRODUCTS)} productos y sus variantes procesados.")
